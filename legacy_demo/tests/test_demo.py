from __future__ import annotations

import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core import collect, demo_records, export_report, normalize, parse_profile


class DemoTests(unittest.TestCase):
    def test_profile_validation(self):
        self.assertEqual(parse_profile("https://m.facebook.com/profile.php?id=123&ref=x")[0], "123")
        self.assertEqual(parse_profile("https://www.facebook.com/Example.Name/?ref=x")[1], "https://www.facebook.com/example.name")
        for url in ("https://facebook.com.evil.test/name", "http://facebook.com/name", "https://facebook.com/groups/123", "https://facebook.com/login", "https://facebook.com/profile.php?id=x", "https://facebook.com/a/posts/1", "https://user@facebook.com/name"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                parse_profile(url)

    def test_strict_limit_and_deduplication(self):
        events = []
        summary = collect(demo_records(), 6, "demo", True, events.append)
        self.assertEqual(len(events), 6)
        self.assertEqual(summary["duplicates"], 1)
        self.assertEqual(summary["status"], "limit_reached")

    def test_people_pfbid_urls(self):
        slug = "C%E1%BB%99t-S%E1%BB%91ng-M%C6%B0u-Sinh"
        account, canonical = parse_profile("https://www.facebook.com/people/" + slug + "/pfbid0LGE2uuVUvUno8DGZpZYYyQ9ttemV3d26XkJUYSkueDcZW4z26B9vwT4QjVhjuM2el/?sk=friends")
        self.assertEqual(account, "pfbid0LGE2uuVUvUno8DGZpZYYyQ9ttemV3d26XkJUYSkueDcZW4z26B9vwT4QjVhjuM2el")
        self.assertIn("/people/C%E1%BB%99t-S%E1%BB%91ng", canonical)
        self.assertNotIn("sk=friends", canonical)
        numeric = parse_profile("https://www.facebook.com/people/Ivan-Ivanov/100086310357423/")[0]
        self.assertEqual(numeric, "100086310357423")

    def test_unknown_friend_links_are_preserved(self):
        record = normalize({"name": "Friend", "link": "https://www.facebook.com/people/Some-One/pfbid0AbCdEf123/"}, "playwright", False)
        self.assertTrue(record["url"].startswith("https://www.facebook.com/people/Some-One/pfbid0AbCdEf123"))
        other = normalize({"name": "Friend", "link": "https://www.facebook.com/some.new.route/"}, "playwright", False)
        self.assertTrue(other["url"])

    def test_missing_id_and_tracking_parameters(self):
        events = []
        rows = [{"name": "A", "link": "/example?ref=1"}, {"name": "A", "link": "https://m.facebook.com/example?ref=2", "id": "123"}, {"id": "123"}]
        summary = collect(rows, 10, "live", False, events.append)
        self.assertEqual(summary["unique_count"], 1)
        self.assertEqual(summary["duplicates"], 2)
        self.assertEqual(events[0]["record"]["activity"], "Chưa đủ dữ liệu")

    def test_empty_and_cancelled_are_not_success(self):
        self.assertEqual(collect([], 10, "live", False, lambda _: None)["status"], "no_data")
        self.assertEqual(collect(demo_records(), 10, "demo", True, lambda _: None, lambda: True)["status"], "cancelled")

    def test_raw_scan_guard(self):
        rows = ({"name": "Missing identity"} for _ in range(200))
        summary = collect(rows, 1, "live", False, lambda _: None)
        self.assertEqual(summary["status"], "scan_limit")
        self.assertEqual(summary["raw_count"], 100)

    def test_exports_unicode_metadata_and_formula_protection(self):
        record = normalize({"name": "=1+1", "link": "/example", "tagline": "Tiếng Việt"}, "demo", True)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "report.json"
            export_report(path, {"status": "cancelled", "is_demo": True}, [record])
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            self.assertEqual(data["records"][0]["tagline"], "Tiếng Việt")
            self.assertTrue(data["metadata"]["is_demo"])
            path = path.with_suffix(".csv")
            export_report(path, {"status": "cancelled"}, [record])
            with path.open(encoding="utf-8-sig", newline="") as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(rows[0]["name"], "'=1+1")
            self.assertEqual(rows[0]["run_status"], "cancelled")
            export_report(path, {"status": "no_data"}, [])
            self.assertIn("no_data", path.read_text(encoding="utf-8-sig"))

    def test_collector_normal_entry_point(self):
        result = subprocess.run([sys.executable, str(ROOT / "collector.py"), "--url", "https://www.facebook.com/demo.placeholder", "--limit", "7"], capture_output=True, text=True, encoding="utf-8", timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        events = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual(sum(event["type"] == "record" for event in events), 7)
        self.assertTrue(events[0]["metadata"]["is_demo"])
        self.assertEqual(events[-1]["summary"]["status"], "limit_reached")


if __name__ == "__main__":
    unittest.main()
