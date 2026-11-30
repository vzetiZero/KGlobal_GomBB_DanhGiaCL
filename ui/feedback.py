"""Thông báo toast nổi, thanh tiến trình có nhãn và khung log trực tiếp."""
from __future__ import annotations

import time

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QResizeEvent
from PySide6.QtWidgets import (
    QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QProgressBar, QPushButton,
    QTextEdit, QVBoxLayout, QWidget,
)

from ui.theme import ACCENT, BORDER, CARD, DANGER, MUTED, SUCCESS, WARNING

TOAST_COLORS = {
    "info": (ACCENT, "#e8f1fd"),
    "success": (SUCCESS, "#e6f4ea"),
    "warning": (WARNING, "#fdf3e2"),
    "error": (DANGER, "#fdecee"),
}


class Toast(QFrame):
    """Panel nổi bên trong cửa sổ chính, tự ẩn sau thời gian."""

    closed = Signal(object)
    CARD_WIDTH = 380
    TOP_PAD = 12

    def __init__(self, message: str, kind: str = "info", timeout: int = 4500, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        color, background = TOAST_COLORS.get(kind, TOAST_COLORS["info"])
        self.setStyleSheet(
            f"QFrame {{ background:{background}; border:1px solid {color}55;"
            f"border-left:4px solid {color}; border-radius:8px; }}"
            f"QLabel {{ color:#1f2328; background:transparent; border:none; }}"
            f"QPushButton {{ background:transparent; border:none; color:{MUTED}; font-weight:700; }}"
            f"QPushButton:hover {{ color:{color}; }}"
        )
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 10, 8, 10)
        layout.setSpacing(8)
        self.label = QLabel(message)
        self.label.setWordWrap(True)
        self.label.setFixedWidth(self.CARD_WIDTH - 58)
        close = QPushButton("✕")
        close.setFixedSize(20, 20)
        close.setCursor(Qt.PointingHandCursor)
        close.clicked.connect(self.dismiss)
        layout.addWidget(self.label, 1)
        layout.addWidget(close, 0, Qt.AlignTop)

        self._effect = QGraphicsOpacityEffect(self)
        self._effect.setOpacity(1.0)
        self.setGraphicsEffect(self._effect)
        self._fade = QPropertyAnimation(self._effect, b"opacity", self)
        self._fade.setDuration(170)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.dismiss)
        if timeout:
            self._timer.start(timeout)
        self.height_needed = self._measure(message)

    def _measure(self, message: str) -> int:
        """Tính chiều cao thực của nội dung để xếp chồng chính xác."""
        metrics = self.label.fontMetrics()
        available = self.CARD_WIDTH - 58
        total_lines = 0
        for paragraph in str(message).split("\n"):
            width = metrics.horizontalAdvance(paragraph) or 1
            total_lines += max(1, -(-width // max(available, 1)))
        return max(52, total_lines * metrics.lineSpacing() + 24)

    def dismiss(self) -> None:
        if not self.isVisible():
            return
        self._timer.stop()
        self._fade.stop()
        self._fade.setStartValue(self._effect.opacity())
        self._fade.setEndValue(0.0)
        if not getattr(self, "_fade_connected", False):
            self._fade.finished.connect(self._finish)
            self._fade_connected = True
        self._fade.start()

    def _finish(self) -> None:
        self.closed.emit(self)
        self.hide()
        self.deleteLater()


class ToastManager:
    """Xếp toast thành cột ở góc phải trên, bên trong cửa sổ chính."""

    def __init__(self, host: QWidget):
        self.host = host
        self.active: list[Toast] = []
        self.max_visible = 4
        self.margin = 22
        self.gap = 10

    def show(self, message: str, kind: str = "info", timeout: int = 4500) -> Toast:
        if len(self.active) >= self.max_visible:
            oldest = self.active[0]
            self.active.remove(oldest)
            oldest.hide()
            oldest.deleteLater()
        toast = Toast(message, kind, timeout, self.host)
        toast.closed.connect(self._remove)
        self.active.append(toast)
        toast.show()
        toast.raise_()
        self._layout()
        return toast

    def _remove(self, toast) -> None:
        if toast in self.active:
            self.active.remove(toast)
        self._layout()

    def _layout(self) -> None:
        if not self.host:
            return
        width = Toast.CARD_WIDTH
        x = max(0, self.host.width() - width - self.margin)
        # Neo góc phải dưới để không che KPI phía trên.
        total = sum(t.height_needed for t in self.active) + self.gap * max(0, len(self.active) - 1)
        y = max(74, self.host.height() - total - self.margin)
        for toast in self.active:
            height = toast.height_needed
            toast.setGeometry(x, y, width, height)
            toast.raise_()
            y += height + self.gap


class ProgressPanel(QFrame):
    """Thanh tiến trình kèm nhãn phần trăm và trạng thái hiện tại."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(6)
        header = QHBoxLayout()
        self.title = QLabel("Sẵn sàng")
        self.title.setObjectName("RowValue")
        self.percent = QLabel("0%")
        self.percent.setObjectName("RowLabel")
        header.addWidget(self.title, 1)
        header.addWidget(self.percent)
        layout.addLayout(header)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(10)
        layout.addWidget(self.bar)
        self.detail = QLabel("")
        self.detail.setObjectName("PageSub")
        layout.addWidget(self.detail)

    def set_state(self, title: str, percent: int | None = None, detail: str = "") -> None:
        self.title.setText(title)
        if percent is not None:
            self.bar.setRange(0, 100)
            self.bar.setValue(max(0, min(100, percent)))
            self.percent.setText(f"{percent}%")
        if detail:
            self.detail.setText(detail)

    def busy(self, title: str) -> None:
        self.title.setText(title)
        self.percent.setText("…")
        self.bar.setRange(0, 0)

    def reset(self) -> None:
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.percent.setText("0%")
        self.title.setText("Sẵn sàng")
        self.detail.setText("")


class LogView(QTextEdit):
    """Log trực tiếp có mức độ, tự cuộn, giới hạn số dòng."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setReadOnly(True)
        self.document().setMaximumBlockCount(1200)
        self.setStyleSheet(
            f"QTextEdit {{ background:{CARD}; border:1px solid {BORDER}; border-radius:8px;"
            "font-family:Consolas, 'Cascadia Mono', monospace; font-size:12px; padding:8px; }"
        )
        self.count = 0

    def append_line(self, message: str, level: str = "info") -> None:
        color = {"info": MUTED, "success": SUCCESS, "warning": WARNING, "error": DANGER}.get(level, MUTED)
        stamp = time.strftime("%H:%M:%S")
        icon = {"info": "·", "success": "✓", "warning": "!", "error": "✕"}.get(level, "·")
        self.append(
            f"<span style='color:#8c959f'>{stamp}</span> "
            f"<span style='color:{color};font-weight:600'>{icon}</span> "
            f"<span style='color:#1f2328'>{escape(message)}</span>"
        )
        self.count += 1
        self.verticalScrollBar().setValue(self.verticalScrollBar().maximum())

    def clear_log(self) -> None:
        self.clear()
        self.count = 0


def escape(text: str) -> str:
    """Escape tối thiểu để tên hồ sơ chứa ký tự HTML không phá log."""
    return (str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
