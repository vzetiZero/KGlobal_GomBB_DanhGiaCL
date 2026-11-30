"""Kiểm thử trường tổng kỳ vọng và truyền qua worker."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication  # noqa: E402

from ui.collect_page import CollectPage, CollectWorker  # noqa: E402

APP = QApplication.instance() or QApplication([])


class ExpectedTotalTests(unittest.TestCase):
    def setUp(self):
        self.page = CollectPage()

    def tearDown(self):
        self.page.deleteLater()

    def test_default_is_zero_shows_hint(self):
        self.assertEqual(self.page.expected_total.value(), 0)
        self.assertEqual(self.page.expected_total.specialValueText(), "Tự đọc từ trang")

    def test_accepts_custom_total(self):
        self.page.expected_total.setValue(606)
        self.assertEqual(self.page.expected_total.value(), 606)

    def test_worker_receives_target(self):
        worker = CollectWorker("copy", "https://x", 100, 10, True, 606)
        self.assertEqual(worker.args[-1], 606)
        self.assertTrue(worker.args[-2])

    def test_zero_target_means_none(self):
        worker = CollectWorker("copy", "https://x", 100, 10, True, 0)
        self.assertEqual(worker.args[-1] or None, None)


if __name__ == "__main__":
    unittest.main()
