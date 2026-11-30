"""Kiểm thử scoring và trích xuất tín hiệu FFI."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collectors.profile_signals import extract_signals, parse_count  # noqa: E402
from services import scoring  # noqa: E402

PROFILE_TEXT = """Ngân Hải
214 người bạn
Thêm bạn bè
Nhắn tin
Hà Nội
 ·
SPX Express
 ·
Đại học Kinh tế Quốc dân - NEU
Xem thêm
Tất cả
Giới thiệu
Bạn bè
Ảnh
Thông tin cá nhân
Sống ở Hà Nội
Công việc
SPX Express
Recruiter
Giáo dục
Đại học Kinh tế Quốc dân - NEU
Xem thêm học vấn
1 bạn chung
2 bạn chung
Bài viết"""

CREATOR_TEXT = """Sang Điểm Túi Xach
5,2K người theo dõi • 1,2K đang theo dõi
Nhắn tin
Thêm bạn bè
Tìm kiếm
Người sáng tạo nội dung số
Bạn bè
Xem tất cả bạn bè
5.262 người bạn
Bài viết"""

LOCKED_TEXT = """Trang cá nhân này đã bị khóa
Người dùng này đã khóa trang cá nhân của họ."""


class CountTests(unittest.TestCase):
    def test_vietnamese_decimal_comma(self):
        self.assertEqual(parse_count("4,5K"), 4500)
        self.assertEqual(parse_count("5,2K"), 5200)
        self.assertEqual(parse_count("214"), 214)

    def test_dot_thousands_and_decimal(self):
        self.assertEqual(parse_count("5.262"), 5262)
        self.assertEqual(parse_count("1,234"), 1234)
        self.assertEqual(parse_count("1.2K"), 1200)

    def test_invalid_returns_none(self):
        self.assertIsNone(parse_count("5,2N"))
        self.assertIsNone(parse_count(""))


class SignalTests(unittest.TestCase):
    def test_friends_and_sections(self):
        signals = extract_signals(PROFILE_TEXT)
        self.assertEqual(signals["friends_count"], 214)
        self.assertEqual(signals["mutual_friend_labels"], 2)
        self.assertIn("SPX Express", signals["work"])
        self.assertTrue(any("Kinh tế Quốc dân" in line for line in signals["education"]))
        self.assertFalse(signals["locked"])

    def test_followers_and_decimal(self):
        signals = extract_signals(CREATOR_TEXT)
        self.assertEqual(signals["followers_count"], 5200)
        self.assertEqual(signals["friends_count"], 5262)

    def test_locked_detection(self):
        signals = extract_signals(LOCKED_TEXT)
        self.assertTrue(signals["locked"])


class ScoringTests(unittest.TestCase):
    def test_missing_data_is_not_zero(self):
        record = {"id": "123456789", "display_name": "A", "profile_url": "https://www.facebook.com/x",
                  "applicable_fields": {"display_name", "profile_url"}}
        analysis = scoring.analyze(record, None, 70, {"friends_count": 100})
        self.assertIsNone(analysis.bf_score, "Thiếu dữ liệu nghiệp vụ thì BF phải là None")
        self.assertEqual(analysis.label, "INSUFFICIENT_DATA")

    def test_locked_profile_not_low_match(self):
        analysis = scoring.analyze(
            {"id": "1", "display_name": "A", "profile_url": "https://www.facebook.com/a",
             "business_description": "túi xách bán buôn"},
            {"keywords": ["túi"]}, 70, {"locked": True})
        self.assertEqual(analysis.label, "LOCKED_PROFILE")
        self.assertIn("khóa", analysis.reason.lower())

    def test_business_text_produces_score(self):
        record = {"id": "123456789", "display_name": "Shop", "profile_url": "https://www.facebook.com/shop",
                  "business_description": "bán buôn túi xách thời trang", "business_category": "Retail",
                  "applicable_fields": {"display_name", "profile_url", "business_description", "business_category"}}
        analysis = scoring.analyze(record, {"keywords": ["túi xách"], "categories": ["retail"]}, 70,
                                   {"followers_count": 20000, "friends_count": 500, "mutual_friend_labels": 3})
        self.assertIsNotNone(analysis.bf_score)
        self.assertGreater(analysis.bf_score, 40)
        self.assertIsNotNone(analysis.dq_score)

    def test_high_reach_alone_does_not_create_fit(self):
        record = {"id": "123456789", "display_name": "KOL", "profile_url": "https://www.facebook.com/kol",
                  "business_description": "", "applicable_fields": {"display_name", "profile_url"}}
        analysis = scoring.analyze(record, {"keywords": ["túi"]}, 70,
                                   {"followers_count": 500_000, "friends_count": 5000, "mutual_friend_labels": 10})
        self.assertIsNone(analysis.bf_score)
        self.assertEqual(analysis.signals["reach_score"], 100)

    def test_weights_and_coverage_math(self):
        score, coverage = scoring.weighted({"a": 100, "b": None}, {"a": 0.5, "b": 0.5})
        self.assertEqual(score, 100.0)
        self.assertEqual(coverage, 50.0)

    def test_low_coverage_is_insufficient(self):
        label, reason = scoring.classify(80, 90, 30, None)
        self.assertEqual(label, "INSUFFICIENT_DATA")
        self.assertIn("30", reason)


if __name__ == "__main__":
    unittest.main()
