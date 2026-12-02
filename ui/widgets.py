"""Các widget dùng lại: thẻ KPI, thanh điểm, bảng hồ sơ, bộ lọc."""
from __future__ import annotations

from PySide6.QtCore import (QAbstractTableModel, QModelIndex, QSortFilterProxyModel,
                            Qt, Signal)
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QFrame, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QPushButton, QStyle, QStyledItemDelegate, QStyleOptionViewItem,
    QTableView, QVBoxLayout, QWidget,
)

from ui.theme import (ACCENT, BORDER, DANGER, LABEL_COLOR, LABEL_VI, MUTED, OBS_COLOR,
                      SUCCESS, TIER_COLOR, WARNING)

init_style_option = QStyleOptionViewItem  # alias cho dễ đọc

COLUMNS = [
    ("stt", "STT", 50),
    ("name", "Tên hồ sơ", 190),
    ("classification_vi", "Phân loại", 125),
    ("dq_score", "DQ", 48),
    ("bf_score", "BF", 48),
    ("friends_count", "Bạn bè", 72),
    ("followers_count", "Theo dõi", 76),
    ("reach_label", "Tầm ảnh hưởng", 130),
    ("observability_label", "Mức quan sát", 120),
    ("work", "Công việc", 200),
    ("headline", "Mô tả công khai", 220),
    ("city", "Thành phố", 130),
    ("profile_url", "Liên kết", 100),
]

PAGE_SIZES = (50, 100, 200, 500)
COL_STT = 0
COL_NAME = next(i for i, (key, _, _) in enumerate(COLUMNS) if key == "name")
COL_URL = next(i for i, (key, _, _) in enumerate(COLUMNS) if key == "profile_url")
#: Giá trị gốc để sắp xếp số đúng (tránh "100" < "20" khi so chuỗi).
SORT_ROLE = Qt.UserRole + 1
#: Cột chứa văn bản dài: tooltip hiện đầy đủ nội dung thay vì lý do.
LONG_TEXT = {"name", "work", "headline", "city"}


class KpiCard(QFrame):
    def __init__(self, caption: str, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 14)
        self.value = QLabel("—")
        self.value.setObjectName("KpiValue")
        label = QLabel(caption)
        label.setObjectName("KpiLabel")
        layout.addWidget(self.value)
        layout.addWidget(label)

    def set(self, value) -> None:
        self.value.setText(str(value))


class ScoreBar(QWidget):
    """Thanh điểm có nhãn và giá trị bên phải, giống mockup Profile Analysis."""

    def __init__(self, label: str, color: str = ACCENT, parent=None):
        super().__init__(parent)
        self._value: float | None = None
        self.color = color
        self.label = label
        self.setMinimumHeight(46)

    def set_value(self, value: float | None) -> None:
        self._value = value
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        width = self.width()
        painter.setPen(QColor("#1f2328"))
        font = painter.font()
        font.setPointSize(9)
        painter.setFont(font)
        painter.drawText(0, 14, self.label)
        text = "—" if self._value is None else f"{self._value:.0f}/100"
        painter.drawText(width - painter.fontMetrics().horizontalAdvance(text), 14, text)

        top, height = 24, 8
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#eaeef2"))
        painter.drawRoundedRect(0, top, width, height, 4, 4)
        if self._value is not None:
            filled = int(width * max(0.0, min(100.0, self._value)) / 100)
            painter.setBrush(QColor(self.color))
            painter.drawRoundedRect(0, top, max(filled, 4), height, 4, 4)


class StatusChip(QLabel):
    def __init__(self, text: str = "", color: str = MUTED, parent=None):
        super().__init__(text, parent)
        self.set_color(color)

    def set_color(self, color: str) -> None:
        self.setStyleSheet(
            f"background:{color}1a; color:{color}; border:1px solid {color}55;"
            "border-radius:10px; padding:2px 10px; font-weight:600; font-size:12px;"
        )


class ReportModel(QAbstractTableModel):
    def __init__(self, rows: list[dict]):
        super().__init__()
        self.rows = rows

    def rowCount(self, parent=QModelIndex()) -> int:
        return len(self.rows)

    def columnCount(self, parent=QModelIndex()) -> int:
        return len(COLUMNS)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return COLUMNS[section][1]
        return None

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        row = self.rows[index.row()]
        key = COLUMNS[index.column()][0]
        if key == "stt":
            if role == SORT_ROLE:
                return row.get("_stt") or (index.row() + 1)
            if role == Qt.DisplayRole:
                return row.get("_stt") or (index.row() + 1)
            if role == Qt.TextAlignmentRole:
                return int(Qt.AlignCenter)
            if role == Qt.ForegroundRole:
                return QColor(MUTED)
            return None
        if key == "profile_url":
            url = row.get("profile_url") or ""
            if role == Qt.DisplayRole:
                return "Mở hồ sơ ↗" if url else "—"
            if role == Qt.ForegroundRole:
                return QColor(ACCENT) if url else QColor(MUTED)
            if role == Qt.UserRole:
                return url
            if role == Qt.ToolTipRole:
                return url or ""
            return None
        value = row.get("classification") if key == "classification_vi" else row.get(key)
        if key == "classification_vi":
            value = LABEL_VI.get(row.get("classification"), row.get("classification"))
        if role == SORT_ROLE:
            if key in ("dq_score", "bf_score", "friends_count", "followers_count"):
                return -1 if value is None else float(value)
            return "" if value is None else str(value).lower()
        if role == Qt.DisplayRole:
            if key in ("dq_score", "bf_score") and value is not None:
                return f"{value:.0f}"
            return "—" if value in (None, "") else str(value)
        if role == Qt.TextAlignmentRole and key in ("dq_score", "bf_score", "friends_count",
                                                    "followers_count"):
            return int(Qt.AlignCenter)
        if role == Qt.ForegroundRole:
            if key == "reach_label":
                return QColor(TIER_COLOR.get(row.get("reach_tier"), MUTED))
            if key == "classification_vi":
                return QColor(LABEL_COLOR.get(row.get("classification"), MUTED))
            if key == "observability_label":
                return QColor(OBS_COLOR.get(row.get("observability"), MUTED))
        if role == Qt.ToolTipRole:
            if key == "name":
                return f"{value or ''}\nBấm để xem chi tiết hồ sơ"
            if key in LONG_TEXT and value:
                return str(value)
            return row.get("reason") or ""
        if role == Qt.FontRole and key == "name":
            from PySide6.QtGui import QFont

            font = QFont()
            font.setWeight(QFont.Medium)
            return font
        if role == Qt.UserRole:
            return row
        return None


def row_matches(row: dict, search: str, label: str, observability: str,
                reach: str, url_mode: str = "") -> bool:
    """Điều kiện lọc dùng chung cho proxy và phép đếm phân trang."""
    if search:
        haystack = " ".join(str(row.get(k) or "") for k in
                            ("name", "headline", "work", "city", "profile_url", "id")).lower()
        if search.lower() not in haystack:
            return False
    if label and row.get("classification") != label:
        return False
    if observability and row.get("observability") != observability:
        return False
    if reach and row.get("reach_tier") != reach:
        return False
    if url_mode == "has" and not row.get("profile_url"):
        return False
    if url_mode == "none" and row.get("profile_url"):
        return False
    return True


class ReportFilter(QSortFilterProxyModel):
    """Lọc theo tiêu chí và giới hạn cửa sổ trang hiện tại."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFilterCaseSensitivity(Qt.CaseInsensitive)
        self.setSortRole(SORT_ROLE)
        self.label = ""
        self.observability = ""
        self.reach = ""
        self.url_only = ""
        self.search = ""
        self.window_start = 0
        self.window_size = 10 ** 9

    def set_criteria(self, search: str, label: str, observability: str, reach: str,
                     url_mode: str = "") -> None:
        self.search, self.label = search, label
        self.observability, self.reach = observability, reach
        self.url_only = url_mode
        self.invalidateFilter()

    def set_window(self, start: int, size: int) -> None:
        self.window_start = max(0, start)
        self.window_size = max(0, size)
        self.invalidateFilter()

    def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex) -> bool:
        model = self.sourceModel()
        if model is None or source_row >= len(model.rows):
            return False
        # Cửa sổ trang áp trên tập đã lọc — cần đếm số dòng khớp trước đó.
        matched_before = 0
        for index in range(source_row):
            if row_matches(model.rows[index], self.search, self.label,
                           self.observability, self.reach, self.url_only):
                matched_before += 1
                if matched_before >= self.window_start + self.window_size:
                    return False
        if matched_before < self.window_start:
            return False
        return row_matches(model.rows[source_row], self.search, self.label,
                           self.observability, self.reach, self.url_only)


class LinkDelegate(QStyledItemDelegate):
    """Hiển thị cột Liên kết như hyperlink, có con trỏ bàn tay."""

    def paint(self, painter, option, index) -> None:
        text = index.data(Qt.DisplayRole)
        url = index.data(Qt.UserRole)
        if not url or text in (None, "", "—"):
            super().paint(painter, option, index)
            return
        opt = QStyleOptionViewItem(option)
        init_style_option(opt)
        painter.save()
        font = opt.font
        font.setUnderline(True)
        painter.setFont(font)
        painter.setPen(QColor(ACCENT))
        painter.drawText(opt.rect, Qt.AlignLeft | Qt.AlignVCenter, "  " + str(text))
        painter.restore()

    def sizeHint(self, option, index):
        size = super().sizeHint(option, index)
        size.setHeight(max(size.height(), 26))
        return size


class ReportTable(QTableView):
    #: Phát khi người dùng bấm vào liên kết hồ sơ.
    url_clicked = Signal(str)
    #: Phát khi bấm vào tên hồ sơ hoặc nháy đúp/Enter trên một dòng.
    detail_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSortingEnabled(True)
        self.setAlternatingRowColors(False)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.verticalHeader().setVisible(False)
        self.horizontalHeader().setStretchLastSection(True)
        self.horizontalHeader().setHighlightSections(False)
        self.setShowGrid(False)
        self.setMouseTracking(True)
        self.setWordWrap(False)
        self.setTextElideMode(Qt.ElideRight)
        self.horizontalHeader().setStretchLastSection(False)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setItemDelegateForColumn(COL_URL, LinkDelegate(self))
        self.clicked.connect(self._on_click)
        self.doubleClicked.connect(lambda index: self._request_detail(index))
        self.verticalHeader().setDefaultSectionSize(34)
        self._hover_row = -1

    def set_rows(self, rows: list[dict]) -> ReportFilter:
        model = ReportModel(rows)
        proxy = ReportFilter(self)
        proxy.setSourceModel(model)
        self.setModel(proxy)
        header = self.horizontalHeader()
        for index, (key, _, width) in enumerate(COLUMNS):
            self.setColumnWidth(index, width)
            if key == "stt":
                header.setSectionResizeMode(index, QHeaderView.Fixed)
        return proxy

    def _on_click(self, index) -> None:
        if index.column() == COL_NAME:
            self._request_detail(index)
            return
        if index.column() != COL_URL:
            return
        url = index.data(Qt.UserRole)
        if url:
            self.url_clicked.emit(url)

    def _request_detail(self, index) -> None:
        if index.isValid() and index.column() != COL_URL:
            self.setCurrentIndex(index)
            self.detail_requested.emit()

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and self.currentIndex().isValid():
            self.detail_requested.emit()
            return
        super().keyPressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        index = self.indexAt(event.pos())
        if index.isValid() and index.column() == COL_NAME:
            self.viewport().setCursor(Qt.PointingHandCursor)
        elif index.isValid() and index.column() == COL_URL and index.data(Qt.UserRole):
            self.viewport().setCursor(Qt.PointingHandCursor)
        else:
            self.viewport().setCursor(Qt.ArrowCursor)
        super().mouseMoveEvent(event)

    def selected_record(self) -> dict | None:
        index = self.currentIndex()
        model = self.model()
        if not index.isValid() or model is None:
            return None
        source = model.mapToSource(index)
        return model.sourceModel().rows[source.row()]


class FilterBar(QWidget):
    def __init__(self, on_change, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Tìm theo tên, ID, mô tả, công việc…")
        self.label = QComboBox()
        self.observability = QComboBox()
        self.reach = QComboBox()
        self.link = QComboBox()
        self.link.addItem("Tất cả liên kết", "")
        self.link.addItem("Có liên kết", "has")
        self.link.addItem("Chưa có liên kết", "none")
        for combo in (self.label, self.observability, self.reach, self.link):
            combo.setMinimumWidth(140)
        layout.addWidget(self.search, 2)
        items = [("Phân loại", self.label), ("Mức quan sát", self.observability),
                 ("Tầm ảnh hưởng", self.reach), ("Liên kết", self.link)]
        for caption, combo in items:
            widget = QWidget()
            box = QVBoxLayout(widget)
            box.setContentsMargins(0, 0, 0, 0)
            box.setSpacing(2)
            title = QLabel(caption)
            title.setObjectName("RowLabel")
            box.addWidget(title)
            box.addWidget(combo)
            layout.addWidget(widget)
        self.search.textChanged.connect(lambda _: on_change())
        for combo in (self.label, self.observability, self.reach, self.link):
            combo.currentIndexChanged.connect(lambda _: on_change())

    def fill(self, rows: list[dict]) -> None:
        self._fill(self.label, "Tất cả phân loại",
                   [(LABEL_VI.get(k, k), k) for k in sorted({r["classification"] for r in rows})])
        self._fill(self.observability, "Tất cả mức quan sát",
                   sorted({(r["observability_label"], r["observability"]) for r in rows}))
        labels = {"HIGH": "Tầm ảnh hưởng cao", "MEDIUM": "Trung bình", "LOW": "Thấp", "UNKNOWN": "Chưa rõ"}
        self._fill(self.reach, "Tất cả tầm ảnh hưởng", [(labels[k], k) for k in labels])

    @staticmethod
    def _fill(combo: QComboBox, first: str, values) -> None:
        combo.blockSignals(True)
        combo.clear()
        combo.addItem(first, "")
        for text, data in values:
            combo.addItem(str(text), data)
        combo.blockSignals(False)

    def values(self) -> tuple[str, str, str]:
        return (self.label.currentData() or "", self.observability.currentData() or "",
                self.reach.currentData() or "")

    def url_filter(self) -> str:
        return self.link.currentData() or ""


class Pagination(QWidget):
    """Điều khiển phân trang: trang trước/sau, số trang, chọn kích thước trang."""

    changed = Signal(int, int)  # (page_index, page_size)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.page = 0
        self.page_size = PAGE_SIZES[0]
        self.total = 0
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.info = QLabel("0–0 / 0")
        self.info.setObjectName("PageSub")
        self.first = QPushButton("«")
        self.prev = QPushButton("‹ Trước")
        self.next = QPushButton("Sau ›")
        self.last = QPushButton("»")
        for button in (self.first, self.prev, self.next, self.last):
            button.setFixedWidth(70 if button in (self.prev, self.next) else 34)
            button.setMinimumHeight(28)
        self.size = QComboBox()
        for size in PAGE_SIZES:
            self.size.addItem(f"{size}/trang", size)
        self.size.setMinimumWidth(110)
        layout.addWidget(self.info, 1)
        layout.addWidget(self.first)
        layout.addWidget(self.prev)
        layout.addWidget(self.next)
        layout.addWidget(self.last)
        layout.addWidget(QLabel("Kích thước"))
        layout.addWidget(self.size)

        self.first.clicked.connect(lambda: self.go(0))
        self.prev.clicked.connect(lambda: self.go(self.page - 1))
        self.next.clicked.connect(lambda: self.go(self.page + 1))
        self.last.clicked.connect(lambda: self.go(self.pages() - 1))
        self.size.currentIndexChanged.connect(self._size_changed)
        self._refresh()

    def pages(self) -> int:
        if self.page_size <= 0:
            return 1
        return max(1, (self.total + self.page_size - 1) // self.page_size)

    def _size_changed(self) -> None:
        self.page_size = int(self.size.currentData() or PAGE_SIZES[0])
        self.page = 0
        self._refresh()
        self.changed.emit(self.page, self.page_size)

    def go(self, page: int) -> None:
        self.page = max(0, min(page, self.pages() - 1))
        self._refresh()
        self.changed.emit(self.page, self.page_size)

    def set_total(self, total: int) -> None:
        self.total = total
        if self.page >= self.pages():
            self.page = self.pages() - 1
        self._refresh()

    def offset(self) -> int:
        return self.page * self.page_size

    def _refresh(self) -> None:
        start = self.offset()
        end = min(start + self.page_size, self.total)
        shown_start = start + 1 if self.total else 0
        self.info.setText(f"{shown_start}–{end} / {self.total} · trang {self.page + 1}/{self.pages()}")
        self.first.setEnabled(self.page > 0)
        self.prev.setEnabled(self.page > 0)
        self.next.setEnabled(self.page < self.pages() - 1)
        self.last.setEnabled(self.page < self.pages() - 1)


class PagedTable(QWidget):
    """Bảng hồ sơ: STT liên tục, lọc, phân trang, liên kết bấm được.

    Một proxy duy nhất giữ vai trò lọc + cửa sổ trang để STT và thứ tự sắp xếp
    luôn khớp với dữ liệu đang hiển thị.
    """

    url_clicked = Signal(str)
    selection_changed = Signal()
    detail_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows: list[dict] = []
        self.proxy: ReportFilter | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.table = ReportTable()
        self.table.url_clicked.connect(self.url_clicked.emit)
        self.table.detail_requested.connect(self.detail_requested.emit)
        layout.addWidget(self.table, 1)
        self.pager = Pagination()
        self.pager.changed.connect(lambda *_: self._apply_window())
        layout.addWidget(self.pager)

    def set_rows(self, rows: list[dict]) -> ReportFilter:
        self.rows = [dict(row, _stt=index + 1) for index, row in enumerate(rows)]
        model = ReportModel(self.rows)
        proxy = ReportFilter(self)
        proxy.setSourceModel(model)
        self.table.setModel(proxy)
        header = self.table.horizontalHeader()
        for column, (key, _, width) in enumerate(COLUMNS):
            self.table.setColumnWidth(column, width)
            if key == "stt":
                header.setSectionResizeMode(column, QHeaderView.Fixed)
        self.proxy = proxy
        self.pager.page = 0
        self._refresh_total()
        self._apply_window()
        if self.table.selectionModel():
            self.table.selectionModel().selectionChanged.connect(
                lambda *_: self.selection_changed.emit())
        return proxy

    def apply_filter(self, search: str, dims: tuple[str, str, str], url_mode: str = "") -> None:
        if not self.proxy:
            return
        self.proxy.set_criteria(search, *dims, url_mode)
        self.pager.page = 0
        self._refresh_total()
        self._apply_window()

    def _matches(self, row: dict) -> bool:
        proxy = self.proxy
        if not proxy:
            return True
        return row_matches(row, proxy.search, proxy.label, proxy.observability,
                           proxy.reach, proxy.url_only)

    def _refresh_total(self) -> None:
        if not self.proxy:
            return
        self.pager.set_total(sum(1 for row in self.rows if self._matches(row)))

    def _apply_window(self) -> None:
        if not self.proxy:
            return
        self.proxy.set_window(self.pager.offset(), self.pager.page_size)
        if self.table.selectionModel():
            self.table.clearSelection()
        self.table.clearSelection()
        self.table.setCurrentIndex(QModelIndex())

    def selected_record(self) -> dict | None:
        index = self.table.currentIndex()
        model = self.table.model()
        if not index.isValid() or model is None:
            return None
        source = model.mapToSource(index)
        rows = model.sourceModel().rows
        if 0 <= source.row() < len(rows):
            return rows[source.row()]
        return None

    def step(self, delta: int) -> dict | None:
        """Chọn dòng trước/sau trong trang đang xem; trả về hồ sơ mới chọn."""
        model = self.table.model()
        if model is None or model.rowCount() == 0:
            return None
        current = self.table.currentIndex()
        row = current.row() if current.isValid() else -1
        target = max(0, min(model.rowCount() - 1, row + delta))
        if target == row:
            return None
        self.table.selectRow(target)
        self.table.setCurrentIndex(model.index(target, COL_NAME))
        return self.selected_record()
