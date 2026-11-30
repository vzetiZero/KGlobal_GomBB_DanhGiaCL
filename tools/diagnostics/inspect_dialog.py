"""Khảo sát dialog danh sách bạn bè và container cuộn bên trong.

Kiểm tra xem có vùng cuộn riêng chưa được tác động, và thử cuộn chính nó.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collectors import chrome_profile  # noqa: E402
from collectors.friends_collector import _json_documents, friend_records  # noqa: E402

URL = "https://www.facebook.com/ds.phong.837723?sk=friends"

DIALOG_SCROLLERS = """() => {
  const dialog = document.querySelector('[role="dialog"]');
  const scope = dialog || document.body;
  const out = [];
  for (const el of scope.querySelectorAll('*')) {
    const st = getComputedStyle(el);
    if (!/(auto|scroll)/.test(st.overflowY)) continue;
    const delta = el.scrollHeight - el.clientHeight;
    if (delta < 80) continue;
    out.push({
      tag: el.tagName, role: el.getAttribute('role') || '',
      cls: (el.className || '').toString().slice(0, 60),
      scrollHeight: el.scrollHeight, clientHeight: el.clientHeight,
      scrollTop: el.scrollTop, delta,
      anchors: el.querySelectorAll('a[href*="profile.php?id="], a[href^="/people/"]').length,
    });
  }
  out.sort((a, b) => b.delta - a.delta);
  return {hasDialog: !!dialog, count: out.length, top: out.slice(0, 6)};
}"""


def main() -> int:
    state = chrome_profile.storage_state(Path(sys.argv[1]))
    from playwright.sync_api import sync_playwright

    found: dict[str, dict] = {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=False)
        context = browser.new_context(storage_state=state, viewport={"width": 1400, "height": 950})
        page = context.new_page()

        page.on("response", lambda r: None)
        page.goto(URL, wait_until="domcontentloaded", timeout=90000)
        page.wait_for_timeout(6000)
        print("initial:", json.dumps(page.evaluate(DIALOG_SCROLLERS), ensure_ascii=False))

        # Cuộn 20 lần để danh sách hiện ra
        page.mouse.move(760, 540)
        for _ in range(20):
            page.mouse.wheel(0, 1500)
            page.wait_for_timeout(900)
        print("after scroll:", json.dumps(page.evaluate(DIALOG_SCROLLERS), ensure_ascii=False))

        # Thử cuộn container lớn nhất trong dialog tới cuối, nhiều lần
        for _ in range(25):
            page.evaluate("""() => {
                const dialog = document.querySelector('[role="dialog"]') || document.body;
                const els = [...dialog.querySelectorAll('*')].filter(el => {
                    const st = getComputedStyle(el);
                    return /(auto|scroll)/.test(st.overflowY) &&
                           el.scrollHeight - el.clientHeight > 80;
                }).sort((a, b) => (b.scrollHeight - b.clientHeight) - (a.scrollHeight - a.clientHeight));
                if (els[0]) els[0].scrollTop = els[0].scrollHeight;
            }""")
            page.wait_for_timeout(1200)
        final = page.evaluate(DIALOG_SCROLLERS)
        print("after container scroll:", json.dumps(final, ensure_ascii=False))
        context.close()
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
