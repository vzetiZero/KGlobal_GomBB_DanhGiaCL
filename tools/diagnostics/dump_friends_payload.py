"""Lưu và phân tích payload nhỏ (mỗi phản hồi ~7 hồ sơ) của danh sách bạn bè."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collectors import chrome_profile  # noqa: E402

OUT = ROOT / "docs"


def main() -> int:
    state = chrome_profile.storage_state(Path(sys.argv[1]))
    from playwright.sync_api import sync_playwright

    saved = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=False)
        context = browser.new_context(storage_state=state, viewport={"width": 1400, "height": 900})
        page = context.new_page()

        def on_response(response):
            if "/api/graphql" not in response.url:
                return
            try:
                body = response.text()
            except Exception:
                return
            if "friendship_status" not in body:
                return
            if len(saved) < 3:
                saved.append(body)

        page.on("response", on_response)
        page.goto("https://www.facebook.com/ds.phong.837723/friends_all",
                  wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(4000)
        page.mouse.move(760, 520)
        for _ in range(6):
            page.mouse.wheel(0, 1500)
            page.wait_for_timeout(1000)
        context.close()
        browser.close()

    for index, body in enumerate(saved):
        path = OUT / f"friends-payload-{index}.json"
        path.write_text(body, encoding="utf-8")
        print("saved", path, len(body))

    if saved:
        body = saved[0]
        print("\n--- markers ---")
        for marker in ("has_next_page", "end_cursor", "page_info", "friendship_status",
                       "__typename", "profile_url", "url"):
            print(f"  {marker}: {body.count(marker)}")
        text = body
        for prefix in ("for (;;);", "for(;;);"):
            if text.startswith(prefix):
                text = text[len(prefix):]
        data = json.JSONDecoder().raw_decode(text)[0]

        def find(node, path="", depth=0):
            if depth > 40:
                return
            if isinstance(node, dict):
                if "page_info" in node:
                    print("\nPAGE_INFO:", path)
                    print(json.dumps(node, ensure_ascii=False)[:600])
                if node.get("name") and isinstance(node.get("id"), str):
                    print("\nFRIEND NODE:", path)
                    print(json.dumps(node, ensure_ascii=False)[:500])
                    return
                for key, value in node.items():
                    find(value, f"{path}/{key}", depth + 1)
            elif isinstance(node, list):
                for i, value in enumerate(node):
                    find(value, f"{path}[{i}]", depth + 1)

        find(data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
