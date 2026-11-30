"""In cấu trúc đầy đủ của một payload TimelineAppCollection (không in URL ảnh)."""
from __future__ import annotations

import json
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / "docs"


def strip_uri(node):
    if isinstance(node, dict):
        return {k: ("<uri>" if k in ("uri", "image_v2") and isinstance(v, (str, dict)) else strip_uri(v))
                for k, v in node.items()}
    if isinstance(node, list):
        return [strip_uri(x) for x in node]
    if isinstance(node, str) and node.startswith("https://scontent"):
        return "<scontent>"
    return node


def main() -> None:
    path = DOCS / "friends-payload-2.json"
    text = path.read_text(encoding="utf-8")
    for prefix in ("for (;;);", "for(;;);"):
        if text.startswith(prefix):
            text = text[len(prefix):]
    data = json.JSONDecoder().raw_decode(text)[0]
    node = data["data"]["node"]
    print("node keys:", list(node.keys()))
    print("typename:", node.get("__typename"))
    items = node.get("pageItems", {})
    print("pageItems keys:", list(items.keys()))
    print("page_info:", json.dumps(items.get("page_info"), ensure_ascii=False)[:400])
    edges = items.get("edges", [])
    print("edges:", len(edges))
    if edges:
        print("\n--- EDGE 0 ---")
        print(json.dumps(strip_uri(edges[0]), ensure_ascii=False, indent=1)[:2000])


if __name__ == "__main__":
    main()
