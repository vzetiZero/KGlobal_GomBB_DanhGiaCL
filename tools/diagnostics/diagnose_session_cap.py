"""Kiểm chứng giả thuyết: Facebook giới hạn phân trang theo phiên.

Mỗi lượt dùng context MỚI (không dùng lại phiên cũ) để xem có lấy thêm được
không. Nếu lượt mới vẫn dừng ~460 thì đó là giới hạn phía Facebook.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collectors import chrome_profile  # noqa: E402
from collectors.friends_collector import (  # noqa: E402
    COUNT_CARDS, SCROLL_ALL, SCROLL_END, _json_documents, friend_records,
    parse_friend_total,
)

URL = "https://www.facebook.com/ds.phong.837723?sk=friends"


def main() -> int:
    state = chrome_profile.storage_state(Path(sys.argv[1]))
    headless = len(sys.argv) > 2 and sys.argv[2].lower() in {"1", "true"}
    from playwright.sync_api import sync_playwright

    passes = []
    union: dict[str, dict] = {}

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=headless)
        for pass_no in (1, 2, 3):
            # Context mới hoàn toàn = phiên mới, không tái dùng cookie state cũ
            context = browser.new_context(storage_state=state, viewport={"width": 1400, "height": 950})
            page = context.new_page()
            found: dict[str, dict] = {}
            counter = {"responses": 0}

            def on_response(response, found=found, counter=counter):
                if "/api/graphql" not in response.url:
                    return
                counter["responses"] += 1
                try:
                    body = response.text()
                except Exception:
                    return
                for document in _json_documents(body):
                    for item in friend_records(document):
                        found.setdefault(item["id"], item)

            page.on("response", on_response)
            page.goto(URL, wait_until="domcontentloaded", timeout=90000)
            page.wait_for_timeout(5000)
            total = parse_friend_total(page.evaluate(COUNT_CARDS).get("text", ""))
            page.mouse.move(760, 540)
            idle = 0
            step = 0
            for step in range(300):
                before = len(found)
                page.evaluate(SCROLL_ALL, 1600)
                page.mouse.wheel(0, 1600)
                page.wait_for_timeout(700)
                if step % 3 == 2:
                    page.evaluate(SCROLL_END)
                    page.wait_for_timeout(350)
                idle = 0 if len(found) > before else idle + 1
                if idle >= 35:
                    break
            added = 0
            for key, value in found.items():
                if key not in union:
                    union[key] = value
                    added += 1
            passes.append({"pass": pass_no, "total_displayed": total, "found": len(found),
                           "new_in_union": added, "union": len(union),
                           "responses": counter["responses"], "rounds": step + 1})
            print(json.dumps(passes[-1], ensure_ascii=False), flush=True)
            context.close()
        browser.close()

    report = {"passes": passes, "union_unique": len(union)}
    (ROOT / "docs" / "diagnose-session-cap.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"union_unique": len(union)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
