from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from graphql_friends import extract_friends
from core import normalize

PAYLOAD = {
    "data": {
        "node": {
            "__typename": "User",
            "name": "Friend One",
            "id": "100086310357423",
            "url": "https://www.facebook.com/people/Friend-One/100086310357423/",
            "profile_picture_depth_1": {"uri": "https://scontent.example/friend1.jpg"},
        }
    },
    "extensions": {
        "is_final": True,
        "edges": [
            {"node": {"__typename": "Friendship", "name": "Friend Two", "id": "61594641522088", "profile_url": "https://www.facebook.com/friend.two"}},
            {"node": {"__typename": "User", "name": "Friend Two", "id": "61594641522088", "profile_url": "https://www.facebook.com/friend.two"}},
            {"node": {"__typename": "User", "name": "Trang chủ", "url": "https://www.facebook.com/", "id": "1"}},
        ],
    },
}


class GraphQLFriendTests(unittest.TestCase):
    def test_extracts_nested_nodes_and_deduplicates(self):
        friends = extract_friends(PAYLOAD)
        self.assertEqual(len(friends), 2, friends)
        self.assertEqual(friends[0]["name"], "Friend One")
        self.assertEqual(friends[1]["name"], "Friend Two")

    def test_rejects_unrelated_named_nodes(self):
        payload = {"data": {"name": "Privacy", "url": "https://www.facebook.com/friends/", "id": "123"}}
        self.assertEqual(extract_friends(payload), [])

    def test_deep_nesting_and_missing_typename(self):
        payload = {"actions": [{"html": [{"user": {"name": "Deep", "id": "1000000001"}}]}]}
        self.assertEqual(len(extract_friends(payload)), 1)

    def test_payload_maps_into_core_record(self):
        record = normalize(extract_friends(PAYLOAD)[0], "playwright", False)
        self.assertEqual(record["id"], "100086310357423")
        self.assertTrue(record["url"].startswith("https://www.facebook.com/people/Friend-One"))
        self.assertGreaterEqual(record["coverage_score"], 60)


if __name__ == "__main__":
    unittest.main()
