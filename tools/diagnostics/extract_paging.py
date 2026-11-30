"""Trích xuất doc_id, variables và cursor từ request phân trang bạn bè."""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse

DOCS = Path(__file__).resolve().parents[1] / "docs"


def main() -> None:
    data = json.loads((DOCS / "graphql-requests.json").read_text(encoding="utf-8"))
    friends = [r for r in data if "NonSelfFriendsList" in r.get("friendly", "")]
    print("total friend requests:", len(friends))
    if not friends:
        return
    unique_bodies = {}
    for item in friends:
        body = item.get("raw_body", "")
        key = re.sub(r"__req=\w+", "", body)
        unique_bodies.setdefault(key, []).append(item)

    print("distinct bodies:", len(unique_bodies))
    for index, (body, items) in enumerate(list(unique_bodies.items())[:4]):
        print(f"\n===== body {index} · {len(items)} lần =====")
        print("len:", len(body))
        print(body[:2500])
        print("--- cursor/count trong body ---")
        for pattern in (r'"cursor":"[^"]{4,60}"', r'"count":\d+', r'"after":"[^"]{4,60}"',
                        r'"first":\d+', r'"id":"\d{6,}"', r'"doc_id":"?\d+'):
            print(" ", pattern, "->", re.findall(pattern, body)[:4])


if __name__ == "__main__":
    main()
