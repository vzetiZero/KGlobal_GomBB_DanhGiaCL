"""Quality Analyzer, Business Evaluator, Classification, Review, Export, AI Summary."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, Qt, QThread, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QPushButton, QTableWidget, QTextBrowser, QVBoxLayout, QWidget,
)

from services import ai_summary, excel_export, scoring, sources
from ui.dashboard import DistributionBar
from ui.theme import ACCENT, LABEL_COLOR, LABEL_VI, MUTED, SUCCESS, WARNING
from ui.widgets import ScoreBar, StatusChip


def _card(title: str) -> QFrame:
    frame = QFrame()
    frame.setObjectName("Card")
    box = QVBoxLayout(frame)
    box.setContentsMargins(18, 16, 18, 16)
    heading = QLabel(title)
    heading.setObjectName("CardTitle")
    box.addWidget(heading)
    return frame


def _exports_path() -> Path:
    """Thư mục exports cạnh exe khi build, hoặc trong mã nguồn khi chạy rời."""
    try:
        from app_paths import exports_dir

        return exports_dir()
    except Exception:
        return Path(__file__).resolve().parents[1] / "exports"


def _page_header(title: str, subtitle: str) -> tuple[QWidget, QVBoxLayout]:
    widget = QWidget()
    widget.setObjectName("Page")
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(4, 4, 12, 12)
    layout.setSpacing(12)
    heading = QLabel(title)
    heading.setObjectName("PageTitle")
    sub = QLabel(subtitle)
    sub.setObjectName("PageSub")
    layout.addWidget(heading)
    layout.addWidget(sub)
    return widget, layout


class QualityPage(QWidget):
    """Phân bố điểm chất lượng dữ liệu và danh sách hồ sơ cần xem lại."""

    def __init__(self, parent=None):
        super().__init__(parent)
        widget, layout = _page_header("Phân tích chất lượng", "Phân bố điểm chất lượng dữ liệu (DQ) và các thành phần")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(widget)

        self.summary_card = _card("Điểm trung bình")
        self.dq_bar = ScoreBar("Profile Data Quality", SUCCESS)
        self.bf_bar = ScoreBar("Business Fit", ACCENT)
        self.cov_bar = ScoreBar("Evidence Coverage", WARNING)
        for bar in (self.dq_bar, self.bf_bar, self.cov_bar):
            self.summary_card.layout().addWidget(bar)
        layout.addWidget(self.summary_card)

        self.parts_card = _card("Thành phần DQ trung bình")
        self.parts = {}
        for key, name in (("completeness", "Completeness"), ("validity", "Validity"),
                          ("reliability", "Reliability"), ("structure", "Structure")):
            bar = ScoreBar(name, ACCENT)
            self.parts[key] = bar
            self.parts_card.layout().addWidget(bar)
        layout.addWidget(self.parts_card)

        self.dist_card = _card("Phân bố phân loại")
        self.dist = DistributionBar("")
        self.dist_card.layout().addWidget(self.dist)
        layout.addWidget(self.dist_card)
        layout.addStretch()

    def load(self, report: dict | None) -> None:
        rows = (report or {}).get("results", [])
        dq = [r["dq_score"] for r in rows if r.get("dq_score") is not None]
        bf = [r["bf_score"] for r in rows if r.get("bf_score") is not None]
        cov = [r["bf_coverage"] for r in rows if r.get("bf_coverage") is not None]
        self.dq_bar.set_value(sum(dq) / len(dq) if dq else None)
        self.bf_bar.set_value(sum(bf) / len(bf) if bf else None)
        self.cov_bar.set_value(sum(cov) / len(cov) if cov else None)
        for bar in self.parts.values():
            bar.set_value(None)
        summary = (report or {}).get("summary", {})
        total = len(rows) or 1
        self.dist.set_data(
            sorted([(LABEL_VI.get(k, k), v, LABEL_COLOR.get(k, MUTED))
                    for k, v in summary.get("classified", {}).items()], key=lambda x: -x[1]), total)


class EvaluatorPage(QWidget):
    """Cấu hình trọng số/ngưỡng và chạy lại chấm điểm trên báo cáo hiện có."""

    criteria_changed = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        widget, layout = _page_header(
            "Tiêu chí nghiệp vụ",
            "Tiêu chí dùng để tính mức phù hợp nghiệp vụ. Không dùng thuộc tính nhạy cảm.")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(widget)

        card = _card("Tiêu chí chiến dịch")
        grid = QGridLayout()
        self.keywords = QLineEdit()
        self.keywords.setPlaceholderText("túi xách, phụ kiện, bán buôn")
        self.categories = QLineEdit()
        self.categories.setPlaceholderText("retail, thời trang")
        self.partnership = QLineEdit()
        self.partnership.setText("hợp tác, đối tác, bán buôn, sỉ")
        for index, (caption, widget_) in enumerate((("Từ khoá ngành", self.keywords),
                                                    ("Danh mục", self.categories),
                                                    ("Từ khoá hợp tác", self.partnership))):
            label = QLabel(caption)
            label.setObjectName("RowLabel")
            grid.addWidget(label, index, 0)
            grid.addWidget(widget_, index, 1)
        card.layout().addLayout(grid)

        weights = QLabel("Trọng số BF: liên quan 35% · hợp tác 30% · nhu cầu 20% · bằng chứng 15%")
        weights.setObjectName("PageSub")
        card.layout().addWidget(weights)
        layout.addWidget(card)

        thresholds = _card("Ngưỡng phân loại")
        tgrid = QGridLayout()
        self.strong_dq = self._spin(80)
        self.strong_bf = self._spin(80)
        self.potential_dq = self._spin(60)
        self.potential_bf = self._spin(65)
        self.min_coverage = self._spin(50)
        items = [("Strong: DQ ≥", self.strong_dq), ("Strong: BF ≥", self.strong_bf),
                 ("Potential: DQ ≥", self.potential_dq), ("Potential: BF ≥", self.potential_bf),
                 ("Độ phủ tối thiểu %", self.min_coverage)]
        for index, (caption, widget_) in enumerate(items):
            label = QLabel(caption)
            label.setObjectName("RowLabel")
            tgrid.addWidget(label, index // 2, (index % 2) * 2)
            tgrid.addWidget(widget_, index // 2, (index % 2) * 2 + 1)
        thresholds.layout().addLayout(tgrid)
        layout.addWidget(thresholds)

        actions = QHBoxLayout()
        apply_button = QPushButton("Áp dụng tiêu chí")
        apply_button.setObjectName("Primary")
        apply_button.clicked.connect(self.emit_criteria)
        actions.addWidget(apply_button)
        actions.addStretch()
        layout.addLayout(actions)
        layout.addStretch()

    @staticmethod
    def _spin(value: float) -> QDoubleSpinBox:
        spin = QDoubleSpinBox()
        spin.setRange(0, 100)
        spin.setValue(value)
        spin.setSingleStep(5)
        return spin

    def emit_criteria(self) -> None:
        self.criteria_changed.emit(self.criteria())

    def criteria(self) -> dict:
        return {
            "name": "Tiêu chí tùy chỉnh",
            "keywords": [x.strip() for x in self.keywords.text().split(",") if x.strip()],
            "categories": [x.strip() for x in self.categories.text().split(",") if x.strip()],
            "partnership_terms": [x.strip() for x in self.partnership.text().split(",") if x.strip()],
            "thresholds": {
                "strong": self.strong_dq.value(), "strong_bf": self.strong_bf.value(),
                "potential": self.potential_dq.value(), "potential_bf": self.potential_bf.value(),
                "min_coverage": self.min_coverage.value(),
            },
        }


THRESHOLD_HINT = {
    "STRONG_MATCH": "DQ≥80 và BF≥80",
    "POTENTIAL_MATCH": "DQ≥60 và BF≥65",
    "NEEDS_MORE_DATA": "BF đạt nhưng DQ thấp",
    "LOW_EVIDENCE": "BF 40–65",
    "LOW_MATCH": "BF<40 với độ phủ đủ",
    "INSUFFICIENT_DATA": "độ phủ<50% hoặc thiếu mô tả nghề nghiệp",
    "LOCKED_PROFILE": "trang bị khóa — chưa đánh giá",
}


class ClassificationPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        widget, layout = _page_header("Phân nhóm", "Nhóm theo điểm, mức quan sát và tầm ảnh hưởng")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(widget)
        self.table_card = _card("Phân loại")
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Nhóm", "Số hồ sơ", "Tỷ lệ", "Điều kiện"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionMode(QTableWidget.NoSelection)
        self.table.setShowGrid(False)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setMinimumHeight(150)
        self.table.setMaximumHeight(260)
        self.table_card.layout().addWidget(self.table)
        layout.addWidget(self.table_card)
        self.reach_card = _card("Tầm ảnh hưởng")
        self.reach = DistributionBar("")
        self.reach_card.layout().addWidget(self.reach)
        layout.addWidget(self.reach_card)
        layout.addStretch()

    def load(self, report: dict | None) -> None:
        from PySide6.QtWidgets import QTableWidgetItem
        from PySide6.QtGui import QColor

        rows = (report or {}).get("results", [])
        summary = (report or {}).get("summary", {})
        classified = summary.get("classified", {})
        self.table.setRowCount(0)
        if not rows:
            return
        ordered = sorted(classified.items(), key=lambda item: -item[1])
        self.table.setRowCount(len(ordered))
        for index, (key, count) in enumerate(ordered):
            color = QColor(LABEL_COLOR.get(key, MUTED))
            name_item = QTableWidgetItem(LABEL_VI.get(key, key))
            name_item.setForeground(color)
            font = name_item.font()
            font.setBold(True)
            name_item.setFont(font)
            count_item = QTableWidgetItem(str(count))
            count_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            pct_item = QTableWidgetItem(f"{count / len(rows) * 100:.0f}%")
            pct_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            hint_item = QTableWidgetItem(THRESHOLD_HINT.get(key, ""))
            hint_item.setForeground(QColor(MUTED))
            for column, item in enumerate((name_item, count_item, pct_item, hint_item)):
                self.table.setItem(index, column, item)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, header.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, header.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, header.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, header.ResizeMode.Stretch)
        total = len(rows) or 1
        tiers = summary.get("reach_tiers", {})
        self.reach.set_data([("Tầm ảnh hưởng cao", tiers.get("HIGH", 0), SUCCESS),
                             ("Trung bình", tiers.get("MEDIUM", 0), WARNING),
                             ("Thấp", tiers.get("LOW", 0), MUTED),
                             ("Chưa quan sát được", tiers.get("UNKNOWN", 0), "#8c959f")], total)


class ReviewPage(QWidget):
    """Duyệt hồ sơ: ghi đè nhãn kèm lý do, lưu vào báo cáo."""

    def __init__(self, parent=None):
        super().__init__(parent)
        widget, layout = _page_header("Duyệt kết quả", "Duyệt hồ sơ và ghi đè nhãn; bắt buộc nhập lý do")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(widget)
        card = _card("Ghi đè phân loại")
        grid = QGridLayout()
        self.selector = QComboBox()
        self.selector.setMinimumWidth(320)
        self.new_label = QComboBox()
        for key, text in LABEL_VI.items():
            self.new_label.addItem(text, key)
        self.reason = QLineEdit()
        self.reason.setPlaceholderText("Lý do chỉnh sửa (bắt buộc)")
        self.save_button = QPushButton("Lưu chỉnh sửa")
        self.save_button.setObjectName("Primary")
        self.save_button.clicked.connect(self.save)
        grid.addWidget(QLabel("Hồ sơ"), 0, 0)
        grid.addWidget(self.selector, 0, 1, 1, 2)
        grid.addWidget(QLabel("Nhãn mới"), 1, 0)
        grid.addWidget(self.new_label, 1, 1, 1, 2)
        grid.addWidget(QLabel("Lý do"), 2, 0)
        grid.addWidget(self.reason, 2, 1)
        grid.addWidget(self.save_button, 2, 2)
        card.layout().addLayout(grid)
        self.status = QLabel("Chưa có dữ liệu")
        self.status.setObjectName("PageSub")
        card.layout().addWidget(self.status)
        layout.addWidget(card)

        log_card = _card("Lịch sử duyệt")
        self.log_table = QTableWidget(0, 4)
        self.log_table.setHorizontalHeaderLabels(["Hồ sơ", "Nhãn cũ", "Nhãn mới", "Lý do"])
        self.log_table.verticalHeader().setVisible(False)
        self.log_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.log_table.setMinimumHeight(200)
        self.log_table.horizontalHeader().setStretchLastSection(True)
        log_card.layout().addWidget(self.log_table)
        layout.addWidget(log_card)
        layout.addStretch()
        self.report: dict | None = None
        self.log: list[dict] = []

    def load(self, report: dict | None) -> None:
        self.report = report
        self.selector.clear()
        self.log = list((report or {}).get("metadata", {}).get("review_log", []))
        self._refresh_log()
        for row in (report or {}).get("results", [])[:2000]:
            name = row.get("name") or row.get("id") or "—"
            label = LABEL_VI.get(row.get("classification"), "—")
            self.selector.addItem(f"{name} · {label}", row.get("id"))
        self.status.setText(f"{self.selector.count()} hồ sơ có thể duyệt")

    def _refresh_log(self) -> None:
        from PySide6.QtWidgets import QTableWidgetItem

        self.log_table.setRowCount(len(self.log))
        for index, entry in enumerate(self.log):
            values = [str(entry.get("profile_id", "")),
                      LABEL_VI.get(entry.get("old"), entry.get("old") or ""),
                      LABEL_VI.get(entry.get("new"), entry.get("new") or ""),
                      entry.get("reason", "")]
            for column, value in enumerate(values):
                self.log_table.setItem(index, column, QTableWidgetItem(value))

    def save(self) -> None:
        if not self.report:
            QMessageBox.information(self, "Chưa có dữ liệu", "Mở hoặc import báo cáo trước khi duyệt.")
            return
        reason = self.reason.text().strip()
        if len(reason) < 5:
            QMessageBox.warning(self, "Thiếu lý do", "Nhập lý do ít nhất 5 ký tự để truy vết thay đổi.")
            return
        profile_id = self.selector.currentData()
        new_label = self.new_label.currentData()
        for row in self.report.get("results", []):
            if row.get("id") == profile_id:
                old = row.get("classification")
                row["classification"] = new_label
                row["reason"] = f"[Duyệt thủ công] {reason} (trước: {old})"
                row["reviewed"] = True
                self.log.append({"profile_id": profile_id, "old": old, "new": new_label, "reason": reason})
                break
        self.report.setdefault("metadata", {})["review_log"] = self.log
        self._refresh_log()
        self.status.setText(f"Đã ghi đè {profile_id}: {LABEL_VI.get(new_label, new_label)}")
        self.selector.setItemText(self.selector.currentIndex(),
                                  f"{self.selector.currentText().split(' · ')[0]} · {LABEL_VI.get(new_label, '')}")
        self.reason.clear()


class AiWorker(QObject):
    finished = Signal(dict)
    failed = Signal(str)

    def __init__(self, report: dict, model: str):
        super().__init__()
        self.report, self.model = report, model

    def run(self) -> None:
        try:
            result = ai_summary.analyze(self.report.get("results", []), self.report.get("summary", {}),
                                        self.report.get("metadata", {}).get("criteria", {}), model=self.model)
        except RuntimeError as exc:
            self.failed.emit(str(exc))
            return
        result["model"] = self.model
        self.finished.emit(result)


class AiPage(QWidget):
    """Tổng hợp bằng AI: nhóm quan sát được, cảnh báo và hành động tiếp theo."""

    def __init__(self, parent=None):
        super().__init__(parent)
        widget, layout = _page_header(
            "Phân tích AI",
            "Tổng hợp nhận định từ dữ liệu đã quan sát bằng model trong cấu hình OpenCode")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(widget)

        controls = QFrame()
        controls.setObjectName("Card")
        row = QHBoxLayout(controls)
        row.setContentsMargins(16, 12, 16, 12)
        self.model = QComboBox()
        self.provider = ai_summary.load_provider()
        for name in ai_summary.available_models(self.provider):
            self.model.addItem(name, name)
        index = self.model.findData("gpt-6.2-astra")
        if index >= 0:
            self.model.setCurrentIndex(index)
        self.run_button = QPushButton("Phân tích bằng AI")
        self.run_button.setObjectName("Primary")
        self.run_button.clicked.connect(self.run_ai)
        self.key_status = QLabel(
            "API: đã cấu hình" if ai_summary.is_configured(self.provider) else "API: chưa cấu hình")
        self.key_status.setObjectName("PageSub")
        self.key_status.setMinimumWidth(130)
        row.addWidget(QLabel("Model"))
        row.addWidget(self.model, 1)
        row.addWidget(self.key_status)
        row.addWidget(self.run_button)
        layout.addWidget(controls)

        self.output = QTextBrowser()
        self.output.setHtml("<p style='color:#57606a'>Bấm “Phân tích bằng AI” sau khi mở báo cáo. "
                            "AI chỉ diễn giải dữ liệu đã có, không tạo bằng chứng mới.</p>")
        layout.addWidget(self.output, 1)
        self.thread: QThread | None = None
        self.worker: AiWorker | None = None

    def run_ai(self) -> None:
        report = getattr(self, "_report", None)
        if not report:
            QMessageBox.information(self, "Chưa có báo cáo", "Mở báo cáo trước khi phân tích.")
            return
        if not ai_summary.is_configured(self.provider):
            QMessageBox.warning(self, "Thiếu API key", "Chưa cấu hình API key cho provider vilao trong OpenCode.")
            return
        self.run_button.setEnabled(False)
        self.output.setHtml("<p>Đang gửi dữ liệu đã ẩn bớt trường nhạy cảm tới model…</p>")
        self.thread = QThread(self)
        self.worker = AiWorker(report, self.model.currentData())
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.finished.connect(self.render)
        self.worker.failed.connect(self.fail)
        self.thread.start()

    def load(self, report: dict | None) -> None:
        self._report = report

    def render(self, result: dict) -> None:
        self._stop()
        report = getattr(self, "_report", None)
        if report is not None:
            report.setdefault("metadata", {})["ai_summary"] = result
        groups = "".join(
            f"<tr><td style='padding:6px 8px'><b>{g['label']}</b></td>"
            f"<td style='padding:6px 8px' align='right'>{g['count']}</td>"
            f"<td style='padding:6px 8px;color:#57606a'>{g['criteria']}</td></tr>"
            for g in result.get("groups", []))
        def bullets(items: list[str]) -> str:
            return "<ul>" + "".join(f"<li>{x}</li>" for x in items) + "</ul>" if items else "<p>—</p>"
        model = result.get("model") or ""
        usage = result.get("usage") or {}
        tokens = usage.get("total_tokens")
        self.output.setHtml(
            f"<h3>Tổng hợp</h3><p>{result.get('summary', '')}</p>"
            f"<h3>Nhóm quan sát được</h3><table width='100%' cellspacing='0'>{groups}</table>"
            f"<h3>Nhận định</h3>{bullets(result.get('observations', []))}"
            f"<h3>Chưa chứng minh được</h3>{bullets(result.get('cautions', []))}"
            f"<h3>Hành động tiếp theo</h3>{bullets(result.get('next_actions', []))}"
            f"<p style='color:#8c959f'>Model: {model}"
            + (f" · tokens: {tokens}" if tokens else "") +
            "<br>AI không xác nhận danh tính, không suy đoán thuộc tính nhạy cảm.</p>")

    def fail(self, message: str) -> None:
        self._stop()
        self.output.setHtml(f"<p style='color:#a40e26'><b>Lỗi AI:</b> {message}</p>")

    def _stop(self) -> None:
        self.run_button.setEnabled(True)
        if self.thread:
            self.thread.quit()
            self.thread.wait(3000)
            self.thread = None


class ExportPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        widget, layout = _page_header("Báo cáo & Xuất", "Xuất Excel, CSV hoặc JSON từ báo cáo đang mở")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(widget)
        card = _card("Xuất báo cáo")
        row = QHBoxLayout()
        self.excel = QPushButton("Xuất Excel (.xlsx)")
        self.excel.setObjectName("Primary")
        self.excel.clicked.connect(lambda: self.export("xlsx"))
        self.csv = QPushButton("Xuất CSV")
        self.csv.clicked.connect(lambda: self.export("csv"))
        self.json = QPushButton("Xuất JSON")
        self.json.clicked.connect(lambda: self.export("json"))
        row.addWidget(self.excel)
        row.addWidget(self.csv)
        row.addWidget(self.json)
        row.addStretch()
        card.layout().addLayout(row)
        note = QLabel("Excel gồm Summary, Profiles, Analysis, Import_Errors, Criteria. "
                      "Không xuất cookies/token. Chuỗi bắt đầu bằng =,+,-,@ được chặn công thức.")
        note.setWordWrap(True)
        note.setObjectName("PageSub")
        card.layout().addWidget(note)
        self.status = QLabel("Chưa có báo cáo")
        self.status.setObjectName("PageSub")
        card.layout().addWidget(self.status)
        layout.addWidget(card)

        by_uid = _card("Xuất theo UID nguồn")
        box = by_uid.layout()
        hint = QLabel("Mỗi lần thu thập là danh sách bạn bè của một người. Chọn UID profile "
                      "đầu vào để mở hoặc xuất riêng dữ liệu của người đó, không lẫn với người khác.")
        hint.setWordWrap(True)
        hint.setObjectName("PageSub")
        box.addWidget(hint)
        pick = QHBoxLayout()
        self.uid_combo = QComboBox()
        self.uid_combo.setMinimumWidth(420)
        self.uid_combo.currentIndexChanged.connect(self._show_uid)
        self.uid_refresh = QPushButton("Làm mới")
        self.uid_refresh.clicked.connect(self.refresh_uids)
        pick.addWidget(self.uid_combo, 1)
        pick.addWidget(self.uid_refresh)
        box.addLayout(pick)
        self.uid_detail = QLabel("")
        self.uid_detail.setObjectName("PageSub")
        self.uid_detail.setWordWrap(True)
        box.addWidget(self.uid_detail)
        self.merge_check = QCheckBox("Gộp mọi phiên của cùng UID (loại trùng theo ID bạn bè)")
        box.addWidget(self.merge_check)
        actions = QHBoxLayout()
        self.uid_open = QPushButton("Mở báo cáo UID này")
        self.uid_open.clicked.connect(self.open_uid)
        self.uid_export = QPushButton("Xuất UID này…")
        self.uid_export.setObjectName("Primary")
        self.uid_export.clicked.connect(self.export_uid)
        self.uid_export_all = QPushButton("Xuất tất cả theo UID…")
        self.uid_export_all.clicked.connect(self.export_all_uids)
        actions.addWidget(self.uid_open)
        actions.addWidget(self.uid_export)
        actions.addWidget(self.uid_export_all)
        actions.addStretch()
        box.addLayout(actions)
        self.uid_status = QLabel("")
        self.uid_status.setObjectName("PageSub")
        self.uid_status.setWordWrap(True)
        box.addWidget(self.uid_status)
        layout.addWidget(by_uid)
        layout.addStretch()
        self._report = None
        self._groups: list[dict] = []
        #: MainWindow gán hàm nạp báo cáo (Path) vào toàn bộ ứng dụng.
        self.open_report = None
        #: Chọn thư mục đích; test thay bằng hàm trả đường dẫn.
        self.pick_folder = lambda title: QFileDialog.getExistingDirectory(
            self, title, str(_exports_path()))
        self.refresh_uids()

    def load(self, report: dict | None) -> None:
        self._report = report
        uid = sources.report_uid(report) if report else None
        self.status.setText("Chưa có báo cáo" if not report else
                            f"Sẵn sàng xuất {len(report.get('results', []))} hồ sơ"
                            + (f" · UID nguồn {uid}" if uid else ""))
        self.refresh_uids(select=uid)

    # ----------------------------------------------------------- theo UID
    def refresh_uids(self, select: str | None = None) -> None:
        current = select if select is not None else self._current_uid()
        self._groups = sources.index(_exports_path())
        self.uid_combo.blockSignals(True)
        self.uid_combo.clear()
        for group in self._groups:
            self.uid_combo.addItem(sources.label(group), group["uid"])
        found = self.uid_combo.findData(current) if current is not None else -1
        self.uid_combo.setCurrentIndex(found if found >= 0 else (0 if self._groups else -1))
        self.uid_combo.blockSignals(False)
        for button in (self.uid_open, self.uid_export, self.uid_export_all):
            button.setEnabled(bool(self._groups))
        self._show_uid()

    def _current_uid(self) -> str | None:
        return self.uid_combo.currentData() if self.uid_combo.count() else None

    def _group(self) -> dict | None:
        index = self.uid_combo.currentIndex()
        return self._groups[index] if 0 <= index < len(self._groups) else None

    def _show_uid(self, *_args) -> None:
        group = self._group()
        if not group:
            self.uid_detail.setText("Chưa có báo cáo nào trong thư mục dữ liệu.")
            return
        latest = group["latest"]
        url = group.get("profile_url") or latest.get("source_name") or "—"
        self.uid_detail.setText(
            f"Profile: {url}\nPhiên mới nhất: {latest['path'].name} · "
            f"{len(group['sessions'])} phiên đã lưu")

    def open_uid(self) -> None:
        group = self._group()
        if group and callable(self.open_report):
            path = group["latest"]["path"]
            if self.merge_check.isChecked() and len(group["sessions"]) > 1:
                merged = sources.merge(group)
                target = path.with_name(f"._merged-{path.name}")
                import json

                target.write_text(json.dumps(merged, ensure_ascii=False), encoding="utf-8")
                try:
                    self.open_report(target)
                finally:
                    target.unlink(missing_ok=True)
            else:
                self.open_report(path)

    def export_uid(self) -> list[Path] | None:
        group = self._group()
        if not group:
            return None
        folder = self.pick_folder("Chọn thư mục lưu dữ liệu của UID này")
        if not folder:
            return None
        try:
            written = sources.export_group(group, Path(folder),
                                           merge_sessions=self.merge_check.isChecked())
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Không xuất được",
                                 f"Kiểm tra quyền ghi hoặc đóng file đang mở.\n{exc}")
            return None
        self.uid_status.setText(
            f"Đã xuất UID {group['uid'] or '(nhập từ tệp)'}: " + ", ".join(p.name for p in written))
        return written

    def export_all_uids(self) -> dict | None:
        if not self._groups:
            return None
        folder = self.pick_folder("Chọn thư mục: mỗi UID sẽ có một thư mục con")
        if not folder:
            return None
        try:
            written = sources.export_all(_exports_path(), Path(folder),
                                         merge_sessions=self.merge_check.isChecked())
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Không xuất được",
                                 f"Kiểm tra quyền ghi hoặc đóng file đang mở.\n{exc}")
            return None
        self.uid_status.setText(f"Đã xuất {len(written)} UID vào {folder}, mỗi UID một thư mục con.")
        return written

    def export(self, kind: str) -> None:
        if not self._report:
            QMessageBox.information(self, "Chưa có báo cáo", "Mở hoặc import báo cáo trước khi xuất.")
            return
        exports = _exports_path()
        uid = sources.report_uid(self._report)
        default = f"ffi-{sources.safe_uid(uid)}.{kind}" if uid else f"ffi-report.{kind}"
        path, _ = QFileDialog.getSaveFileName(self, "Lưu báo cáo",
                                              str(exports / default),
                                              f"{kind.upper()} (*.{kind})")
        if not path:
            return
        try:
            target = Path(path)
            if kind == "xlsx":
                temp = exports / "._export-source.json"
                import json

                exports.mkdir(parents=True, exist_ok=True)
                temp.write_text(json.dumps(self._report, ensure_ascii=False), encoding="utf-8")
                try:
                    excel_export.export(temp, target)
                finally:
                    temp.unlink(missing_ok=True)
            elif kind == "csv":
                from ffi.pipeline import export_csv

                export_csv(target, self._report.get("results", []))
            else:
                import json

                target.write_text(json.dumps(self._report, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError as exc:
            QMessageBox.critical(self, "Không xuất được", f"Kiểm tra quyền ghi hoặc đóng file đang mở.\n{type(exc).__name__}")
            return
        self.status.setText(f"Đã xuất {target.name}")
