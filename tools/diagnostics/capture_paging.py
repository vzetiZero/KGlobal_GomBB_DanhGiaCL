"""Kiểm chứng: gọi trực tiếp query phân trang TimelineAppCollection bằng end_cursor.

So sánh hai cách:
  A. chỉ cuộn (code hiện tại)
  B. cuộn + chủ động gọi lại request phân trang trong page context

In số hồ sơ sau mỗi giai đoạn và thời gian.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collectors import chrome_profile  # noqa: E402

URL = "https://www.facebook.com/ds.phong.837723/friends_all"
OUT = ROOT / "docs"


def main() -> int:
    state = chrome_profile.storage_state(Path(sys.argv[1]))
    from playwright.sync_api import sync_playwright

    requests_seen: list[dict] = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=False)
        context = browser.new_context(storage_state=state, viewport={"width": 1400, "height": 900})
        page = context.new_page()

        def on_request(request):
            if "graphql" not in request.url:
                return
            try:
                payload = request.post_data or ""
            except Exception:
                return
            if "TimelineAppCollection" in payload or "pageItems" in payload:
                requests_seen.append({"url": request.url, "body": payload[:4000]})

        page.on("request", on_request)
        page.goto(URL, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(4000)
        page.mouse.move(760, 520)
        for _ in range(8):
            page.mouse.wheel(0, 1500)
            page.wait_for_timeout(800)
            if requests_seen:
                break
        page.wait_for_timeout(1500)
        context.close()
        browser.close()

    print("matching requests:", len(requests_seen))
    for item in requests_seen[:2]:
        print("\nURL:", item["url"][:200])
        print("BODY:", item["body"][:1500])
    if requests_seen:
        (OUT / "paging-request.json").write_text(
            json.dumps(requests_seen[0], ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
