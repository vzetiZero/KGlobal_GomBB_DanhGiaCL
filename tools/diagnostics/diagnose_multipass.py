"""Kiểm chứng: 145 hồ sơ thiếu có tải được bằng cách cuộn lại từ đầu không?

So sánh 2 lượt trên cùng phiên: lượt 1 cuộn xuống, lượt 2 reload rồi cuộn lại.
Nếu hợp của hai lượt lớn hơn nhiều lượt 1 thì thiếu là do Facebook tải không đều.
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
    normalize_profile_url, parse_friend_total,
)

URL = "https://www.facebook.com/ds.phong.837723"


def run_pass(page, url: str, rounds: int, found: dict) -> dict:
    counter = {"responses": 0}

    def on_response(response):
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
    page.goto(url, wait_until="domcontentloaded", timeout=90000)
    page.wait_for_timeout(4500)
    text = page.evaluate(COUNT_CARDS).get("text", "")
    total = parse_friend_total(text)
    page.mouse.move(760, 540)
    idle = 0
    for step in range(rounds):
        before = len(found)
        page.evaluate(SCROLL_ALL, 1500)
        page.mouse.wheel(0, 1500)
        page.wait_for_timeout(600)
        if step % 3 == 2:
            page.evaluate(SCROLL_END)
            page.wait_for_timeout(400)
        idle = 0 if len(found) > before else idle + 1
        if idle >= 40:
            break
    page.remove_listener("response", on_response)
    return {"total": total, "found": len(found), "responses": counter["responses"],
            "rounds": step + 1, "idle": idle}


def main() -> int:
    state = chrome_profile.storage_state(Path(sys.argv[1]))
    headless = len(sys.argv) > 2 and sys.argv[2].lower() in {"1", "true"}
    url = normalize_profile_url(URL) + "?sk=friends"

    from playwright.sync_api import sync_playwright

    passes = []
    found: dict[str, dict] = {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=headless)
        context = browser.new_context(storage_state=state, viewport={"width": 1400, "height": 950})
        page = context.new_page()
        context.set_default_timeout(60000)

        # Lượt 1: cuộn xuống bình thường
        first = run_pass(page, url, 200, found)
        passes.append({**first, "pass": 1, "cumulative": len(found)})
        print("pass 1:", passes[-1], flush=True)

        # Lượt 2: nhảy về đầu rồi cuộn lại, có thể lộ thêm mục
        page.evaluate("() => { for (const el of [document.scrollingElement, ...document.querySelectorAll('div')]) { if (el) el.scrollTop = 0; } }")
        page.wait_for_timeout(1500)
        second = run_pass(page, url, 200, found)
        passes.append({**second, "pass": 2, "cumulative": len(found)})
        print("pass 2:", passes[-1], flush=True)

        context.close()
        browser.close()

    report = {"passes": passes, "union_unique": len(found)}
    out = ROOT / "docs" / "diagnose-multipass.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
