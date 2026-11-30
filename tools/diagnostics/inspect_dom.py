"""Khảo sát DOM danh sách bạn bè: tổng số, cơ chế tải, container cuộn."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collectors import chrome_profile  # noqa: E402
from collectors.friends_collector import normalize_profile_url  # noqa: E402

REPORT = """() => {
  const text = (document.body.innerText || '');
  const head = text.split('\\n').slice(0, 40);

  // Tìm container cuộn: cả window và mọi div overflow
  const scrollables = [...document.querySelectorAll('div')].map(el => {
    const st = getComputedStyle(el);
    if (!/(auto|scroll)/.test(st.overflowY)) return null;
    const delta = el.scrollHeight - el.clientHeight;
    if (delta < 50) return null;
    return {
      cls: (el.className || '').toString().slice(0, 70),
      role: el.getAttribute('role') || '',
      scrollHeight: el.scrollHeight, clientHeight: el.clientHeight,
      scrollTop: el.scrollTop, delta,
      anchors: el.querySelectorAll('a[href*="profile.php?id="], a[href^="/people/"]').length,
    };
  }).filter(Boolean).sort((a, b) => b.delta - a.delta).slice(0, 8);

  // Nút "xem thêm"
  const more = [...document.querySelectorAll('[role="button"], button, a')]
    .map(el => (el.innerText || '').trim())
    .filter(t => /xem thêm|see more|tải thêm|load more|hiển thị thêm/i.test(t))
    .slice(0, 6);

  const main = document.querySelector('[role="main"]');
  const anchors = [...document.querySelectorAll('a[href*="profile.php?id="], a[href^="/people/"]')];
  const names = anchors.map(a => (a.innerText || '').trim()).filter(Boolean);

  return {
    title: document.title,
    url: location.href,
    head,
    scrollables,
    more,
    mainScrollHeight: main ? main.scrollHeight : null,
    bodyScrollHeight: document.body.scrollHeight,
    windowInnerHeight: window.innerHeight,
    anchorCount: anchors.length,
    uniqueNames: new Set(names).size,
    totalFriendHint: (text.match(/([\\d.,]+)\\s*(?:người bạn|friends)/gi) || []).slice(0, 5),
  };
}"""


def main() -> int:
    copy = Path(sys.argv[1])
    target = normalize_profile_url(sys.argv[2])
    headless = len(sys.argv) > 3 and sys.argv[3].lower() in {"1", "true", "headless"}
    url = target + ("&" if "?" in target else "?") + "sk=friends"
    state = chrome_profile.storage_state(copy)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=headless)
        context = browser.new_context(storage_state=state, viewport={"width": 1400, "height": 900})
        page = context.new_page()
        page.goto(url, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(5000)
        first = page.evaluate(REPORT)
        print("=== SAU KHI TẢI ===")
        print(json.dumps(first, ensure_ascii=False, indent=2)[:3000])

        # Cuộn tổng hợp
        page.mouse.move(760, 520)
        for _ in range(20):
            page.mouse.wheel(0, 1500)
            page.wait_for_timeout(1000)
        after = page.evaluate(REPORT)
        print("\n=== SAU 20 LẦN CUỘN ===")
        print(json.dumps({k: after[k] for k in
                          ("title", "scrollables", "more", "anchorCount", "uniqueNames", "totalFriendHint")},
                         ensure_ascii=False, indent=2)[:3000])
        context.close()
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
