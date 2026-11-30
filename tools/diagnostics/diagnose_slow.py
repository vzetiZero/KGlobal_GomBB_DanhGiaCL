"""Kiểm chứng: cuộn chậm hơn có vượt được giới hạn 459 không?

Nếu Facebook ngừng trả do tải quá nhanh, cuộn chậm + chờ lâu hơn sẽ vượt.
Nếu vẫn đúng 459 thì là giới hạn dữ liệu phía Facebook.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collectors import chrome_profile  # noqa: E402
from collectors.friends_collector import (  # noqa: E402
    COUNT_CARDS, _json_documents, friend_records, parse_friend_total,
)

URL = "https://www.facebook.com/ds.phong.837723?sk=friends"


def main() -> int:
    state = chrome_profile.storage_state(Path(sys.argv[1]))
    from playwright.sync_api import sync_playwright

    found: dict[str, dict] = {}
    responses = {"count": 0}
    empty_streak = {"value": 0, "max": 0}

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=False)
        context = browser.new_context(storage_state=state,
                                      viewport={"width": 1400, "height": 950})
        page = context.new_page()

        def on_response(response):
            if "/api/graphql" not in response.url:
                return
            responses["count"] += 1
            try:
                body = response.text()
            except Exception:
                return
            added = 0
            for document in _json_documents(body):
                for item in friend_records(document):
                    if item["id"] not in found:
                        found[item["id"]] = item
                        added += 1
            if added:
                empty_streak["value"] = 0
            else:
                empty_streak["value"] += 1
                empty_streak["max"] = max(empty_streak["max"], empty_streak["value"])

        page.on("response", on_response)
        page.goto(URL, wait_until="domcontentloaded", timeout=90000)
        page.wait_for_timeout(6000)
        total = parse_friend_total(page.evaluate(COUNT_CARDS).get("text", ""))
        print("displayed:", total, "| after load:", len(found), flush=True)

        # Dùng phím PageDown trên vùng danh sách, chờ lâu (chậm hơn nhiều).
        page.mouse.move(760, 540)
        page.wait_for_timeout(1000)
        started = time.monotonic()
        idle = 0
        step = 0
        for step in range(220):
            before = len(found)
            page.keyboard.press("PageDown")
            page.wait_for_timeout(1600)  # chậm: 1.6s mỗi lần
            if step % 5 == 4:
                page.wait_for_timeout(1200)  # nghỉ thêm mỗi 5 lần
            idle = 0 if len(found) > before else idle + 1
            if step % 10 == 9:
                print(f"  step {step + 1}: {len(found)}/{total} "
                      f"({time.monotonic() - started:.0f}s, resp {responses['count']})", flush=True)
            if idle >= 45:
                print(f"  dừng: {idle} lần không tăng", flush=True)
                break

        title = page.title()
        context.close()
        browser.close()

    report = {"displayed_total": total, "found": len(found),
              "max_consecutive_empty_payloads": empty_streak["max"],
              "responses": responses["count"], "rounds": step + 1,
              "elapsed_seconds": round(time.monotonic() - started, 1), "title": title}
    (ROOT / "docs" / "diagnose-slow.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
