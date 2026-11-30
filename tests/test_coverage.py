"""Kiểm thử tích hợp: báo cáo có trường độ đầy đủ và GUI hiển thị đúng."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication  # noqa: E402

from ui.dashboard import DashboardPage  # noqa: E402

APP = QApplication.instance() or QApplication([])


def make_report(profiles: int, displayed: int) -> dict:
    rows = [{"id": str(100 + i), "name": f"P{i}", "profile_url": f"https://x/{i}",
             "classification": "LOW_MATCH", "observability": "OPEN",
             "reach_tier": "UNKNOWN", "reach_label": "Chưa quan sát được",
             "observability_label": "Mở – quan sát tốt",
             "dq_score": 80.0, "bf_score": 20.0, "bf_coverage": 100.0,
             "signal_coverage": 50.0}
            for i in range(profiles)]
    return {
        "metadata": {"source": "graphql", "profile_url": "https://www.facebook.com/x",
                     "generated_at": "2026-12-01T00:00:00+00:00"},
        "summary": {"profiles": profiles, "displayed_total": displayed,
                    "complete": profiles >= displayed, "missing": max(0, displayed - profiles),
                    "classified": {"LOW_MATCH": profiles}, "reach_tiers": {"UNKNOWN": profiles},
                    "observability": {"OPEN": profiles}, "high_reach": 0,
                    "valid": profiles, "duplicates": 0, "enriched": profiles},
        "results": rows,
    }


class CoverageTests(unittest.TestCase):
    def setUp(self):
        self.page = DashboardPage()

    def tearDown(self):
        self.page.deleteLater()

    def test_shows_incomplete_coverage(self):
        self.page.load(make_report(483, 606))
        text = self.page.notice.text()
        self.assertIn("483/606", text)
        self.assertIn("80%", text)
        self.assertIn("Facebook không trả thêm", text)

    def test_shows_complete_coverage(self):
        self.page.load(make_report(606, 606))
        text = self.page.notice.text()
        self.assertIn("606/606", text)
        self.assertNotIn("không trả thêm", text)

    def test_no_total_hides_coverage(self):
        report = make_report(10, 0)
        report["summary"]["displayed_total"] = None
        self.page.load(report)
        self.assertNotIn("độ đầy đủ", self.page.notice.text())


if __name__ == "__main__":
    unittest.main()
