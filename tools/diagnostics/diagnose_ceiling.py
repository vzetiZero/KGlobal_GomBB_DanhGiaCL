"""Kiểm tra trần dữ liệu: cuộn lâu, luân phiên wheel + scrollTop, ghi số hiển thị trên trang."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collectors import chrome_profile  # noqa: E402
from collectors.friends_collector import _json_documents, friend_records, normalize_profile_url  # noqa: E402

COUNT_TEXT = """() => {
  const text = document.body.innerText || '';
  return text.split('\\n').filter(l => /bạn bè|friends/i.test(l)).slice(0, 8);
}"""


def main() -> int:
    copy = Path(sys.argv[1])
    target = normalize_profile_url(sys.argv[2])
    headless = len(sys.argv) > 3 and sys.argv[3].lower() in {"1", "true", "headless"}
    rounds = int(sys.argv[4]) if len(sys.argv) > 4 else 150
    url = target + ("&" if "?" in target else "?") + "sk=friends"
    state = chrome_profile.storage_state(copy)

    from playwright.sync_api import sync_playwright

    found: dict[str, dict] = {}
    responses = {"count": 0, "empty": 0}

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=headless)
        context = browser.new_context(storage_state=state, viewport={"width": 1400, "height": 900})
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
            if not added:
                responses["empty"] += 1

        page.on("response", on_response)
        page.goto(url, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(4000)
        labels = page.evaluate(COUNT_TEXT)
        print("page labels:", labels)
        print("after load:", len(found))

        page.mouse.move(760, 520)
        idle = 0
        marks = []
        for step in range(rounds):
            page.mouse.wheel(0, 1500)
            page.wait_for_timeout(900)
            if step % 3 == 2:
                page.evaluate("""() => {
                    const el = [...document.querySelectorAll('div')]
                      .filter(d => /(auto|scroll)/.test(getComputedStyle(d).overflowY))
                      .sort((a,b) => (b.scrollHeight-b.clientHeight) - (a.scrollHeight-a.clientHeight))[0];
                    if (el) el.scrollTop = el.scrollHeight;
                    else window.scrollTo(0, document.body.scrollHeight);
                }""")
            before = len(found)
            if step % 10 == 9:
                marks.append({"step": step + 1, "total": len(found), "responses": responses["count"]})
                print("step", step + 1, "total", len(found), "resp", responses["count"])
            idle = idle + 1 if len(found) == before else 0
            if idle >= 40:
                print("stopped: idle", idle)
                break

        labels_end = page.evaluate(COUNT_TEXT)
        title = page.title()
        context.close()
        browser.close()

    report = {"url": url, "title": title, "unique_found": len(found),
              "graphql_responses": responses["count"], "empty_responses": responses["empty"],
              "labels_start": labels, "labels_end": labels_end, "marks": marks}
    out = ROOT / "docs" / "diagnose-ceiling.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("unique_found", "graphql_responses", "labels_end")},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
