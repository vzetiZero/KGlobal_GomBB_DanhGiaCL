"""Phân tích payload GraphQL: tìm cấu trúc danh sách bạn bè và phân trang."""
from __future__ import annotations

import json
import re
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / "docs"


def load(path: Path):
    text = path.read_text(encoding="utf-8")
    for prefix in ("for (;;);", "for(;;);"):
        if text.startswith(prefix):
            text = text[len(prefix):]
    return json.JSONDecoder().raw_decode(text)[0]


def main() -> None:
    for name in ("payload-0.json", "payload-1.json"):
        path = DOCS / name
        if not path.is_file():
            continue
        data = load(path)
        print(f"===== {name} ({path.stat().st_size} bytes) =====")
        text = path.read_text(encoding="utf-8")
        for marker in ("has_next_page", "end_cursor", "page_info", "friends", "FriendList",
                       "friendship_status", "profile_picture", "url"):
            print(f"  {marker}: {text.count(marker)}")
        # In các khoá ở cấp cao
        if isinstance(data, dict):
            print("  top keys:", list(data.keys())[:10])
            ext = data.get("extensions") or {}
            print("  extensions keys:", list(ext.keys())[:10])
            if "is_final" in ext:
                print("  is_final:", ext["is_final"])
        # Tìm node có phân trang
        def find_page_info(node, path="", depth=0):
            if depth > 40:
                return
            if isinstance(node, dict):
                if "page_info" in node or "has_next_page" in node:
                    print("  PAGE_INFO at", path[:80], "->",
                          json.dumps({k: v for k, v in node.items() if k in
                                      ("page_info", "has_next_page", "end_cursor")},
                                     ensure_ascii=False)[:200])
                for key, value in node.items():
                    find_page_info(value, f"{path}/{key}", depth + 1)
            elif isinstance(node, list) and node:
                find_page_info(node[0], f"{path}[0]", depth + 1)

        find_page_info(data)
        # Đếm node name+id
        ids = set()
        def walk(node):
            if isinstance(node, dict):
                if isinstance(node.get("id"), str) and re.fullmatch(r"\d{6,}", node["id"]) and node.get("name"):
                    ids.add(node["id"])
                for value in node.values():
                    walk(value)
            elif isinstance(node, list):
                for value in node:
                    walk(value)
        walk(data)
        print("  unique id+name nodes:", len(ids))
        print()


if __name__ == "__main__":
    main()
