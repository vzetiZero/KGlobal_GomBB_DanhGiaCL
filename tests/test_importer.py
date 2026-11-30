"""Kiểm thử Import Engine: CSV/XLSX/JSON, mapping, validation, dedupe."""
from __future__ import annotations

import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from openpyxl import Workbook  # noqa: E402

from services import importer  # noqa: E402


class ReadTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.dir = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def make_csv(self, rows, name="data.csv", encoding="utf-8-sig"):
        path = self.dir / name
        with path.open("w", encoding=encoding, newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)
        return path

    def test_csv_utf8_bom_vietnamese(self):
        path = self.make_csv([{"Tên": "Nguyễn Văn A", "url": "https://www.facebook.com/nguyenvana", "followers": "5,2K"}])
        columns, rows = importer.read_rows(path)
        self.assertIn("Tên", columns)
        self.assertEqual(rows[0]["Tên"], "Nguyễn Văn A")

    def test_unsupported_extension(self):
        path = self.dir / "data.txt"
        path.write_text("x")
        with self.assertRaises(ValueError):
            importer.read_rows(path)

    def test_json_records_key(self):
        path = self.dir / "data.json"
        path.write_text(json.dumps({"records": [{"id": "1", "name": "A"}, {"id": "2", "name": "B"}]}), encoding="utf-8")
        columns, rows = importer.read_rows(path)
        self.assertEqual(len(rows), 2)
        self.assertIn("name", columns)

    def test_xlsx_read(self):
        path = self.dir / "data.xlsx"
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(["Name", "Profile URL", "Followers"])
        sheet.append(["Trần B", "https://www.facebook.com/tranb", 1200])
        workbook.save(path)
        columns, rows = importer.read_rows(path)
        self.assertEqual(columns, ["Name", "Profile URL", "Followers"])
        self.assertEqual(rows[0]["Name"], "Trần B")


class MappingTests(unittest.TestCase):
    def test_suggests_aliases(self):
        mapping = importer.suggest_mapping(["Name", "Profile URL", "followers_count", "Công việc"])
        self.assertEqual(mapping["name"], "Name")
        self.assertEqual(mapping["profile_url"], "Profile URL")
        self.assertEqual(mapping["followers_count"], "followers_count")
        self.assertEqual(mapping["work"], "Công việc")

    def test_normalize_extracts_id_from_url(self):
        record = importer.normalize_row(
            {"url": "https://www.facebook.com/profile.php?id=6159464", "name": "X"},
            {"profile_url": "url", "name": "name"},
        )
        self.assertEqual(record["id"], "6159464")

    def test_normalize_rejects_non_facebook_url(self):
        record = importer.normalize_row({"url": "https://example.com/x", "name": "X"},
                                        {"profile_url": "url", "name": "name"})
        self.assertEqual(record["profile_url"], "")

    def test_dedupes_by_id_then_url(self):
        records = [
            {"id": "1", "name": "A", "profile_url": ""},
            {"id": "1", "name": "A2", "profile_url": "https://www.facebook.com/a"},
            {"id": "", "name": "B", "profile_url": "https://www.facebook.com/b?ref=1"},
            {"id": "", "name": "B2", "profile_url": "https://www.facebook.com/b?ref=2"},
        ]
        unique, duplicates = importer.dedupe(records)
        self.assertEqual(duplicates, 2)
        self.assertEqual(len(unique), 2)

    def test_dedupe_does_not_merge_on_name_only(self):
        records = [{"id": "", "name": "Trần B", "profile_url": ""},
                   {"id": "", "name": "Trần B", "profile_url": ""}]
        unique, duplicates = importer.dedupe(records)
        self.assertEqual(len(unique), 2)
        self.assertEqual(duplicates, 0)


class ImportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.dir = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_full_import_report_shape(self):
        path = self.dir / "data.csv"
        with path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=["name", "profile_url", "followers", "Công việc"])
            writer.writeheader()
            writer.writerow({"name": "Shop A", "profile_url": "https://www.facebook.com/shopa",
                             "followers": "5200", "Công việc": "bán buôn túi xách"})
            writer.writerow({"name": "", "profile_url": "", "followers": "", "Công việc": ""})
        report = importer.import_file(path, criteria={"keywords": ["túi xách"]})
        self.assertEqual(report["summary"]["profiles"], 1)
        self.assertEqual(len(report["results"]), 1)
        self.assertGreater(report["results"][0]["bf_score"], 0)
        self.assertIn("criteria", report["metadata"])

    def test_row_without_identity_produces_empty_report_with_reasons(self):
        path = self.dir / "bad.csv"
        with path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=["name", "profile_url"])
            writer.writeheader()
            writer.writerow({"name": "Chỉ có tên", "profile_url": ""})
        report = importer.import_file(path)
        self.assertEqual(report["summary"]["profiles"], 0)
        self.assertEqual(report["results"], [])
        self.assertEqual(report["summary"]["issues"]["error"], 1)

    def test_missing_business_description_is_warning_not_error(self):
        path = self.dir / "warn.csv"
        with path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=["name", "profile_url"])
            writer.writeheader()
            writer.writerow({"name": "A", "profile_url": "https://www.facebook.com/a"})
        report = importer.import_file(path)
        self.assertEqual(report["summary"]["issues"]["error"], 0)
        self.assertGreater(report["summary"]["issues"]["warning"], 0)
        self.assertIsNone(report["results"][0]["bf_score"])


if __name__ == "__main__":
    unittest.main()
