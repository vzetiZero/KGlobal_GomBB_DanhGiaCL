"""Cửa sổ chính: sidebar điều hướng + stack màn hình, theo mockup."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (
    QFileDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMainWindow,
    QMessageBox, QPushButton, QScrollArea, QStackedWidget, QVBoxLayout, QWidget,
)

from services import importer, sources
from ui.collect_page import CollectPage
from ui.dashboard import DashboardPage
from ui.database_page import DatabasePage
from ui.feedback import ToastManager
from ui.import_page import ImportPage
from ui.settings_page import SettingsPage
from ui.theme import ACCENT, BORDER, CARD, MUTED
from ui.tools_pages import (AiPage, ClassificationPage, EvaluatorPage, ExportPage,
                            QualityPage, ReviewPage, _exports_path)

ROOT = Path(__file__).resolve().parents[1]
# Cùng thư mục với Cấu hình/Xuất: cạnh .exe khi build, trong mã nguồn khi chạy rời.
EXPORTS = _exports_path()

NAV = [
    ("Tổng quan", DashboardPage),
    ("Thu thập Chrome", CollectPage),
    ("Nhập dữ liệu", ImportPage),
    ("Cơ sở dữ liệu", DatabasePage),
    ("Phân tích chất lượng", QualityPage),
    ("Tiêu chí nghiệp vụ", EvaluatorPage),
    ("Phân tích AI", AiPage),
    ("Phân nhóm", ClassificationPage),
    ("Duyệt kết quả", ReviewPage),
    ("Báo cáo & Xuất", ExportPage),
    ("Cấu hình", SettingsPage),
]

ICONS = {
    "Tổng quan": "◫",
    "Thu thập Chrome": "◎",
    "Nhập dữ liệu": "⇣",
    "Cơ sở dữ liệu": "▤",
    "Phân tích chất lượng": "◔",
    "Tiêu chí nghiệp vụ": "⚙",
    "Phân tích AI": "✳",
    "Phân nhóm": "❏",
    "Duyệt kết quả": "✓",
    "Báo cáo & Xuất": "⇡",
    "Cấu hình": "⚒",
}

BREADCRUMB = {
    "Tổng quan": "Tổng quan dữ liệu",
    "Thu thập Chrome": "Thu thập trực tiếp",
    "Nhập dữ liệu": "Nhập CSV/XLSX/JSON",
    "Cơ sở dữ liệu": "Danh sách hồ sơ",
    "Phân tích chất lượng": "Điểm chất lượng dữ liệu",
    "Tiêu chí nghiệp vụ": "Trọng số và ngưỡng",
    "Phân tích AI": "Tổng hợp bằng model",
    "Phân nhóm": "Nhóm kết quả",
    "Duyệt kết quả": "Ghi đè nhãn",
    "Báo cáo & Xuất": "Excel · CSV · JSON",
    "Cấu hình": "Dữ liệu và hệ thống",
}


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Facebook Friend Intelligence")
        self.resize(1440, 900)
        self.report: dict | None = None
        self.current_source: str = ""
        self.pages: dict[str, QWidget] = {}

        central = QWidget()
        self.setCentralWidget(central)
        layout = QHBoxLayout(central)
        layout.setContentsMargins(14, 14, 14, 12)
        layout.setSpacing(14)

        sidebar = QWidget()
        sidebar.setFixedWidth(250)
        self.sidebar = sidebar
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(0, 0, 0, 0)
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(4)
        self.brand = QLabel("Facebook Friend\nIntelligence")
        self.brand.setObjectName("PageTitle")
        self.brand.setStyleSheet("font-size:19px;")
        self.toggle_sidebar = QPushButton("‹")
        self.toggle_sidebar.setFixedSize(26, 26)
        self.toggle_sidebar.setToolTip("Thu gọn / mở rộng thanh bên")
        self.toggle_sidebar.setStyleSheet(
            f"QPushButton {{ border:1px solid {BORDER}; border-radius:13px; background:{CARD};"
            f"font-size:14px; padding:0; }} "
            f"QPushButton:hover {{ border-color:{ACCENT}; color:{ACCENT}; }}")
        self.toggle_sidebar.clicked.connect(self.toggle_nav)
        top.addWidget(self.brand)
        top.addStretch()
        top.addWidget(self.toggle_sidebar, 0, Qt.AlignTop)
        side.addLayout(top)
        subtitle = QLabel("Giao diện desktop")
        subtitle.setStyleSheet(
            f"color:{ACCENT}; background:#e7f0fb; border-radius:10px; padding:2px 10px; font-size:12px;")
        self.subtitle = subtitle
        self.breadcrumb = QLabel(BREADCRUMB["Tổng quan"])
        self.breadcrumb.setObjectName("PageSub")
        self.breadcrumb.setStyleSheet(f"color:{ACCENT}; margin-top:6px;")
        side.addWidget(subtitle, alignment=Qt.AlignLeft)
        side.addWidget(self.breadcrumb)
        side.addSpacing(12)

        self.nav = QListWidget()
        self.nav.setObjectName("Nav")
        for name, _ in NAV:
            item = QListWidgetItem(name)
            item.setSizeHint(QSize(0, 38))
            self.nav.addItem(item)
        self.nav.currentRowChanged.connect(self.change_page)
        side.addWidget(self.nav, 1)

        self.open_button = QPushButton("Mở báo cáo JSON")
        self.open_button.clicked.connect(self.open_report_dialog)
        self.latest_button = QPushButton("Báo cáo mới nhất")
        self.latest_button.clicked.connect(lambda: self.load_latest())
        side.addWidget(self.open_button)
        side.addWidget(self.latest_button)
        layout.addWidget(sidebar)

        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)

        for name, page_class in NAV:
            page = page_class()
            self.pages[name] = page
            self.stack.addWidget(self._wrap_scroll(page))
            if hasattr(page, "report_ready"):
                page.report_ready.connect(self.adopt_report)
            if hasattr(page, "notify"):
                page.notify.connect(self.toast)
            if isinstance(page, DatabasePage):
                page.open_profile = lambda url: QDesktopServices.openUrl(QUrl(url))
        self.pages["Tiêu chí nghiệp vụ"].criteria_changed.connect(self.recompute)
        settings = self.pages["Cấu hình"]
        settings.is_busy = self.pages["Thu thập Chrome"].is_running
        settings.data_cleared.connect(self.clear_data)
        self.pages["Báo cáo & Xuất"].open_report = self.load_path
        self.nav.setCurrentRow(0)

        self.toasts = ToastManager(self)
        self.statusBar().showMessage("Sẵn sàng")
        self.load_latest(silent=True)

    def _wrap_scroll(self, page: QWidget) -> QScrollArea:
        """Bọc mỗi trang trong vùng cuộn để co giãn theo mọi kích thước màn hình.

        Nội dung luôn khớp bề ngang khung nhìn (widgetResizable) và tự hiện
        thanh cuộn dọc khi cao hơn màn hình, nên phần dưới (log, ghi chú)
        không còn bị cắt trên máy có độ phân giải thấp.
        """
        scroll = QScrollArea()
        scroll.setObjectName("PageScroll")
        scroll.setWidget(page)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        # Không dùng setStyleSheet("background:transparent") không selector trên
        # viewport: quy tắc đó lan xuống mọi widget con và xoá nền nút Primary.
        scroll.viewport().setObjectName("PageViewport")
        return scroll

    def current_page(self) -> QWidget | None:
        """Trang đang hiển thị (đã bỏ lớp QScrollArea bọc ngoài)."""
        current = self.stack.currentWidget()
        if isinstance(current, QScrollArea):
            return current.widget()
        return current

    def resizeEvent(self, event) -> None:
        """Giữ toast ở góc phải khi cửa sổ đổi kích thước."""
        super().resizeEvent(event)
        if getattr(self, "toasts", None):
            self.toasts._layout()

    def toast(self, message: str, kind: str = "info") -> None:
        """Hiển thị panel nổi, không chặn thao tác."""
        self.toasts.show(message, kind)

    def toggle_nav(self) -> None:
        """Thu gọn sidebar còn icon chữ cái đầu, hoặc mở rộng lại."""
        collapsed = self.sidebar.width() > 90
        if collapsed:
            self._full_names = [name for name, _ in NAV]
            self.sidebar.setFixedWidth(64)
            for index, name in enumerate(self._full_names):
                self.nav.item(index).setText(ICONS.get(name, name[0]))
                self.nav.item(index).setToolTip(name)
            self.nav.setStyleSheet(
                "QListWidget#Nav::item { padding: 10px 0px; font-size: 16px; }")
            for index in range(self.nav.count()):
                self.nav.item(index).setSizeHint(QSize(0, 42))
            self.brand.setText("FFI")
            self.brand.setStyleSheet("font-size:16px; font-weight:700;")
            self.toggle_sidebar.setText("›")
            self.toggle_sidebar.show()
            self.subtitle.hide()
            self.breadcrumb.hide()
            self.open_button.hide()
            self.latest_button.hide()
        else:
            self.sidebar.setFixedWidth(250)
            for index, name in enumerate(self._full_names):
                self.nav.item(index).setText(name)
                self.nav.item(index).setToolTip("")
                self.nav.item(index).setSizeHint(QSize(0, 38))
            self.nav.setStyleSheet("")
            self.brand.setText("Facebook Friend\nIntelligence")
            self.brand.setStyleSheet("font-size:19px;")
            self.toggle_sidebar.setText("‹")
            self.subtitle.show()
            self.breadcrumb.show()
            self.open_button.show()
            self.latest_button.show()
        self.sidebar_collapsed = not collapsed

    def change_page(self, index: int) -> None:
        if 0 <= index < self.stack.count():
            self.stack.setCurrentIndex(index)
            name = NAV[index][0]
            self.breadcrumb.setText(BREADCRUMB.get(name, ""))
            running = self.pages.get("Thu thập Chrome")
            if name == "Thu thập Chrome" and running is not None and running.is_running():
                self.toast("Đang thu thập — log cập nhật trực tiếp trong màn hình.", "info")

    def open_report_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Chọn báo cáo JSON", str(EXPORTS), "JSON (*.json)")
        if path:
            self.load_path(Path(path))

    def load_latest(self, silent: bool = False) -> None:
        latest = sources.latest_report(EXPORTS)
        if latest is None:
            if not silent:
                QMessageBox.information(self, "Chưa có dữ liệu",
                                        "Chưa có báo cáo. Import dữ liệu hoặc thu thập qua Chrome trước.")
            return
        self.load_path(latest)

    def load_path(self, path: Path) -> None:
        try:
            report = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            QMessageBox.critical(self, "Không đọc được báo cáo", f"{path.name}: {exc}")
            return
        if "results" not in report:
            QMessageBox.warning(self, "Sai định dạng", "JSON không có trường 'results'.")
            return
        self.adopt_report(report, str(path))

    def adopt_report(self, report: dict, source: str = "") -> None:
        self.report = report
        self.current_source = source
        for name, page in self.pages.items():
            loader = getattr(page, "load", None)
            if callable(loader):
                try:
                    loader(report)
                except TypeError:
                    loader(report)
        summary = report.get("summary", {})
        uid = sources.report_uid(report)
        self.statusBar().showMessage(
            f"{summary.get('profiles', 0)} hồ sơ · UID nguồn: {uid or '—'} · nguồn: "
            f"{report.get('metadata', {}).get('source_name') or report.get('metadata', {}).get('profile_url') or '—'}")
        self.toast(f"Đã nạp báo cáo · {summary.get('profiles', 0)} hồ sơ", "success")
        self.nav.setCurrentRow(0)

    def clear_data(self) -> None:
        """Làm trống mọi màn hình sau khi Cấu hình xoá toàn bộ dữ liệu."""
        empty = {"results": [], "summary": {}, "metadata": {}}
        self.report = None
        self.current_source = ""
        for page in self.pages.values():
            loader = getattr(page, "load", None)
            if callable(loader):
                loader(empty)
        self.statusBar().showMessage("Đã xoá toàn bộ dữ liệu. Thu thập hoặc nhập dữ liệu mới.")

    def recompute(self, criteria: dict) -> None:
        """Chấm lại Business Fit với tiêu chí mới mà không ghi đè báo cáo gốc trên đĩa."""
        if not self.report:
            QMessageBox.information(self, "Chưa có báo cáo", "Mở báo cáo trước khi áp dụng tiêu chí.")
            return
        from services import scoring

        thresholds = criteria.pop("thresholds", None)
        for row in self.report.get("results", []):
            record = {
                "id": row.get("id"), "display_name": row.get("name"),
                "profile_url": row.get("profile_url"),
                "headline": row.get("headline"),
                "work": row.get("work"),
                "business_description": " · ".join(x for x in (row.get("headline"), row.get("work")) if x),
                "business_category": row.get("work") or "",
                "applicable_fields": {"display_name", "profile_url", "business_description", "business_category"},
            }
            signals = {"friends_count": row.get("friends_count"),
                       "followers_count": row.get("followers_count"),
                       "mutual_friend_labels": row.get("mutual_labels"),
                       "locked": row.get("locked"),
                       "work": [row.get("work")] if row.get("work") else [],
                       "headline": row.get("headline")}
            analysis = scoring.analyze(record, criteria, 70, signals, thresholds)
            row["bf_score"] = analysis.bf_score
            row["bf_coverage"] = analysis.coverage
            row["classification"] = analysis.label
            row["reason"] = analysis.reason
        summary = self.report.get("summary", {})
        counter: dict[str, int] = {}
        for row in self.report.get("results", []):
            counter[row["classification"]] = counter.get(row["classification"], 0) + 1
        summary["classified"] = counter
        self.report.setdefault("metadata", {})["criteria"] = criteria
        self.adopt_report(self.report, self.current_source)
        self.statusBar().showMessage("Đã áp dụng tiêu chí mới. Xuất báo cáo để lưu kết quả.")
