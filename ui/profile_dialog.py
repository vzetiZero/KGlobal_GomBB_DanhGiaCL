"""Popup chi tiết một hồ sơ (thay cho panel cố định dưới bảng Cơ sở dữ liệu)."""
from __future__ import annotations

from html import escape
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QPushButton, QTextBrowser, QVBoxLayout, QWidget,
)

from ui.theme import FAINT, LABEL_COLOR, LABEL_VI, MUTED, OBS_COLOR, TIER_COLOR


def _fmt(value) -> str:
    return "—" if value is None else f"{value:.0f}"


def _num(value) -> str:
    return "—" if value is None else f"{value:,}".replace(",", ".")


def _text(value) -> str:
    if value in (None, ""):
        return "—"
    if isinstance(value, (list, tuple)):
        value = " · ".join(str(v) for v in value if v)
    return escape(str(value)) or "—"


def _colored(text: str, color: str) -> str:
    return f"<span style='color:{color};font-weight:600'>{escape(text)}</span>"


def profile_html(row: dict) -> str:
    """HTML chi tiết hồ sơ, chia nhóm dạng bảng hai cột để dễ đọc."""
    label = LABEL_VI.get(row.get("classification"), row.get("classification") or "—")
    url = row.get("profile_url") or ""
    link = f"<a href='{escape(url)}'>{escape(url)}</a>" if url else "Chưa có liên kết"
    coverage = row.get("bf_coverage") or 0

    def section(title: str, items: list[tuple[str, str]]) -> str:
        body = "".join(
            f"<tr><td style='color:{MUTED};padding:3px 14px 3px 0;white-space:nowrap;"
            f"vertical-align:top'>{escape(k)}</td><td style='padding:3px 0'>{v}</td></tr>"
            for k, v in items)
        return (f"<h3 style='margin:14px 0 4px 0'>{escape(title)}</h3>"
                f"<table cellspacing='0' cellpadding='0'>{body}</table>")

    return "".join([
        section("Đánh giá", [
            ("Phân loại", _colored(label, LABEL_COLOR.get(row.get("classification"), MUTED))),
            ("Chất lượng dữ liệu (DQ)", _fmt(row.get("dq_score"))),
            ("Phù hợp nghiệp vụ (BF)", f"{_fmt(row.get('bf_score'))} · độ phủ {coverage:.0f}%"),
            ("Lý do", _text(row.get("reason"))),
        ]),
        section("Chỉ số", [
            ("Bạn bè", _num(row.get("friends_count"))),
            ("Người theo dõi", _num(row.get("followers_count"))),
            ("Tầm ảnh hưởng", _colored(row.get("reach_label") or "—",
                                       TIER_COLOR.get(row.get("reach_tier"), MUTED))),
            ("Bạn chung", _text(row.get("mutual_labels"))),
            ("Mức quan sát", _colored(row.get("observability_label") or "—",
                                      OBS_COLOR.get(row.get("observability"), MUTED))),
            ("Trang bị khóa", "Có" if row.get("locked") else "Không"),
        ]),
        section("Thông tin công khai", [
            ("Mô tả", _text(row.get("headline"))),
            ("Công việc", _text(row.get("work"))),
            ("Thành phố", _text(row.get("city"))),
        ]),
        section("Định danh", [
            ("ID", _text(row.get("id"))),
            ("Liên kết", link),
        ]),
        f"<p style='color:{FAINT};margin-top:14px'>Thiếu dữ liệu không phải điểm 0. "
        "Trang bị khóa là hạn chế quan sát, không phải bằng chứng tài khoản giả.</p>",
    ])


class ProfileDialog(QDialog):
    """Popup không chặn: xem chi tiết, chuyển hồ sơ trước/sau, mở Facebook."""

    def __init__(self, parent: QWidget | None = None,
                 on_step: Callable[[int], dict | None] | None = None,
                 on_open: Callable[[str], None] | None = None):
        super().__init__(parent)
        self.setWindowTitle("Chi tiết hồ sơ")
        self.setModal(False)
        self.resize(680, 620)
        self.on_step = on_step
        self.on_open = on_open
        self.row: dict | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 14)
        layout.setSpacing(10)
        self.title = QLabel()
        self.title.setObjectName("PageTitle")
        self.title.setWordWrap(True)
        self.title.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.title)
        self.body = QTextBrowser()
        self.body.setOpenExternalLinks(False)
        self.body.anchorClicked.connect(lambda url: self._open(url.toString()))
        layout.addWidget(self.body, 1)

        buttons = QHBoxLayout()
        self.prev_button = QPushButton("‹ Hồ sơ trước")
        self.prev_button.clicked.connect(lambda: self._step(-1))
        self.next_button = QPushButton("Hồ sơ sau ›")
        self.next_button.clicked.connect(lambda: self._step(1))
        self.open_button = QPushButton("Mở trên Facebook ↗")
        self.open_button.setObjectName("Primary")
        self.open_button.clicked.connect(lambda: self._open((self.row or {}).get("profile_url", "")))
        close = QPushButton("Đóng")
        close.clicked.connect(self.close)
        buttons.addWidget(self.prev_button)
        buttons.addWidget(self.next_button)
        buttons.addStretch()
        buttons.addWidget(self.open_button)
        buttons.addWidget(close)
        layout.addLayout(buttons)

    def show_row(self, row: dict) -> None:
        self.row = row
        self.title.setText(f"#{row.get('_stt', '—')} · {row.get('name') or 'Hồ sơ'}")
        self.body.setHtml(profile_html(row))
        self.open_button.setEnabled(bool(row.get("profile_url")))
        self.prev_button.setEnabled(self.on_step is not None)
        self.next_button.setEnabled(self.on_step is not None)

    def text(self) -> str:
        return self.body.toPlainText()

    def _step(self, delta: int) -> None:
        if self.on_step:
            row = self.on_step(delta)
            if row:
                self.show_row(row)

    def _open(self, url: str) -> None:
        if url and self.on_open:
            self.on_open(url)

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key_Left, Qt.Key_Up):
            self._step(-1)
        elif event.key() in (Qt.Key_Right, Qt.Key_Down):
            self._step(1)
        else:
            super().keyPressEvent(event)
