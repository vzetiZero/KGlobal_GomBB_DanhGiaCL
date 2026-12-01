"""Kiểm thử collector: đọc tổng số bạn bè, trích payload, chuẩn hoá URL."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collectors.friends_collector import (  # noqa: E402
    END_GRACE_ROUNDS, friend_records, friends_list_hidden, friends_page_info, idle_stop_reason,
    is_friends_list_query,
    normalize_profile_url, parse_friend_total,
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


class PageInfoTests(unittest.TestCase):
    def test_reads_page_info_from_page_items(self):
        info = friends_page_info(TIMELINE_PAYLOAD)
        self.assertEqual(info, {"has_next_page": True, "end_cursor": "abc"})

    def test_last_page_reports_no_next(self):
        payload = {"data": {"pageItems": {"page_info": {"has_next_page": False, "end_cursor": None},
                                          "edges": []}}}
        self.assertEqual(friends_page_info(payload), {"has_next_page": False, "end_cursor": ""})

    def test_ignores_page_info_without_list(self):
        payload = {"data": {"page_info": {"has_next_page": True}}}
        self.assertIsNone(friends_page_info(payload))

    def test_no_page_info(self):
        self.assertIsNone(friends_page_info(USER_PAYLOAD))


class HiddenFriendsTests(unittest.TestCase):
    def test_hidden_when_only_follow_tabs(self):
        text = "Tất cả\nGiới thiệu\nBạn bè\nNgười theo dõi\nĐang theo dõi\nChưa có người theo dõi nào"
        self.assertTrue(friends_list_hidden(text, None))

    def test_visible_when_all_friends_tab(self):
        text = "Bạn bè\nTất cả bạn bè\nNgười theo dõi\nĐang theo dõi"
        self.assertFalse(friends_list_hidden(text, None))

    def test_header_total_does_not_prove_visible(self):
        # Ca thực tế: đầu trang ghi "61 người bạn" nhưng tab Bạn bè chỉ có Đang theo dõi.
        text = "Cột Sống Mưu Sinh\n61 người bạn\nBạn bè\nĐang theo dõi\nViệc Làm Bốc Xếp"
        self.assertTrue(friends_list_hidden(text, 61))

    def test_visible_with_total_and_all_friends(self):
        self.assertFalse(friends_list_hidden("61 người bạn\nTất cả bạn bè\nĐang theo dõi", 61))

    def test_no_friends_to_show(self):
        self.assertTrue(friends_list_hidden("Bạn bè\nKhông có bạn bè để hiển thị", 61))

    def test_english_ui(self):
        self.assertTrue(friends_list_hidden("Friends\nFollowers\nFollowing", None))
        self.assertFalse(friends_list_hidden("Friends\nAll friends\nFollowers\nFollowing", None))


class IdleStopTests(unittest.TestCase):
    def test_end_of_list_stops_fast(self):
        self.assertIsNone(idle_stop_reason(END_GRACE_ROUNDS - 1, 45, False))
        self.assertEqual(idle_stop_reason(END_GRACE_ROUNDS, 45, False), "end_of_list")

    def test_unknown_uses_idle_rounds(self):
        self.assertIsNone(idle_stop_reason(44, 45, None))
        self.assertEqual(idle_stop_reason(45, 45, None), "exhausted")

    def test_has_next_page_waits_longer_but_terminates(self):
        self.assertIsNone(idle_stop_reason(45, 45, True))
        self.assertIsNone(idle_stop_reason(89, 45, True))
        self.assertEqual(idle_stop_reason(90, 45, True), "stalled")

    def test_small_idle_rounds_grace(self):
        self.assertEqual(idle_stop_reason(3, 3, False), "end_of_list")

    def test_never_fast_stop_when_short_of_displayed_total(self):
        # Tái hiện lỗi thực tế: trang hiển thị 61, mới có 3, payload phụ báo hết.
        self.assertIsNone(idle_stop_reason(9, 45, False, found=3, target=61))
        self.assertIsNone(idle_stop_reason(44, 45, False, found=3, target=61))
        self.assertEqual(idle_stop_reason(45, 45, False, found=3, target=61), "exhausted")

    def test_fast_stop_when_target_reached_or_unknown(self):
        self.assertEqual(idle_stop_reason(8, 45, False, found=61, target=61), "end_of_list")
        self.assertEqual(idle_stop_reason(8, 45, False, found=5, target=None), "end_of_list")


class DevtoolsArgsTests(unittest.TestCase):
    def test_port_from_env(self):
        import os
        from unittest import mock

        from collectors.friends_collector import devtools_launch_args

        with mock.patch.dict(os.environ, {"FFI_DEVTOOLS_PORT": "9222"}):
            self.assertEqual(devtools_launch_args(), ["--remote-debugging-port=9222"])
        with mock.patch.dict(os.environ, {"FFI_DEVTOOLS_PORT": ""}):
            self.assertEqual(devtools_launch_args(), [])
        with mock.patch.dict(os.environ, {"FFI_DEVTOOLS_PORT": "abc"}):
            self.assertEqual(devtools_launch_args(), [])


class FriendlyNameTests(unittest.TestCase):
    def test_friends_list_query(self):
        self.assertTrue(is_friends_list_query(
            "ProfileCometAppCollectionNonSelfFriendsListRendererPaginationQuery"))
        self.assertFalse(is_friends_list_query("ProfileCometTopAppSectionQuery"))
        self.assertFalse(is_friends_list_query(""))


if __name__ == "__main__":
    unittest.main()
