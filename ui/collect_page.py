"""Màn hình thu thập trực tiếp qua Chrome thật, có log trực tiếp và tiến trình."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, QThread, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

from collectors import chrome_profile
from ffi import pipeline
from ui.feedback import LogView, ProgressPanel

DEFAULT_URL = "https://www.facebook.com/profile.php?id=61594641522088"


def default_session_path() -> str:
    """Ưu tiên tệp phiên di động cạnh app, sau đó bản sao Chrome trong Temp."""
    try:
        from app_paths import auth_file

        if auth_file().is_file():
            return str(auth_file())
    except Exception:
        pass
    return str(Path.home() / "AppData" / "Local" / "Temp" / "opencode" / "ffi-chrome")


def _exports_dir() -> Path:
    try:
        from app_paths import exports_dir

        return exports_dir()
    except Exception:  # pragma: no cover - chạy rời khỏi dự án
        return Path(pipeline.ROOT / "exports")


class CollectWorker(QObject):
    """Chạy pipeline trong luồng nền và phát từng sự kiện về GUI."""

    event = Signal(str, dict)
    finished = Signal(dict)
    failed = Signal(str)

    def __init__(self, chrome_copy: str, url: str, limit: int, enrich: int, headless: bool,
                 target: int = 0, control=None, workers: int = pipeline.DEFAULT_ENRICH_WORKERS,
                 idle_rounds: int | None = None):
        super().__init__()
        self.args = (chrome_copy, url, limit, enrich, headless, target)
        self.control = control
        self.workers = workers
        self.idle_rounds = idle_rounds

    def run(self) -> None:
        chrome_copy, url, limit, enrich, headless, target = self.args
        try:
            result = pipeline.run(
                chrome_copy, url, limit, enrich,
                _exports_dir(),
                headless=headless,
                on_event=lambda kind, payload: self.event.emit(kind, payload),
                target_override=target or None,
                control=self.control,
                enrich_workers=self.workers,
                idle_rounds=self.idle_rounds,
            )
        except Exception as exc:  # noqa: BLE001 - hiển thị lỗi cho người dùng
            self.failed.emit(f"{type(exc).__name__}: {exc}")
            return
        self.finished.emit(result)


class CollectPage(QWidget):
    report_ready = Signal(dict, str)
    notify = Signal(str, str)  # (message, kind)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Page")
        self.thread: QThread | None = None
        self.worker: CollectWorker | None = None
        self.control = None
        self.friend_count = 0
        self.enriched_count = 0
        self.enrich_pending = None
        self.displayed_total: int | None = None
        self._login_ticks = 0
        self._login_timer = QTimer(self)
        self._login_timer.setInterval(2000)
        self._login_timer.timeout.connect(self._poll_login)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 12, 12)
        layout.setSpacing(12)

        title = QLabel("Thu thập qua Chrome")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Dùng phiên Chrome thật · log trực tiếp từng hồ sơ · chạy ẩn được")
        subtitle.setObjectName("PageSub")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        card = QFrame()
        card.setObjectName("Card")
        grid = QGridLayout(card)
        grid.setContentsMargins(16, 14, 16, 14)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)

        self.profile_url = QLineEdit(DEFAULT_URL)
        self.chrome_copy = QLineEdit(default_session_path())
        browse = QPushButton("Chọn…")
        browse.clicked.connect(self.pick_copy)
        browse_file = QPushButton("Tệp phiên…")
        browse_file.clicked.connect(self.pick_auth_file)
        self.limit = QSpinBox()
        self.limit.setRange(1, 5000)
        self.limit.setValue(2000)
        self.limit.setMinimumHeight(30)
        self.limit.setAccelerated(True)
        self.limit.setKeyboardTracking(False)
        self.limit.valueChanged.connect(self._clamp_enrich)
        self.enrich = QSpinBox()
        self.enrich.setRange(0, 5000)
        self.enrich.setValue(40)
        self.enrich.setSpecialValueText("Không đọc chỉ số")
        self._enrich_manual = 40
        self.enrich.setMinimumHeight(30)
        self.enrich.setAccelerated(True)
        self.enrich.setKeyboardTracking(False)
        self.enrich.setSingleStep(10)
        # Mặc định đọc chỉ số đúng bằng số bạn bè quét được trên profile đó.
        self.enrich_all = QCheckBox("Toàn bộ bạn bè quét được")
        self.enrich_all.setToolTip(
            "Số hồ sơ đọc chỉ số = số bạn bè thu được trên profile này. "
            "Bỏ chọn để nhập số cố định.")
        self.enrich_all.toggled.connect(self._on_enrich_all)
        self.enrich_all.setChecked(True)
        self.workers = QSpinBox()
        self.workers.setRange(0, 4)
        self.workers.setValue(pipeline.DEFAULT_ENRICH_WORKERS)
        self.workers.setMinimumHeight(30)
        self.workers.setSpecialValueText("Tuần tự (quét xong mới đọc)")
        self.workers.setSuffix(" luồng song song")
        self.workers.setToolTip(
            "Đọc chỉ số ngay trong lúc quét danh sách bạn bè. Mỗi luồng là một Chrome riêng "
            "(~300 MB RAM). Nhiều luồng nhanh hơn nhưng mở nhiều trang Facebook cùng lúc, "
            "dễ bị giới hạn hoặc checkpoint hơn. 0 = cách cũ.")
        from collectors.friends_collector import DEFAULT_IDLE_ROUNDS

        self.idle_rounds = QSpinBox()
        self.idle_rounds.setRange(5, 100)
        self.idle_rounds.setValue(DEFAULT_IDLE_ROUNDS)
        self.idle_rounds.setMinimumHeight(30)
        self.idle_rounds.setSuffix(" vòng không có bạn mới")
        self.idle_rounds.setToolTip(
            "Kết thúc bước quét khi cuộn liên tiếp chừng này vòng mà không thêm bạn bè nào "
            "(~1,7 giây/vòng). Thấp: chuyển bước nhanh hơn. Tăng lên nếu profile tải chậm "
            "và bị dừng sớm.")
        self.expected_total = QSpinBox()
        self.expected_total.setRange(0, 5000)
        self.expected_total.setValue(0)
        self.expected_total.setMinimumHeight(30)
        self.expected_total.setSpecialValueText("Tự đọc từ trang")
        self.expected_total.setToolTip(
            "Tổng số bạn bè kỳ vọng. Để 0 nghĩa là đọc số hiển thị trên trang.")
        self.headless = QCheckBox("Chạy ẩn (headless) — không hiện cửa sổ Chrome")
        self.headless.setChecked(True)
        self.headless.toggled.connect(self._on_headless_toggle)

        rows = [
            ("URL profile", self.profile_url, None),
            ("Phiên (thư mục Chrome hoặc .json)", self.chrome_copy, browse),
            ("Giới hạn hồ sơ", self.limit, None),
            ("Số hồ sơ mở đọc chỉ số", self.enrich, self.enrich_all),
            ("Đọc chỉ số song song", self.workers, None),
            ("Dừng quét sau", self.idle_rounds, None),
            ("Tổng bạn bè kỳ vọng", self.expected_total, None),
        ]
        for index, (caption, widget, extra) in enumerate(rows):
            label = QLabel(caption)
            label.setObjectName("RowLabel")
            label.setMinimumWidth(210)
            grid.addWidget(label, index, 0)
            grid.addWidget(widget, index, 1)
            if extra:
                grid.addWidget(extra, index, 2)
                if index == 1:
                    grid.addWidget(browse_file, index, 3)
        grid.addWidget(self.headless, len(rows), 1)
        grid.setColumnStretch(1, 1)
        layout.addWidget(card)

        actions = QHBoxLayout()
        self.login_button = QPushButton("Đăng nhập Facebook…")
        self.login_button.setToolTip(
            "Mở Chrome để đăng nhập, sau đó lưu phiên vào .auth/facebook.json")
        self.login_button.clicked.connect(self.login_now)
        self.open_check_button = QPushButton("Mở Chrome kiểm tra")
        self.open_check_button.setToolTip(
            "Mở Chrome thật bằng đúng phiên đã lưu để tự xem còn đăng nhập không. "
            "Bị đăng xuất thì đăng nhập lại ngay trong cửa sổ đó, phiên mới tự lưu.")
        self.open_check_button.clicked.connect(lambda: self.login_now(open_check=True))
        self.check_button = QPushButton("Kiểm tra phiên Chrome")
        self.check_button.clicked.connect(self.check_session)
        self.run_button = QPushButton("Bắt đầu thu thập")
        self.run_button.setObjectName("Primary")
        self.run_button.clicked.connect(self.start)
        self.pause_button = QPushButton("Tạm dừng")
        self.pause_button.clicked.connect(self.pause)
        self.resume_button = QPushButton("Tiếp tục")
        self.resume_button.clicked.connect(self.resume)
        self.stop_button = QPushButton("Dừng")
        self.stop_button.clicked.connect(self.stop)
        for button in (self.pause_button, self.resume_button, self.stop_button):
            button.setEnabled(False)
        self.clear_button = QPushButton("Xoá log")
        self.clear_button.clicked.connect(self.clear_log)
        actions.addWidget(self.login_button)
        actions.addWidget(self.open_check_button)
        actions.addWidget(self.check_button)
        actions.addWidget(self.run_button)
        actions.addWidget(self.pause_button)
        actions.addWidget(self.resume_button)
        actions.addWidget(self.stop_button)
        actions.addWidget(self.clear_button)
        actions.addStretch()
        layout.addLayout(actions)

        self.session_label = QLabel("Chưa kiểm tra phiên.")
        self.session_label.setObjectName("PageSub")
        layout.addWidget(self.session_label)

        self.progress = ProgressPanel()
        layout.addWidget(self.progress)

        log_card = QFrame()
        log_card.setObjectName("Card")
        log_layout = QVBoxLayout(log_card)
        log_layout.setContentsMargins(16, 12, 16, 12)
        log_header = QHBoxLayout()
        log_title = QLabel("Log trực tiếp")
        log_title.setObjectName("CardTitle")
        self.log_badge = QLabel("0 hồ sơ")
        self.log_badge.setObjectName("PageSub")
        log_header.addWidget(log_title)
        log_header.addStretch()
        log_header.addWidget(self.log_badge)
        log_layout.addLayout(log_header)
        self.log = LogView()
        self.log.setMinimumHeight(240)
        log_layout.addWidget(self.log)
        layout.addWidget(log_card, 1)

        note = QLabel(
            "Headless dùng cùng cookies và Chrome binary nên giảm khác biệt fingerprint so với Chromium. "
            "Nếu bị chặn, tắt headless và chạy lại. Không hỗ trợ vượt giới hạn truy cập.")
        note.setWordWrap(True)
        note.setObjectName("PageSub")
        layout.addWidget(note)

    def _on_headless_toggle(self, checked: bool) -> None:
        self.notify.emit(
            "Đã bật chế độ chạy ẩn — Chrome sẽ không hiện cửa sổ." if checked
            else "Đã tắt chế độ ẩn — Chrome sẽ hiện để quan sát.", "info")

    def _clamp_enrich(self, limit: int) -> None:
        """Số hồ sơ enrich không vượt quá giới hạn thu thập.

        Đặt trực tiếp maximum của spinbox để người dùng không nhập vượt,
        nhưng vẫn cho phép giá trị lớn (500, 1000…) trong giới hạn thu thập.
        """
        self.enrich.setMaximum(max(0, limit))
        if self.enrich.value() > limit:
            self.enrich.setValue(limit)

    def _on_enrich_all(self, checked: bool) -> None:
        """Tích: ô số hiện "Bằng số bạn bè quét được"; bỏ tích: trả lại số đã nhập."""
        self.enrich.blockSignals(True)
        if checked:
            if self.enrich.value() > 0:
                self._enrich_manual = self.enrich.value()
            self.enrich.setSpecialValueText("Bằng số bạn bè quét được")
            self.enrich.setValue(0)
        else:
            self.enrich.setSpecialValueText("Không đọc chỉ số")
            self.enrich.setValue(min(self._enrich_manual, self.enrich.maximum()))
        self.enrich.blockSignals(False)
        self.enrich.setEnabled(not checked)

    def _effective_enrich(self) -> int:
        """Số hồ sơ đọc chỉ số; ``pipeline.ENRICH_ALL`` = toàn bộ bạn bè quét được."""
        if self.enrich_all.isChecked():
            return pipeline.ENRICH_ALL
        return min(self.enrich.value(), self.limit.value())

    def clear_log(self) -> None:
        self.log.clear_log()
        self.friend_count = 0
        self.enriched_count = 0
        self.enrich_pending = None
        self._update_badge()

    def _update_badge(self) -> None:
        found = (f"{self.friend_count}/{self.displayed_total}" if self.displayed_total
                 else str(self.friend_count))
        text = f"{found} hồ sơ · {self.enriched_count} đã đọc chỉ số"
        pending = getattr(self, "enrich_pending", None)
        if pending:
            text += f" · {pending} đang chờ"
        self.log_badge.setText(text)

    def login_now(self, open_check: bool = False) -> None:
        """Mở Chrome để đăng nhập (hoặc ``open_check``: mở bằng phiên đã lưu để kiểm tra).

        Chạy tiến trình riêng nên không chặn giao diện.
        """
        import subprocess
        import sys

        try:
            from app_paths import app_dir, is_frozen

            base = app_dir()
            frozen = is_frozen()
        except Exception:
            base = Path(__file__).resolve().parents[1]
            frozen = False
        extra = ["--open"] if open_check else []
        if frozen:
            command = [sys.executable, "--login", *extra]
            flags = 0
        else:
            # Dùng login.bat để cửa sổ console giữ lại thông báo (pause).
            command = ["cmd", "/c", str(base / "login.bat"), *extra]
            flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
        try:
            subprocess.Popen(command, cwd=str(base), creationflags=flags)
        except OSError as exc:
            QMessageBox.critical(self, "Không mở được Chrome", str(exc))
            return
        if open_check:
            self.log.append_line(
                "Đã mở Chrome bằng phiên đã lưu — xem kết quả trong cửa sổ console và Chrome.", "info")
            self.session_label.setText("Đang mở Chrome bằng phiên đã lưu để kiểm tra…")
            self.notify.emit(
                "Chrome mở bằng phiên đã lưu. Bị đăng xuất thì đăng nhập lại ngay trong đó.", "info")
        else:
            self.log.append_line(
                "Đã mở Chrome để đăng nhập Facebook — đăng nhập trong cửa sổ đó.", "info")
            self.session_label.setText("Đang chờ đăng nhập trong Chrome…")
            self.notify.emit(
                "Đăng nhập trong cửa sổ Chrome vừa mở; xong sẽ tự lưu phiên.", "info")
        self._login_ticks = 0
        self._login_timer.start()

    def _poll_login(self) -> None:
        """Theo dõi tệp phiên để cập nhật giao diện ngay khi đăng nhập xong."""
        from app_paths import auth_file

        self._login_ticks += 1
        path = auth_file()
        if path.is_file() and chrome_profile.summarize_auth_file(path).get("ok"):
            self._login_timer.stop()
            self.chrome_copy.setText(str(path))
            self.log.append_line(f"Đã lưu phiên đăng nhập: {path}", "success")
            self.check_session()
        elif self._login_ticks > 150:
            self._login_timer.stop()
            self.session_label.setText(
                "Chưa thấy phiên mới — hoàn tất đăng nhập rồi bấm Kiểm tra phiên Chrome.")

    def pick_copy(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Chọn thư mục bản sao profile Chrome")
        if path:
            self.chrome_copy.setText(path)

    def pick_auth_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Chọn tệp phiên Facebook", str(Path.home()), "Phiên (*.json)")
        if path:
            self.chrome_copy.setText(path)
            self.check_session()

    def check_session(self) -> None:
        source = self.chrome_copy.text().strip()
        path = Path(source)
        if path.is_file() and path.suffix.lower() == ".json":
            health = chrome_profile.summarize_auth_file(path)
            label = "tệp phiên"
        elif (path / "Local State").is_file():
            health = chrome_profile.summarize(path)
            label = "bản sao Chrome"
        else:
            QMessageBox.warning(
                self, "Không thấy phiên",
                "Chọn tệp phiên .auth/facebook.json hoặc thư mục bản sao Chrome có 'Local State'.")
            return
        if health.get("ok"):
            message = f"Tệp phiên có cookie đăng nhập · {label} · {health.get('cookies', 0)} cookies"
            if label == "tệp phiên":
                message += (" · chưa xác minh với Facebook: bấm 'Mở Chrome kiểm tra' "
                            "để biết phiên còn đăng nhập thật không")
            self.session_label.setText(message)
            self.log.append_line(message, "success")
            self.notify.emit("Phiên Facebook hợp lệ", "success")
        else:
            message = f"Phiên không hợp lệ · {health.get('reason', 'thiếu cookies đăng nhập')}"
            self.session_label.setText(message)
            self.log.append_line(message, "error")
            self.notify.emit("Phiên Facebook không hợp lệ", "error")

    def start(self) -> None:
        url = self.profile_url.text().strip()
        if not url.lower().startswith("https://www.facebook.com/"):
            QMessageBox.warning(self, "URL không hợp lệ",
                                "Nhập URL profile Facebook bắt đầu bằng https://www.facebook.com/")
            return
        copy = Path(self.chrome_copy.text())
        is_auth_file = copy.is_file() and copy.suffix.lower() == ".json"
        if not is_auth_file and not (copy / "Local State").is_file():
            QMessageBox.warning(self, "Thiếu phiên",
                                "Chọn tệp .auth/facebook.json hoặc thư mục bản sao Chrome.")
            return
        self.friend_count = 0
        self.enriched_count = 0
        self.enrich_pending = None
        self.displayed_total = None
        self._update_badge()
        effective = self._effective_enrich()
        enrich_text = ("toàn bộ bạn bè quét được" if effective == pipeline.ENRICH_ALL
                       else str(effective))
        mode = (f"{self.workers.value()} luồng song song với bước quét" if self.workers.value()
                else "tuần tự sau khi quét")
        self.log.append_line(
            f"Bắt đầu thu thập · giới hạn {self.limit.value()} · đọc chỉ số {enrich_text} "
            f"({mode}) · {'headless' if self.headless.isChecked() else 'có cửa sổ'}", "info")
        if effective > 60 and not self.workers.value():
            minutes = max(1, round(effective * 2.5 / 60))
            self.log.append_line(
                f"Đọc chỉ số {effective} hồ sơ có thể mất khoảng {minutes} phút.", "warning")
            self.notify.emit(f"Đang đọc chỉ số {effective} hồ sơ — ước tính ~{minutes} phút.", "warning")
        self.notify.emit("Đã bắt đầu thu thập. Log cập nhật trực tiếp bên dưới.", "info")

        self.run_button.setEnabled(False)
        self.check_button.setEnabled(False)
        self.login_button.setEnabled(False)
        self.open_check_button.setEnabled(False)
        self.pause_button.setEnabled(True)
        self.resume_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.progress.busy("Đang khởi động Chrome…")
        self.session_label.setText("Đang thu thập…")

        from collectors.run_control import RunControl

        self.control = RunControl()
        self.thread = QThread(self)
        self.worker = CollectWorker(str(copy), url, self.limit.value(), self._effective_enrich(),
                                    self.headless.isChecked(), self.expected_total.value(),
                                    control=self.control, workers=self.workers.value(),
                                    idle_rounds=self.idle_rounds.value())
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.event.connect(self.on_event)
        self.worker.finished.connect(self.done)
        self.worker.failed.connect(self.failed)
        self.thread.start()

    def on_event(self, kind: str, payload: dict) -> None:
        if kind == "friend":
            self.friend_count = payload.get("index", self.friend_count + 1)
            self.log.append_line(
                f"Đã thu thập #{self.friend_count}: {payload.get('name') or 'không tên'} "
                f"(ID {payload.get('id') or '—'})", "success")
            prefix = f"Đang thu thập — {self.friend_count}"
            if self.displayed_total:
                prefix += f"/{self.displayed_total}"
            self.progress.set_state(
                f"{prefix} hồ sơ", self._percent(), payload.get("name") or "")
            self._update_badge()
        elif kind == "enrich":
            self.enriched_count = payload.get("index", 0)
            total = payload.get("total", 0)
            self.enrich_pending = payload.get("pending")
            locked = " · BỊ KHÓA" if payload.get("locked") else ""
            worker = f"[luồng {payload['worker']}] " if payload.get("worker") else ""
            queue = ""
            if payload.get("pending") is not None:
                queue = f" · chờ {payload['pending']}"
                if payload.get("scanning"):
                    queue += " · đang quét song song"
            self.log.append_line(
                f"{worker}Đọc chỉ số {payload.get('index')}/{total}: {payload.get('name') or '—'} · "
                f"bạn bè {self._num(payload.get('friends'))} · follow {self._num(payload.get('followers'))}"
                f"{locked}{queue}", "warning" if payload.get("locked") else "info")
            self._update_badge()
        elif kind == "total":
            self.displayed_total = payload.get("displayed_total")
            if self.displayed_total:
                self.log.append_line(
                    f"Trang hiển thị {self.displayed_total} bạn bè — mục tiêu lấy đủ", "info")
                self.progress.set_state(
                    f"Đang thu thập — 0/{self.displayed_total} hồ sơ", 0)
                self._update_badge()
        elif kind == "phase":
            percent = payload.get("percent")
            self.progress.set_state(payload.get("name", "Đang chạy"), percent)
            if payload.get("displayed_total"):
                self.displayed_total = payload["displayed_total"]
        elif kind == "status":
            long_enrich = (payload.get("enrich_total") or 0) > 60
            self.log.append_line(payload.get("message", ""), "warning" if long_enrich else "info")
            if payload.get("enrich_total"):
                self.notify.emit(payload.get("message", ""), "warning" if long_enrich else "info")
            if payload.get("displayed_total"):
                self.displayed_total = payload["displayed_total"]

    def _percent(self) -> int | None:
        """Tiến trình theo số bạn bè hiển thị, nếu đọc được."""
        if not self.displayed_total:
            return None
        return min(99, int(self.friend_count / max(self.displayed_total, 1) * 100))

    @staticmethod
    def _num(value) -> str:
        return "—" if value is None else f"{value:,}".replace(",", ".")

    def done(self, result: dict) -> None:
        self._stop()
        summary = result.get("summary", {})
        meta = result.get("metadata", {}) or {}
        displayed = meta.get("displayed_total")
        found = summary.get("profiles", 0)
        status_text = f"{found}" + (f"/{displayed}" if displayed else "") + " hồ sơ"
        detail = f"{summary.get('high_reach', 0)} tầm ảnh hưởng cao"
        if displayed and found < displayed:
            detail += f" · thiếu {displayed - found}"
        stopped = meta.get("stop_reason") == "user_stop"
        title = "Đã dừng — báo cáo từ dữ liệu đã thu" if stopped else "Hoàn tất"
        self.progress.set_state(title, 100, f"{status_text} · {detail}")
        self.log.append_line(
            f"{title}: {status_text}, trùng {summary.get('duplicates', 0)}, "
            f"tầng cao {summary.get('high_reach', 0)}", "warning" if stopped else "success")
        if meta.get("paused_count"):
            self.log.append_line(f"Đã tạm dừng {meta['paused_count']} lần trong phiên này", "info")
        if displayed and found < displayed:
            self.log.append_line(
                f"Facebook không trả thêm sau {meta.get('rounds', 0)} vòng cuộn. "
                f"Đã lấy {found}/{displayed} hồ sơ — xem chi tiết trong báo cáo.",
                "warning")
        self.session_label.setText(f"Hoàn tất · {status_text} · {detail}")
        kind = "success" if not displayed or found >= displayed else "warning"
        self.notify.emit(f"Thu thập xong {status_text}.", kind)
        path = Path(result.get("json", ""))
        if path.is_file():
            import json

            self.report_ready.emit(json.loads(path.read_text(encoding="utf-8")), str(path))

    def failed(self, message: str) -> None:
        self._stop()
        self.progress.set_state("Thu thập thất bại", 0, message[:120])
        self.log.append_line(message, "error")
        self.session_label.setText("Thu thập thất bại.")
        self.notify.emit("Thu thập thất bại — xem log để biết chi tiết.", "error")
        QMessageBox.critical(self, "Thu thập thất bại", message)

    def pause(self) -> None:
        if not self.control or self.control.is_stopped:
            return
        if self.control.pause():
            self.pause_button.setEnabled(False)
            self.resume_button.setEnabled(True)
            self.progress.set_state("Đã tạm dừng — chờ tiếp tục", None,
                                    f"Giữ {self.friend_count} hồ sơ đã thu")
            self.session_label.setText("Đã tạm dừng.")
            self.log.append_line(
                f"Tạm dừng tại vòng hiện tại, đã giữ {self.friend_count} hồ sơ", "warning")
            self.notify.emit("Đã tạm dừng thu thập.", "warning")

    def resume(self) -> None:
        if not self.control or not self.control.is_paused:
            return
        if self.control.resume():
            self.pause_button.setEnabled(True)
            self.resume_button.setEnabled(False)
            self.progress.busy("Đang thu thập…")
            self.session_label.setText("Đang thu thập…")
            self.log.append_line("Tiếp tục thu thập", "success")
            self.notify.emit("Tiếp tục thu thập.", "success")

    def stop(self) -> None:
        if not self.control or self.control.is_stopped:
            return
        self.control.stop()
        self.pause_button.setEnabled(False)
        self.resume_button.setEnabled(False)
        self.stop_button.setEnabled(False)
        self.progress.set_state("Đang dừng — hoàn tất báo cáo từ dữ liệu đã thu", None,
                                f"Đã giữ {self.friend_count} hồ sơ")
        self.session_label.setText("Đang dừng…")
        self.log.append_line(
            f"Yêu cầu dừng — sẽ tạo báo cáo từ {self.friend_count} hồ sơ đã thu", "warning")
        self.notify.emit("Đang dừng và tạo báo cáo từ dữ liệu đã thu.", "warning")

    def _stop(self) -> None:
        self.run_button.setEnabled(True)
        self.check_button.setEnabled(True)
        self.login_button.setEnabled(True)
        self.open_check_button.setEnabled(True)
        self.pause_button.setEnabled(False)
        self.resume_button.setEnabled(False)
        self.stop_button.setEnabled(False)
        if self.control:
            self.control.stop()
        if self.thread:
            self.thread.quit()
            self.thread.wait(15000)
            self.thread = None
        self.control = None

    def is_running(self) -> bool:
        return self.thread is not None
