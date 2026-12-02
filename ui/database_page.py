"""Cơ sở dữ liệu hồ sơ: bảng toàn khung, phân trang, chi tiết mở dạng popup."""
from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ui.profile_dialog import ProfileDialog
from ui.widgets import COLUMNS, FilterBar, PagedTable  # noqa: F401 - COLUMNS dùng ở test


class DatabasePage(QWidget):
    """Bảng hồ sơ chiếm toàn bộ khung; bấm tên (hoặc nháy đúp/Enter) để xem chi tiết."""

    open_profile = None

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Page")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 12, 12)
        layout.setSpacing(12)

        header = QHBoxLayout()
        title = QLabel("Cơ sở dữ liệu hồ sơ")
        title.setObjectName("PageTitle")
        self.count_label = QLabel("Chưa có dữ liệu")
        self.count_label.setObjectName("PageSub")
        self.detail_button = QPushButton("Xem chi tiết")
        self.detail_button.clicked.connect(self.show_detail)
        self.detail_button.setEnabled(False)
        self.open_button = QPushButton("Mở hồ sơ")
        self.open_button.clicked.connect(self.open_selected)
        self.open_button.setEnabled(False)
        header.addWidget(title)
        header.addStretch()
        header.addWidget(self.count_label)
        header.addWidget(self.detail_button)
        header.addWidget(self.open_button)
        layout.addLayout(header)

        self.filters = FilterBar(self.apply_filters)
        layout.addWidget(self.filters)

        hint = QLabel("Bấm vào tên hồ sơ (hoặc nháy đúp, Enter) để xem chi tiết. "
                      "Rê chuột lên ô để đọc đầy đủ nội dung.")
        hint.setObjectName("PageSub")
        layout.addWidget(hint)

        self.paged = PagedTable()
        self.paged.url_clicked.connect(self._open_url)
        self.paged.selection_changed.connect(self._sync_buttons)
        self.paged.detail_requested.connect(self.show_detail)
        layout.addWidget(self.paged, 1)

        self.dialog = ProfileDialog(self, on_step=self.paged.step, on_open=self._open_url)
        self.rows: list[dict] = []

    @property
    def table(self):
        """Giữ API cũ cho smoke test."""
        return self.paged.table

    def load(self, report: dict | None) -> None:
        self.rows = (report or {}).get("results", [])
        self.paged.set_rows(self.rows)
        self.filters.fill(self.rows)
        self.apply_filters()
        self.dialog.hide()
        if self.rows:
            self.paged.table.selectRow(0)
        self._sync_buttons()

    def apply_filters(self) -> None:
        self.paged.apply_filter(self.filters.search.text().strip(),
                                self.filters.values(), self.filters.url_filter())
        total = len(self.rows)
        shown = self.paged.pager.total
        self.count_label.setText(f"{shown}/{total} hồ sơ")
        self._sync_buttons()

    def selected(self) -> dict | None:
        return self.paged.selected_record()

    def _sync_buttons(self) -> None:
        row = self.selected()
        self.detail_button.setEnabled(row is not None)
        self.open_button.setEnabled(bool(row and row.get("profile_url")))

    def show_detail(self) -> ProfileDialog | None:
        """Mở popup chi tiết của hồ sơ đang chọn (dùng lại một cửa sổ)."""
        row = self.selected()
        if not row:
            return None
        self.dialog.show_row(row)
        self.dialog.show()
        self.dialog.raise_()
        self.dialog.activateWindow()
        return self.dialog

    def _open_url(self, url: str) -> None:
        if url and self.open_profile:
            self.open_profile(url)

    def open_selected(self) -> None:
        row = self.selected()
        if row and row.get("profile_url"):
            self._open_url(row["profile_url"])
