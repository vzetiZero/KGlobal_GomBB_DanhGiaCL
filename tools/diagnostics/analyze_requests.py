"""Phân tích các request ProfileCometAppCollectionNonSelfFriendsList."""
from __future__ import annotations

import json
import re
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / "docs"


def main() -> None:
    data = json.loads((DOCS / "graphql-requests.json").read_text(encoding="utf-8"))
    friends = [r for r in data if "NonSelfFriendsList" in r.get("friendly", "")]
    print("requests:", len(friends))
    for index, item in enumerate(friends):
        vars_text = item.get("variables_head", "")
        # Tìm cursor và count trong toàn bộ body (variables_head chỉ là 300 ký tự)
        print(f"\n--- {index} ---")
        print("friendly:", item["friendly"][:70])
        print("body_len:", item["body_len"])
        print("head:", vars_text[:260])
    # In đầy đủ body của request đầu
    full = (DOCS / "graphql-requests.json").read_text(encoding="utf-8")
    print("\n=== tìm cursor/count trong file ===")
    for pattern in (r'"count"\s*:\s*\d+', r'"cursor"\s*:\s*"[^"]{4,40}"',
                    r'"first"\s*:\s*\d+', r'"after"\s*:\s*"[^"]{4,40}"',
                    r'"scale"\s*:\s*\d+', r'"id"\s*:\s*"\d{6,}"'):
        found = re.findall(pattern, full)[:6]
        print(pattern, "->", found)


if __name__ == "__main__":
    main()
