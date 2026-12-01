"""Cửa sổ chính: sidebar điều hướng + stack màn hình, theo mockup."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (
    QFileDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMainWindow,
    QMessageBox, QPushButton, QStackedWidget, QVBoxLayout, QWidget,
)

from services import importer
from ui.collect_page import CollectPage
from ui.dashboard import DashboardPage
from ui.database_page import DatabasePage
from ui.feedback import ToastManager
from ui.import_page import ImportPage
from ui.responsive import COLLAPSE_BELOW, EXPAND_ABOVE, scrollable
from ui.theme import ACCENT, BORDER, CARD, MUTED
from ui.tools_pages import (AiPage, ClassificationPage, EvaluatorPage, ExportPage,
                            QualityPage, ReviewPage)

ROOT = Path(__file__).resolve().parents[1]
EXPORTS = ROOT / "exports"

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
}


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Facebook Friend Intelligence")
        self._fit_to_screen()
        self.setMinimumSize(760, 520)
        self.sidebar_collapsed = False
        self._auto_collapsed = False
        self._full_names = [name for name, _ in NAV]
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
            # Bọc trong vùng cuộn: màn hình thấp vẫn cuộn tới được tham số ở dưới.
            self.stack.addWidget(scrollable(page))
            if hasattr(page, "report_ready"):
                page.report_ready.connect(self.adopt_report)
            if hasattr(page, "notify"):
                page.notify.connect(self.toast)
            if isinstance(page, DatabasePage):
                page.open_profile = lambda url: QDesktopServices.openUrl(QUrl(url))
        self.pages["Tiêu chí nghiệp vụ"].criteria_changed.connect(self.recompute)
        self.nav.setCurrentRow(0)

        self.toasts = ToastManager(self)
        self.statusBar().showMessage("Sẵn sàng")
        self.load_latest(silent=True)

    def _fit_to_screen(self) -> None:
        """Mở cửa sổ vừa màn hình hiện tại thay vì cố định 1440×900."""
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            self.resize(1280, 800)
            return
        available = screen.availableGeometry()
        width = min(1440, int(available.width() * 0.94))
        height = min(900, int(available.height() * 0.92))
        self.resize(width, height)
        self.move(available.x() + (available.width() - width) // 2,
                  available.y() + (available.height() - height) // 2)

    def resizeEvent(self, event) -> None:
        """Giữ toast ở góc phải; tự thu gọn thanh bên khi cửa sổ hẹp."""
        super().resizeEvent(event)
        if getattr(self, "toasts", None):
            self.toasts._layout()
        if not hasattr(self, "nav"):
            return
        width = event.size().width()
        if width < COLLAPSE_BELOW and not self.sidebar_collapsed:
            self.set_nav_collapsed(True)
            self._auto_collapsed = True
        elif width > EXPAND_ABOVE and self.sidebar_collapsed and self._auto_collapsed:
            self.set_nav_collapsed(False)
            self._auto_collapsed = False

    def toast(self, message: str, kind: str = "info") -> None:
        """Hiển thị panel nổi, không chặn thao tác."""
        self.toasts.show(message, kind)

    def toggle_nav(self) -> None:
        """Nút ‹/›: người dùng chủ động thu gọn hoặc mở rộng thanh bên."""
        self._auto_collapsed = False
        self.set_nav_collapsed(not self.sidebar_collapsed)

    def set_nav_collapsed(self, collapsed: bool) -> None:
        """Thu gọn sidebar còn icon, hoặc mở rộng lại."""
        if collapsed:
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
        self.sidebar_collapsed = collapsed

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
        files = sorted(EXPORTS.glob("ffi-report-*.json")) if EXPORTS.is_dir() else []
        if not files:
            if not silent:
                QMessageBox.information(self, "Chưa có dữ liệu",
                                        "Chưa có báo cáo. Import dữ liệu hoặc thu thập qua Chrome trước.")
            return
        self.load_path(files[-1])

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
        self.statusBar().showMessage(
            f"{summary.get('profiles', 0)} hồ sơ · nguồn: "
            f"{report.get('metadata', {}).get('source_name') or report.get('metadata', {}).get('profile_url') or '—'}")
        self.toast(f"Đã nạp báo cáo · {summary.get('profiles', 0)} hồ sơ", "success")
        self.nav.setCurrentRow(0)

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
