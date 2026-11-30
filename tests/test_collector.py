"""Kiểm thử collector: đọc tổng số bạn bè, trích payload, chuẩn hoá URL."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collectors.friends_collector import (  # noqa: E402
    friend_records, normalize_profile_url, parse_friend_total,
)


class TotalTests(unittest.TestCase):
    def test_vietnamese_total(self):
        self.assertEqual(parse_friend_total("606 người bạn"), 606)
        self.assertEqual(parse_friend_total("Xem tất cả bạn bè\n1.250 người bạn"), 1250)

    def test_abbreviated_total(self):
        self.assertEqual(parse_friend_total("5,2K người theo dõi • 5.262 người bạn"), 5262)
        self.assertEqual(parse_friend_total("4,5K friends"), 4500)
        self.assertEqual(parse_friend_total("12K friends"), 12000)

    def test_no_match(self):
        self.assertIsNone(parse_friend_total("Thêm bạn bè"))
        self.assertIsNone(parse_friend_total(""))


class UrlTests(unittest.TestCase):
    def test_strips_friends_suffix(self):
        self.assertEqual(normalize_profile_url("https://www.facebook.com/ds.phong.837723/friends_all"),
                         "https://www.facebook.com/ds.phong.837723")
        self.assertEqual(normalize_profile_url("https://www.facebook.com/ds.phong.837723/friends"),
                         "https://www.facebook.com/ds.phong.837723")

    def test_keeps_profile_php_id(self):
        self.assertEqual(normalize_profile_url("https://www.facebook.com/profile.php?id=61594641522088"),
                         "https://www.facebook.com/profile.php?id=61594641522088")

    def test_numeric_id(self):
        self.assertEqual(normalize_profile_url("61594641522088"),
                         "https://www.facebook.com/profile.php?id=61594641522088")


TIMELINE_PAYLOAD = {
    "data": {"node": {"__typename": "TimelineAppCollection", "pageItems": {
        "page_info": {"end_cursor": "abc", "has_next_page": True},
        "edges": [
            {"node": {
                "id": "YXBwX2l0ZW06MQ==",
                "title": {"text": "Trâm Apple"},
                "url": "https://www.facebook.com/bichtram.dang.39",
                "image_v2": {"uri": "https://scontent.example/a.jpg"},
                "actions_renderer": {"action": {"profile_owner": {
                    "friendship_status": "CAN_REQUEST", "id": "100000703197720",
                    "name": "Trâm Apple"}}},
            }},
        ]}}},
}

USER_PAYLOAD = {"data": {"user": {"__typename": "User", "id": "61595409570605",
                                  "name": "Ngân Hải", "friendship_status": "FRIENDS"}}}


class PayloadTests(unittest.TestCase):
    def test_timeline_collection_item(self):
        records = friend_records(TIMELINE_PAYLOAD)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["id"], "100000703197720")
        self.assertEqual(records[0]["name"], "Trâm Apple")
        self.assertEqual(records[0]["link"], "https://www.facebook.com/bichtram.dang.39")
        self.assertTrue(records[0]["profile_picture"].startswith("https://"))

    def test_user_node(self):
        records = friend_records(USER_PAYLOAD)
        self.assertEqual(records[0]["id"], "61595409570605")
        self.assertIn("61595409570605", records[0]["link"])

    def test_deduplicates_and_merges_link(self):
        payload = {"a": {"id": "123456789", "name": "A", "__typename": "User"},
                   "b": {"id": "123456789", "name": "A", "url": "https://www.facebook.com/a",
                         "__typename": "User"}}
        records = friend_records(payload)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["link"], "https://www.facebook.com/a")

    def test_ignores_non_profile_nodes(self):
        payload = {"node": {"id": "999", "name": "Không phải người", "__typename": "Page"}}
        # Page vẫn có thể là người dùng tương tác, nhưng id 3 chữ số bị loại.
        self.assertEqual(friend_records(payload), [])


if __name__ == "__main__":
    unittest.main()
