"""Bắt và phân tích một payload GraphQL thật của danh sách bạn bè."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collectors import chrome_profile  # noqa: E402

URL = "https://www.facebook.com/ds.phong.837723/friends_all"
OUT = ROOT / "docs"


def main() -> int:
    state = chrome_profile.storage_state(Path(sys.argv[1]))
    from playwright.sync_api import sync_playwright

    bodies: list[dict] = []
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
            if "friend" not in body.lower() and "User" not in body:
                return
            bodies.append({"url": response.url, "size": len(body), "body": body})

        page.on("response", on_response)
        page.goto(URL, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(4000)
        page.mouse.move(760, 520)
        for _ in range(12):
            page.mouse.wheel(0, 1500)
            page.wait_for_timeout(1000)
        # Kiểm tra dialog
        dialog = page.evaluate("""() => {
            const d = document.querySelector('[role="dialog"]');
            if (!d) return {dialog: false};
            const scrollers = [...d.querySelectorAll('div')].filter(el =>
                /(auto|scroll)/.test(getComputedStyle(el).overflowY) &&
                el.scrollHeight - el.clientHeight > 50);
            return {dialog: true,
                    scrollables: scrollers.map(el => ({sh: el.scrollHeight, ch: el.clientHeight, st: el.scrollTop})),
                    anchors: d.querySelectorAll('a[href*="profile.php?id="]').length};
        }""")
        print("dialog:", json.dumps(dialog, ensure_ascii=False))
        context.close()
        browser.close()

    print("bodies:", len(bodies), "sizes:", [b["size"] for b in bodies][:12])
    # Lưu 2 body lớn nhất để phân tích
    bodies.sort(key=lambda b: -b["size"])
    for index, item in enumerate(bodies[:2]):
        path = OUT / f"payload-{index}.json"
        path.write_text(item["body"], encoding="utf-8")
        print("saved", path, item["size"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
