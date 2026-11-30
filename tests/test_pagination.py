"""Kiểm thử STT, phân trang, liên kết và sidebar thu gọn."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication  # noqa: E402

from ui.widgets import COLUMNS, PagedTable, row_matches  # noqa: E402

APP = QApplication.instance() or QApplication([])
URL_COL = next(i for i, (key, _, _) in enumerate(COLUMNS) if key == "profile_url")
STT_COL = 0


def make_rows(count: int) -> list[dict]:
    return [
        {
            "id": str(100 + index), "name": f"Hồ sơ {index:02d}",
            "profile_url": f"https://www.facebook.com/p{index}" if index % 2 == 0 else "",
            "classification": "LOW_MATCH" if index < 5 else "INSUFFICIENT_DATA",
            "observability": "OPEN" if index % 3 == 0 else "LIMITED",
            "reach_tier": "HIGH" if index % 7 == 0 else "UNKNOWN",
            "reach_label": "Tầm ảnh hưởng cao" if index % 7 == 0 else "Chưa quan sát được",
            "observability_label": "Mở – quan sát tốt",
            "dq_score": 80.0, "bf_score": 20.0,
        }
        for index in range(count)
    ]


class PaginationTests(unittest.TestCase):
    def setUp(self):
        self.paged = PagedTable()
        self.paged.set_rows(make_rows(120))

    def tearDown(self):
        self.paged.deleteLater()

    def test_default_page_size_50(self):
        self.assertEqual(self.paged.pager.page_size, 50)
        self.assertEqual(self.paged.table.model().rowCount(), 50)
        self.assertEqual(self.paged.pager.total, 120)

    def test_next_page(self):
        self.paged.pager.go(1)
        self.assertEqual(self.paged.table.model().rowCount(), 50)
        self.assertEqual(self.paged.table.model().index(0, STT_COL).data(), 51)

    def test_last_page_partial(self):
        self.paged.pager.go(self.paged.pager.pages() - 1)
        self.assertEqual(self.paged.table.model().rowCount(), 20)
        self.assertEqual(self.paged.table.model().index(0, STT_COL).data(), 101)

    def test_stt_is_global_and_increasing(self):
        self.paged.pager.go(1)
        model = self.paged.table.model()
        values = [model.index(r, STT_COL).data() for r in range(model.rowCount())]
        self.assertEqual(values, list(range(51, 101)))

    def test_page_size_change_resets_page(self):
        self.paged.pager.go(2)
        self.paged.pager.size.setCurrentIndex(1)  # 100/trang
        self.assertEqual(self.paged.pager.page, 0)
        self.assertEqual(self.paged.table.model().rowCount(), 100)

    def test_filter_resets_page_and_updates_total(self):
        self.paged.pager.go(1)
        self.paged.apply_filter("", ("LOW_MATCH", "", ""))
        self.assertEqual(self.paged.pager.page, 0)
        self.assertEqual(self.paged.pager.total, 5)
        self.assertEqual(self.paged.table.model().rowCount(), 5)

    def test_url_filter_has_and_none(self):
        self.paged.apply_filter("", ("", "", ""), "has")
        self.assertEqual(self.paged.pager.total, 60)
        self.paged.apply_filter("", ("", "", ""), "none")
        self.assertEqual(self.paged.pager.total, 60)

    def test_search_by_id(self):
        self.paged.apply_filter("Hồ sơ 07", ("", "", ""))
        self.assertEqual(self.paged.pager.total, 1)

    def test_link_role_returns_url(self):
        model = self.paged.table.model()
        self.assertEqual(model.index(0, URL_COL).data(Qt_UserRole()), "https://www.facebook.com/p0")


def Qt_UserRole():
    from PySide6.QtCore import Qt

    return Qt.UserRole


class RowMatchTests(unittest.TestCase):
    def test_empty_filters_match(self):
        self.assertTrue(row_matches({"name": "A"}, "", "", "", ""))

    def test_url_none(self):
        self.assertFalse(row_matches({"profile_url": "https://x"}, "", "", "", "", "none"))
        self.assertTrue(row_matches({"profile_url": ""}, "", "", "", "", "none"))

    def test_url_has(self):
        self.assertTrue(row_matches({"profile_url": "https://x"}, "", "", "", "", "has"))
        self.assertFalse(row_matches({"profile_url": ""}, "", "", "", "", "has"))


class SidebarTests(unittest.TestCase):
    def setUp(self):
        from ui.main_window import MainWindow

        self.window = MainWindow()

    def tearDown(self):
        self.window.deleteLater()

    def test_toggle_collapses_and_restores(self):
        self.window.toggle_nav()
        self.assertEqual(self.window.sidebar.width(), 64)
        self.assertNotEqual(self.window.nav.item(0).text(), "Tổng quan")
        # Mỗi mục phải có icon riêng, không trùng chữ cái đầu.
        collapsed = [self.window.nav.item(i).text() for i in range(self.window.nav.count())]
        self.assertEqual(len(collapsed), len(set(collapsed)))
        self.window.toggle_nav()
        self.assertEqual(self.window.sidebar.width(), 250)
        self.assertEqual(self.window.nav.item(0).text(), "Tổng quan")

    def test_nav_order_collect_before_import(self):
        names = [self.window.nav.item(i).text() for i in range(self.window.nav.count())]
        self.assertLess(names.index("Thu thập Chrome"), names.index("Nhập dữ liệu"))


if __name__ == "__main__":
    unittest.main()
