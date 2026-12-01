"""Tiện ích giao diện co giãn: cuộn trang khi cửa sổ thấp, xếp nút xuống dòng.

- ``scrollable(page)``: bọc một màn hình trong QScrollArea. Khi cửa sổ thấp hơn
  chiều cao tối thiểu của màn hình, xuất hiện thanh cuộn dọc thay vì bóp nát
  hoặc cắt mất các tham số ở dưới.
- ``FlowLayout``: xếp widget theo hàng, tự xuống dòng khi hết chiều ngang
  (dùng cho hàng nút hành động).
"""
from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtWidgets import QFrame, QLayout, QScrollArea, QSizePolicy, QWidget

#: Ngưỡng chiều rộng cửa sổ (px) để tự thu gọn / mở lại thanh bên.
COLLAPSE_BELOW = 1180
EXPAND_ABOVE = 1280


def scrollable(page: QWidget) -> QScrollArea:
    """Bọc ``page`` trong vùng cuộn không viền; trang vẫn giãn đầy khi đủ chỗ."""
    area = QScrollArea()
    area.setObjectName("PageScroll")
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
    area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
    area.setStyleSheet("QScrollArea#PageScroll { background: transparent; }")
    area.setWidget(page)
    area.page = page  # tham chiếu ngược để tìm lại màn hình gốc
    return area


class FlowLayout(QLayout):
    """Layout xếp hàng tự xuống dòng (theo ví dụ FlowLayout chính thức của Qt)."""

    def __init__(self, parent: QWidget | None = None, spacing: int = 8):
        super().__init__(parent)
        self._items = []
        self.setContentsMargins(0, 0, 0, 0)
        self.setSpacing(spacing)

    def addItem(self, item) -> None:  # noqa: N802 - API Qt
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int):  # noqa: N802
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int):  # noqa: N802
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self):  # noqa: N802
        return Qt.Orientations(0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self._do_layout(QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect: QRect) -> None:  # noqa: N802
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.minimumSize()

    def minimumSize(self) -> QSize:  # noqa: N802
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        return size + QSize(margins.left() + margins.right(), margins.top() + margins.bottom())

    def _do_layout(self, rect: QRect, test_only: bool) -> int:
        margins = self.contentsMargins()
        area = rect.adjusted(margins.left(), margins.top(), -margins.right(), -margins.bottom())
        x, y, line_height = area.x(), area.y(), 0
        spacing = self.spacing()
        for item in self._items:
            hint = item.sizeHint()
            next_x = x + hint.width() + spacing
            if next_x - spacing > area.right() + 1 and line_height > 0:
                x = area.x()
                y += line_height + spacing
                next_x = x + hint.width() + spacing
                line_height = 0
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x = next_x
            line_height = max(line_height, hint.height())
        return y + line_height - rect.y() + margins.bottom()


def flow_container(widgets, spacing: int = 8) -> QWidget:
    """Tạo widget chứa ``widgets`` xếp theo FlowLayout."""
    holder = QWidget()
    flow = FlowLayout(holder, spacing=spacing)
    for widget in widgets:
        flow.addWidget(widget)
    policy = holder.sizePolicy()
    policy.setHeightForWidth(True)
    policy.setHorizontalPolicy(QSizePolicy.Preferred)
    holder.setSizePolicy(policy)
    return holder
