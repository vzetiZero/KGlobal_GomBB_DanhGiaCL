"""Popup chi tiết hồ sơ và bảng Cơ sở dữ liệu toàn khung."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

ROWS = [
    {"id": "1", "name": "An <b>", "friends_count": 20, "followers_count": 5, "dq_score": 70,
     "classification": "LOW_MATCH", "work": "Cửa hàng túi", "city": "Hà Nội",
     "profile_url": "https://www.facebook.com/an", "reason": "ít bằng chứng"},
    {"id": "2", "name": "Bình", "friends_count": 100, "followers_count": None, "dq_score": 55,
     "classification": "POTENTIAL_MATCH", "profile_url": ""},
    {"id": "3", "name": "Chi", "friends_count": 3, "dq_score": 90,
     "classification": "STRONG_MATCH", "profile_url": "https://www.facebook.com/chi"},
]
# Báo cáo thật luôn có các trường này (bộ lọc dựa vào chúng).
for _row in ROWS:
    _row.setdefault("observability", "OPEN")
    _row.setdefault("observability_label", "Mở")
    _row.setdefault("reach_tier", "LOW")
    _row.setdefault("reach_label", "Thấp")


class ProfileDialogTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from ui.database_page import DatabasePage

        self.page = DatabasePage()
        self.opened = []
        self.page.open_profile = self.opened.append
        self.page.load({"results": ROWS})

    def tearDown(self):
        self.page.dialog.close()
        self.page.deleteLater()

    def test_no_fixed_detail_panel(self):
        self.assertFalse(hasattr(self.page, "detail_title"))
        self.assertFalse(self.page.dialog.isVisible())

    def test_name_click_opens_popup(self):
        from ui.widgets import COL_NAME

        table = self.page.table
        index = table.model().index(1, COL_NAME)
        table._on_click(index)
        self.assertTrue(self.page.dialog.isVisible())
        self.assertIn("Bình", self.page.dialog.title.text())

    def test_popup_content_escaped_and_complete(self):
        dialog = self.page.show_detail()
        text = dialog.text()
        for word in ("Phân loại", "Bạn bè", "Công việc", "Cửa hàng túi", "Hà Nội", "ít bằng chứng"):
            self.assertIn(word, text)
        self.assertIn("An <b>", dialog.title.text())  # tên có ký tự HTML vẫn hiện đúng

    def test_step_and_open(self):
        dialog = self.page.show_detail()
        dialog._step(1)
        self.assertIn("Bình", dialog.title.text())
        self.assertFalse(dialog.open_button.isEnabled())  # Bình không có liên kết
        dialog._step(1)
        dialog._step(1)  # đã ở cuối trang: giữ nguyên
        self.assertIn("Chi", dialog.title.text())
        dialog.open_button.click()
        self.assertEqual(self.opened, ["https://www.facebook.com/chi"])

    def test_numeric_sort(self):
        from ui.widgets import COLUMNS

        column = next(i for i, (key, _, _) in enumerate(COLUMNS) if key == "friends_count")
        table = self.page.table
        table.sortByColumn(column, Qt.DescendingOrder)
        values = [table.model().index(r, column).data() for r in range(3)]
        self.assertEqual(values, ["100", "20", "3"])

    def test_long_text_tooltip(self):
        from ui.widgets import COLUMNS

        column = next(i for i, (key, _, _) in enumerate(COLUMNS) if key == "work")
        tip = self.page.table.model().index(0, column).data(Qt.ToolTipRole)
        self.assertEqual(tip, "Cửa hàng túi")


if __name__ == "__main__":
    unittest.main()
