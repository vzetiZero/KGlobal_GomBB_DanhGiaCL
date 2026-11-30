"""Kiểm thử trích xuất headline và các trường hợp biên của tín hiệu hồ sơ."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collectors.profile_signals import extract_signals, parse_count  # noqa: E402
from services import scoring  # noqa: E402

BUSINESS = """Sang Điểm Túi Xach
5,2K người theo dõi • 1,2K đang theo dõi
Nhắn tin
Thêm bạn bè
Tìm kiếm
Người sáng tạo nội dung số
Xem thêm
Tất cả
Giới thiệu
Reels
Ảnh
Bạn bè
Xem thêm
Bạn bè
Xem tất cả bạn bè
5.262 người bạn
Bài viết"""

PERSONAL = """Ngân Hải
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
Bạn bè"""


class HeadlineTests(unittest.TestCase):
    def test_business_headline_captured(self):
        signals = extract_signals(BUSINESS)
        self.assertIn("sáng tạo nội dung", signals["headline"].lower())

    def test_personal_city_is_not_headline_noise(self):
        signals = extract_signals(PERSONAL)
        self.assertEqual(signals["friends_count"], 214)
        self.assertNotIn(signals["headline"].lower(), {"thêm bạn bè", "bạn bè", "nhắn tin"})

    def test_thousands_separator_not_read_as_friends(self):
        # "5.262 người bạn" phải là 5262, không phải 5.
        self.assertEqual(parse_count("5.262"), 5262)

    def test_filter_label_not_counted(self):
        signals = extract_signals("Bộ lọc\n1,2K người theo dõi\nBài viết")
        self.assertEqual(signals["followers_count"], 1200)


class ClassifyTests(unittest.TestCase):
    def test_business_profile_can_reach_match(self):
        record = {"id": "100065888073670", "display_name": "Sang Điểm Túi Xach",
                  "profile_url": "https://www.facebook.com/profile.php?id=100065888073670",
                  "business_description": "Người sáng tạo nội dung số · bán buôn túi xách thời trang",
                  "business_category": "Người sáng tạo nội dung số",
                  "applicable_fields": {"display_name", "profile_url", "business_description", "business_category"}}
        signals = {"followers_count": 5200, "friends_count": 5262, "mutual_friend_labels": 2}
        analysis = scoring.analyze(record, {"keywords": ["túi xách", "bán buôn"], "categories": ["retail"]}, 70, signals)
        self.assertIsNotNone(analysis.bf_score)
        self.assertIn(analysis.label, {"STRONG_MATCH", "POTENTIAL_MATCH", "LOW_EVIDENCE", "NEEDS_MORE_DATA"})
        self.assertNotEqual(analysis.label, "INSUFFICIENT_DATA")

    def test_locked_never_scored_as_match(self):
        record = {"id": "1", "display_name": "Khóa", "profile_url": "https://www.facebook.com/x",
                  "business_description": "bán buôn túi xách", "applicable_fields": {"display_name"}}
        analysis = scoring.analyze(record, {"keywords": ["túi"]}, 70, {"locked": True, "friends_count": 10})
        self.assertEqual(analysis.label, "LOCKED_PROFILE")
        self.assertIn("không đủ cơ sở", analysis.reason.lower())


if __name__ == "__main__":
    unittest.main()
