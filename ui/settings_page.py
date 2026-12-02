"""Cấu hình: thông tin thư mục dữ liệu và xoá toàn bộ dữ liệu hồ sơ."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox, QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout, QWidget,
)

from services import data_store
from ui.tools_pages import _card, _exports_path, _page_header


class SettingsPage(QWidget):
    """Màn hình Cấu hình. Phát ``data_cleared`` sau khi xoá dữ liệu."""

    data_cleared = Signal()
    notify = Signal(str, str)

    def __init__(self, parent=None, exports_dir: Path | None = None):
        super().__init__(parent)
        self.exports_dir = Path(exports_dir) if exports_dir else _exports_path()
        #: Trả True khi đang thu thập; MainWindow gán để chặn xoá giữa chừng.
        self.is_busy = lambda: False
        #: Hỏi xác nhận; test thay bằng hàm trả True/False.
        self.confirm = self._confirm_dialog

        widget, layout = _page_header("Cấu hình", "Thư mục dữ liệu và quản lý dữ liệu đã lưu")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(widget)

        info = _card("Dữ liệu đã lưu")
        box = info.layout()
        self.path_label = QLabel()
        self.path_label.setObjectName("PageSub")
        self.path_label.setWordWrap(True)
        self.stats_label = QLabel()
        box.addWidget(self.path_label)
        box.addWidget(self.stats_label)
        row = QHBoxLayout()
        self.open_button = QPushButton("Mở thư mục dữ liệu")
        self.open_button.clicked.connect(self.open_folder)
        self.refresh_button = QPushButton("Làm mới")
        self.refresh_button.clicked.connect(self.refresh)
        row.addWidget(self.open_button)
        row.addWidget(self.refresh_button)
        row.addStretch()
        box.addLayout(row)
        layout.addWidget(info)

        danger = _card("Xoá toàn bộ dữ liệu")
        box = danger.layout()
        note = QLabel(
            "Xoá vĩnh viễn mọi báo cáo hồ sơ (JSON, CSV, Excel) trong thư mục dữ liệu và "
            "làm trống Cơ sở dữ liệu trong ứng dụng. Không thể hoàn tác.\n"
            "Phiên đăng nhập Facebook (.auth) và tệp bạn đã xuất ra nơi khác được giữ nguyên.")
        note.setWordWrap(True)
        note.setObjectName("PageSub")
        box.addWidget(note)
        self.ack = QCheckBox("Tôi hiểu dữ liệu sẽ bị xoá vĩnh viễn")
        self.ack.toggled.connect(self._sync_buttons)
        box.addWidget(self.ack)
        action = QHBoxLayout()
        self.clear_button = QPushButton("Xoá toàn bộ dữ liệu")
        self.clear_button.setObjectName("Danger")
        self.clear_button.clicked.connect(self.clear_all)
        action.addWidget(self.clear_button)
        action.addStretch()
        box.addLayout(action)
        layout.addWidget(danger)
        layout.addStretch()

        self.refresh()

    # ------------------------------------------------------------------ dữ liệu
    def refresh(self) -> dict:
        info = data_store.stats(self.exports_dir)
        self._stats = info
        self.path_label.setText(f"Thư mục: {info['path']}")
        if info["files"]:
            self.stats_label.setText(
                f"{info['reports']} báo cáo · {info['files']} tệp · "
                f"{data_store.human_size(info['bytes'])}")
        else:
            self.stats_label.setText("Chưa có dữ liệu nào được lưu.")
        self._sync_buttons()
        return info

    def load(self, _report: dict) -> None:
        """MainWindow gọi khi nạp báo cáo mới; cập nhật thống kê."""
        self.refresh()

    def _sync_buttons(self) -> None:
        self.clear_button.setEnabled(self.ack.isChecked() and bool(self._stats.get("files")))

    def open_folder(self) -> None:
        self.exports_dir.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.exports_dir)))

    def _confirm_dialog(self, info: dict) -> bool:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle("Xoá toàn bộ dữ liệu?")
        box.setText(
            f"Sẽ xoá vĩnh viễn {info['reports']} báo cáo ({info['files']} tệp, "
            f"{data_store.human_size(info['bytes'])}) trong:\n{info['path']}\n\n"
            "Thao tác này không thể hoàn tác.")
        yes = box.addButton("Xoá vĩnh viễn", QMessageBox.DestructiveRole)
        cancel = box.addButton("Huỷ", QMessageBox.RejectRole)
        box.setDefaultButton(cancel)
        box.exec()
        return box.clickedButton() is yes

    def clear_all(self) -> dict | None:
        if self.is_busy():
            QMessageBox.information(self, "Đang thu thập",
                                    "Dừng phiên thu thập trước khi xoá dữ liệu.")
            return None
        info = self.refresh()
        if not info["files"] or not self.confirm(info):
            return None
        result = data_store.clear_all(self.exports_dir)
        self.ack.setChecked(False)
        self.refresh()
        self.data_cleared.emit()
        if result["errors"]:
            QMessageBox.warning(
                self, "Chưa xoá hết",
                "Một số tệp không xoá được (có thể đang mở trong Excel):\n"
                + "\n".join(result["errors"][:10]))
            self.notify.emit(f"Đã xoá {result['removed']} mục, còn {len(result['errors'])} lỗi.",
                             "warning")
        else:
            self.notify.emit(f"Đã xoá toàn bộ dữ liệu ({result['removed']} mục).", "success")
        return result
