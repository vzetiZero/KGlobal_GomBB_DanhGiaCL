"""Kiểm thử sự kiện 'total': GUI nhận tổng số bạn bè và tính phần trăm."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication  # noqa: E402

from ui.collect_page import CollectPage  # noqa: E402

APP = QApplication.instance() or QApplication([])


class TotalEventTests(unittest.TestCase):
    def setUp(self):
        self.page = CollectPage()

    def tearDown(self):
        self.page.deleteLater()

    def test_total_event_sets_progress_and_badge(self):
        self.page.on_event("total", {"displayed_total": 606})
        self.assertEqual(self.page.displayed_total, 606)
        self.assertIn("0/606", self.page.log_badge.text())
        self.assertIn("606", self.page.log.toPlainText())

    def test_friend_events_compute_percentage(self):
        self.page.on_event("total", {"displayed_total": 600})
        self.page.on_event("friend", {"index": 1, "name": "A", "id": "1"})
        for index in range(2, 301):
            self.page.friend_count = index - 1
        self.page.friend_count = 300
        self.assertEqual(self.page._percent(), 50)

    def test_missing_total_keeps_unknown(self):
        self.page.on_event("total", {"displayed_total": None})
        self.assertIsNone(self.page.displayed_total)
        self.assertIsNone(self.page._percent())
        self.assertIn("0 hồ sơ", self.page.log_badge.text())

    def test_percent_caps_at_99(self):
        self.page.on_event("total", {"displayed_total": 100})
        self.page.friend_count = 500
        self.assertEqual(self.page._percent(), 99)


if __name__ == "__main__":
    unittest.main()
