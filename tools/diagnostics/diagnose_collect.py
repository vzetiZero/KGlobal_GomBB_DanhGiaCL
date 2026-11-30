"""Chẩn đoán mất dữ liệu khi thu thập danh sách bạn bè.

Ghi lại toàn bộ sự kiện mạng liên quan tới bạn bè:
- mọi URL /api/graphql và doc_id
- số hồ sơ trích được từ mỗi phản hồi
- thông báo "không còn" / lỗi phân trang
- số anchor hiển thị trong DOM

Chạy: python tests/diagnose_collect.py <chrome-copy> <profile-url> [headless]
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collectors import chrome_profile  # noqa: E402
from collectors.friends_collector import _json_documents, friend_records, normalize_profile_url  # noqa: E402

OUT = ROOT / "docs"


def main() -> int:
    copy = Path(sys.argv[1])
    target = normalize_profile_url(sys.argv[2])
    headless = len(sys.argv) > 3 and sys.argv[3].lower() in {"1", "true", "headless"}
    url = target + ("&" if "?" in target else "?") + "sk=friends"
    state = chrome_profile.storage_state(copy)
    health = chrome_profile.summarize(copy)
    print(json.dumps({"health": health, "url": url, "headless": headless}, ensure_ascii=False))

    from playwright.sync_api import sync_playwright

    log = {"responses": [], "totals": {}, "notes": []}
    found: dict[str, dict] = {}

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=headless)
        context = browser.new_context(storage_state=state, viewport={"width": 1400, "height": 900})
        page = context.new_page()

        def on_response(response):
            url_ = response.url
            if "facebook.com" not in url_:
                return
            if "/api/graphql" not in url_:
                return
            try:
                body = response.text()
            except Exception as exc:
                log["notes"].append({"type": "body_error", "url": url_, "error": type(exc).__name__})
                return
            record = {"url": url_, "size": len(body), "records": 0, "doc": "", "cursors": 0,
                      "end": False, "error_text": ""}
            doc = re.search(r'"doc_id":"?(\d+)', body)
            if doc:
                record["doc"] = doc.group(1)
            if "friends" in body.lower():
                record["friends_mention"] = True
            for marker in ("end_of_friends", "END_OF_FRIENDS", "no_more_results", "m_more_friends"):
                if marker in body:
                    record["end"] = True
                    record["marker"] = marker
            if '"has_next_page":false' in body or "has_next_page:!1" in body:
                record["has_next_page_false"] = True
            record["cursors"] = len(re.findall(r'"end_cursor"', body))
            try:
                for document in _json_documents(body):
                    paths = friend_records(document)
                    record["records"] += len(paths)
                    for item in paths:
                        if item["id"] not in found:
                            found[item["id"]] = item
            except Exception as exc:
                record["error_text"] = type(exc).__name__
            if record["records"] or record["cursors"] or record["end"]:
                log["responses"].append(record)

        page.on("response", on_response)
        page.goto(url, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(3500)

        progress = []
        idle = 0
        for step in range(400):
            page.mouse.wheel(0, 1100)
            page.wait_for_timeout(1500)
            before = len(found)
            progress.append({"step": step + 1, "total": len(found)})
            idle = idle + 1 if len(found) == before else 0
            if idle >= 20:
                break

        # Đếm anchor hiển thị trên DOM để so sánh với GraphQL.
        dom = page.evaluate("""() => {
            const anchors = [...document.querySelectorAll('a[href*="profile.php?id="], a[href^="/people/"]')];
            const names = anchors.map(a => (a.innerText||'').trim()).filter(Boolean);
            return {anchors: anchors.length, unique_names: new Set(names).size, sample: names.slice(0, 5)};
        }""")
        title = page.title()
        final_url = page.url
        context.close()
        browser.close()

    per_doc = Counter(item.get("doc") or "(no doc)" for item in log["responses"])
    total_from_responses = sum(item["records"] for item in log["responses"])
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "profile_url": url,
        "title": title,
        "final_url": final_url,
        "unique_found": len(found),
        "sum_records_per_response": total_from_responses,
        "graphql_responses": len(log["responses"]),
        "docs": per_doc.most_common(8),
        "responses": log["responses"],
        "dom": dom,
        "progress_tail": progress[-8:],
        "notes": log["notes"],
    }
    OUT.mkdir(exist_ok=True)
    target_path = OUT / "diagnose-collect.json"
    target_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: report[k] for k in
                      ("unique_found", "sum_records_per_response", "graphql_responses", "dom")},
                     ensure_ascii=False))
    print("saved:", target_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
