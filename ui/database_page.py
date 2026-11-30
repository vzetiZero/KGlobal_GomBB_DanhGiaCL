"""Cơ sở dữ liệu hồ sơ: STT, phân trang, liên kết bấm được, chi tiết."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QSplitter, QTextBrowser, QVBoxLayout, QWidget,
)

from ui.theme import LABEL_COLOR, LABEL_VI, MUTED, OBS_COLOR
from ui.widgets import COLUMNS, FilterBar, PagedTable


class DatabasePage(QWidget):
    """Bảng hồ sơ có phân trang và liên kết mở hồ sơ."""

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
        self.open_button = QPushButton("Mở hồ sơ")
        self.open_button.clicked.connect(self.open_selected)
        self.open_button.setEnabled(False)
        header.addWidget(title)
        header.addStretch()
        header.addWidget(self.count_label)
        header.addWidget(self.open_button)
        layout.addLayout(header)

        self.filters = FilterBar(self.apply_filters)
        layout.addWidget(self.filters)

        splitter = QSplitter(Qt.Vertical)
        self.paged = PagedTable()
        self.paged.url_clicked.connect(self._open_url)
        self.paged.selection_changed.connect(self.show_detail)
        splitter.addWidget(self.paged)
        detail_card = QFrame()
        detail_card.setObjectName("Card")
        detail_layout = QVBoxLayout(detail_card)
        detail_layout.setContentsMargins(16, 12, 16, 12)
        self.detail_title = QLabel("Chọn một hồ sơ để xem chi tiết")
        self.detail_title.setObjectName("CardTitle")
        detail_layout.addWidget(self.detail_title)
        self.detail = QTextBrowser()
        self.detail.setMinimumHeight(180)
        self.detail.setOpenExternalLinks(False)
        self.detail.anchorClicked.connect(lambda url: self._open_url(url.toString()))
        detail_layout.addWidget(self.detail, 1)
        splitter.addWidget(detail_card)
        splitter.setSizes([520, 260])
        layout.addWidget(splitter, 1)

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
        self.detail.clear()
        self.detail_title.setText("Chọn một hồ sơ để xem chi tiết")
        self.open_button.setEnabled(bool(self.rows))
        if self.rows:
            self.paged.table.selectRow(0)
            self.show_detail()

    def apply_filters(self) -> None:
        self.paged.apply_filter(self.filters.search.text().strip(),
                                self.filters.values(), self.filters.url_filter())
        total = len(self.rows)
        shown = self.paged.pager.total
        self.count_label.setText(f"{shown}/{total} hồ sơ")

    def selected(self) -> dict | None:
        return self.paged.selected_record()

    def show_detail(self) -> None:
        row = self.selected()
        if not row:
            self.detail.clear()
            self.detail_title.setText("Chọn một hồ sơ để xem chi tiết")
            return
        stt = row.get("_stt", "—")
        self.detail_title.setText(f"#{stt} · {row.get('name') or 'Hồ sơ'}")
        label = LABEL_VI.get(row.get("classification"), row.get("classification") or "—")
        color = LABEL_COLOR.get(row.get("classification"), MUTED)
        url = row.get("profile_url") or ""
        link_html = (f"<a href='{url}'>{url}</a>" if url else "Chưa có liên kết")
        parts = [
            f"<p><b>URL:</b> {link_html}</p>",
            f"<p><b>Phân loại:</b> <span style='color:{color};font-weight:600'>{label}</span> "
            f"&nbsp;·&nbsp; <b>DQ</b> {self._fmt(row.get('dq_score'))} "
            f"&nbsp;·&nbsp; <b>BF</b> {self._fmt(row.get('bf_score'))}</p>",
            f"<p><b>Bạn bè:</b> {self._num(row.get('friends_count'))} &nbsp;·&nbsp; "
            f"<b>Người theo dõi:</b> {self._num(row.get('followers_count'))} &nbsp;·&nbsp; "
            f"<b>Tầm ảnh hưởng:</b> {row.get('reach_label') or '—'}</p>",
            f"<p><b>Mô tả công khai:</b> {row.get('headline') or '—'}<br>"
            f"<b>Công việc:</b> {row.get('work') or '—'}<br>"
            f"<b>Thành phố:</b> {row.get('city') or '—'}</p>",
            f"<p><b>Mức quan sát:</b> <span style='color:{OBS_COLOR.get(row.get('observability'), MUTED)};"
            f"font-weight:600'>{row.get('observability_label') or '—'}</span> "
            f"&nbsp;·&nbsp; <b>Độ phủ BF:</b> {row.get('bf_coverage') or 0:.0f}%</p>",
            f"<p><b>Lý do:</b> {row.get('reason') or '—'}</p>",
            "<p style='color:#8c959f'>Thiếu dữ liệu không phải điểm 0. Trang bị khóa là hạn chế quan sát, "
            "không phải bằng chứng tài khoản giả.</p>",
        ]
        self.detail.setHtml("".join(parts))

    @staticmethod
    def _fmt(value) -> str:
        return "—" if value is None else f"{value:.0f}"

    @staticmethod
    def _num(value) -> str:
        return "—" if value is None else f"{value:,}".replace(",", ".")

    def _open_url(self, url: str) -> None:
        if url and self.open_profile:
            self.open_profile(url)

    def open_selected(self) -> None:
        row = self.selected()
        if row and row.get("profile_url"):
            self._open_url(row["profile_url"])
