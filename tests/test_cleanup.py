"""Kiểm thử làm sạch dữ liệu hồ sơ thu được từ trang Facebook thật."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collectors.profile_signals import extract_signals  # noqa: E402


class CleanupTests(unittest.TestCase):
    def test_headline_not_repeat_name(self):
        text = "Ngôn Đan\nNgôn Đan\n5,1K người theo dõi\nNhắn tin\nThêm bạn bè\nBài viết"
        self.assertEqual(extract_signals(text)["headline"], "")

    def test_work_stops_at_education_label(self):
        text = ("Khoi Nguyen\nCông việc\nSliner Consulting\nBusiness Development Associate\n"
                "Giáo dục\nĐại học Quốc gia\nSống ở Hà Nội")
        signals = extract_signals(text)
        self.assertIn("Sliner Consulting", signals["work"])
        self.assertNotIn("Giáo dục", signals["work"])
        self.assertTrue(any("Quốc gia" in item for item in signals["education"]))

    def test_date_range_not_used_as_work(self):
        text = ("Zameer\nKhairpur Nathan Shah, Sindh, Pakistan\n"
                "27 tháng 4, 2022 - Hiện tại\n4 năm, 7 tháng\nBài viết")
        signals = extract_signals(text)
        self.assertFalse(any("2022" in item for item in signals["work"]))
        self.assertFalse(any("4 năm" in item for item in signals["work"]))

    def test_locked_still_detected_with_vietnamese_text(self):
        signals = extract_signals("Người dùng này đã khóa trang cá nhân của họ.")
        self.assertTrue(signals["locked"])


class RegressionTests(unittest.TestCase):
    def test_real_page_shape(self):
        text = ("Sang Điểm Túi Xach\n5,2K người theo dõi • 1,2K đang theo dõi\n"
                "Nhắn tin\nThêm bạn bè\nNgười sáng tạo nội dung số\nBài viết\n5.262 người bạn")
        signals = extract_signals(text)
        self.assertEqual(signals["followers_count"], 5200)
        self.assertEqual(signals["friends_count"], 5262)
        self.assertEqual(signals["headline"], "Người sáng tạo nội dung số")


if __name__ == "__main__":
    unittest.main()
