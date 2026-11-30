"""Kiểm thử trường 'Số hồ sơ mở đọc chỉ số' nhận giá trị lớn."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication  # noqa: E402

from ui.collect_page import CollectPage  # noqa: E402

APP = QApplication.instance() or QApplication([])


class EnrichRangeTests(unittest.TestCase):
    def setUp(self):
        self.page = CollectPage()

    def tearDown(self):
        self.page.deleteLater()

    def test_accepts_500(self):
        self.page.enrich.setValue(500)
        self.assertEqual(self.page.enrich.value(), 500)

    def test_accepts_up_to_5000(self):
        self.page.limit.setValue(5000)
        self.page.enrich.setValue(5000)
        self.assertEqual(self.page.enrich.value(), 5000)

    def test_clamped_to_limit(self):
        self.page.limit.setValue(100)
        self.page.enrich.setValue(400)
        self.assertLessEqual(self.page.enrich.value(), 100)
        self.assertEqual(self.page._effective_enrich(), 100)

    def test_effective_enrich_never_exceeds_limit(self):
        self.page.enrich.setValue(300)
        self.page.limit.setValue(50)
        self.assertEqual(self.page._effective_enrich(), self.page.enrich.value())

    def test_old_cap_200_removed(self):
        self.page.limit.setValue(2000)
        self.page.enrich.setValue(2000)
        self.assertGreater(self.page.enrich.value(), 200)


if __name__ == "__main__":
    unittest.main()
