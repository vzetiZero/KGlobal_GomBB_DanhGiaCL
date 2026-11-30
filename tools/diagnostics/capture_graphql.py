"""Bắt toàn bộ request GraphQL liên quan bạn bè để tìm cơ chế phân trang.

In doc_id, friendly_name, variables (rút gọn) và cursor của từng request.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
import sys
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
URL = "https://www.facebook.com/ds.phong.837723?sk=friends"


def summarize(request) -> dict:
    body = ""
    try:
        body = request.post_data or ""
    except Exception:
        pass
    query = parse_qs(urlparse(request.url).query)
    friendly = (query.get("fb_api_req_friendly_name") or [request.headers.get("x-fb-friendly-name", "")])[0]
    doc = (query.get("doc_id") or [""])[0]
    variables = (query.get("variables") or [""])[0] or ""
    if not variables and body:
        match = re.search(r'"variables":\s*(\{.*?\})\s*,\s*"', body, re.S)
        if match:
            variables = match.group(1)
    cursor = ""
    for pattern in (r'"cursor"\s*:\s*"([^"]{8,})"', r'"end_cursor"\s*:\s*"([^"]{8,})"',
                    r'"after"\s*:\s*"([^"]{8,})"'):
        match = re.search(pattern, variables or body)
        if match:
            cursor = match.group(1)[:20]
            break
    return {
        "friendly": friendly,
        "doc_id": doc,
        "url_keys": sorted(query.keys())[:8],
        "has_body": bool(body),
        "body_len": len(body),
        "cursor": cursor,
        "mentions_friends": "friend" in (variables + body).lower(),
        "variables_head": (variables or body)[:300],
        "raw_body": body[:12000],
        "raw_variables": variables[:12000],
    }


def main() -> int:
    from playwright.sync_api import sync_playwright
    from collectors import chrome_profile

    state = chrome_profile.storage_state(Path(sys.argv[1]))
    captured: list[dict] = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=False)
        context = browser.new_context(storage_state=state, viewport={"width": 1400, "height": 950})
        page = context.new_page()

        page.on("request", lambda r: captured.append(summarize(r))
                if "graphql" in r.url else None)
        page.goto(URL, wait_until="domcontentloaded", timeout=90000)
        page.wait_for_timeout(5000)
        page.mouse.move(760, 540)
        for _ in range(15):
            page.mouse.wheel(0, 1500)
            page.wait_for_timeout(900)
        context.close()
        browser.close()

    friends_requests = [r for r in captured if r["mentions_friends"]]
    print("total graphql requests:", len(captured))
    print("friend-related:", len(friends_requests))
    print()
    for item in friends_requests[:12]:
        print(f"friendly={item['friendly'][:45]:<45} doc={item['doc_id'] or '-':<22} "
              f"cursor={item['cursor'] or '-':<22} body={item['body_len']}")
        print("   vars:", item["variables_head"][:220].replace("\n", " "))
    out = ROOT / "docs" / "graphql-requests.json"
    out.write_text(json.dumps(captured, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\nsaved:", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
