"""Kiểm thử xuất Excel: 5 sheet, chặn công thức, dữ liệu rỗng vẫn hợp lệ."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from openpyxl import load_workbook  # noqa: E402

from services.excel_export import export  # noqa: E402


def sample_report(results):
    return {
        "metadata": {"profile_url": "https://www.facebook.com/x", "generated_at": "2026-12-01T00:00:00+00:00",
                     "criteria": {"name": "Test", "keywords": ["túi"]}, "scoring_version": "ffi-1.0.0"},
        "summary": {"profiles": len(results), "high_reach": 0, "observability": {"OPEN": len(results)}, "locked": 0},
        "results": results,
    }


class ExcelTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.dir = Path(self.temp.name)
        self.source = self.dir / "ffi-report-1.json"

    def tearDown(self):
        self.temp.cleanup()

    def test_five_sheets_and_formula_injection_blocked(self):
        self.source.write_text(json.dumps(sample_report([{
            "id": "1", "name": "=cmd|'/c calc'!A1", "profile_url": "https://www.facebook.com/x",
            "classification": "LOW_MATCH", "reason": "@SUM(1)", "bf_score": 10,
            "dq_score": 80, "bf_coverage": 100, "scoring_version": "ffi-1.0.0",
        }])), encoding="utf-8")
        target = export(self.source, self.dir / "out.xlsx")
        workbook = load_workbook(target)
        self.assertEqual(workbook.sheetnames, ["Summary", "Profiles", "Analysis", "Import_Errors", "Criteria"])
        names = [row[1] for row in workbook["Profiles"].iter_rows(min_row=2, values_only=True)]
        self.assertEqual(names[0], "'=cmd|'/c calc'!A1")

    def test_empty_results_still_create_sheets(self):
        self.source.write_text(json.dumps(sample_report([])), encoding="utf-8")
        target = export(self.source, self.dir / "empty.xlsx")
        workbook = load_workbook(target)
        self.assertEqual(len(workbook.sheetnames), 5)
        self.assertEqual(workbook["Profiles"].max_row, 1)


if __name__ == "__main__":
    unittest.main()
