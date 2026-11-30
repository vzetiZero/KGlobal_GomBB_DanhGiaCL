"""So sánh 3 cách cuộn để tìm cách tải hết danh sách bạn bè.

1. page.mouse.wheel (cách hiện tại)
2. cuộn phần tử chứa danh sách (scrollTop)
3. nhấn End / PageDown liên tục

Ghi lại số hồ sơ GraphQL và số thẻ hiển thị sau mỗi giai đoạn.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collectors import chrome_profile  # noqa: E402
from collectors.friends_collector import _json_documents, friend_records, normalize_profile_url  # noqa: E402

FIND_SCROLLER = """() => {
  const all = [...document.querySelectorAll('div')];
  let best = null, bestScore = 0;
  for (const el of all) {
    const st = getComputedStyle(el);
    if (!/(auto|scroll)/.test(st.overflowY)) continue;
    const score = el.scrollHeight - el.clientHeight;
    if (score > bestScore) { best = el; bestScore = score; }
  }
  if (!best) return {found: false};
  best.setAttribute('data-ffi-scroller', '1');
  return {found: true, scrollHeight: best.scrollHeight, clientHeight: best.clientHeight,
          scrollTop: best.scrollTop};
}"""

STATUS = """() => {
  const el = document.querySelector('[data-ffi-scroller="1"]');
  const anchors = [...document.querySelectorAll('a[href*="profile.php?id="], a[href^="/people/"]')];
  const names = anchors.map(a => (a.innerText||'').trim()).filter(Boolean);
  return {scrollTop: el ? el.scrollTop : null,
          scrollHeight: el ? el.scrollHeight : null,
          clientHeight: el ? el.clientHeight : null,
          anchors: anchors.length, unique_names: new Set(names).size};
}"""


def main() -> int:
    copy = Path(sys.argv[1])
    target = normalize_profile_url(sys.argv[2])
    headless = len(sys.argv) > 3 and sys.argv[3].lower() in {"1", "true", "headless"}
    url = target + ("&" if "?" in target else "?") + "sk=friends"
    state = chrome_profile.storage_state(copy)

    from playwright.sync_api import sync_playwright

    found: dict[str, dict] = {}
    responses = {"count": 0, "records": 0}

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
            count = 0
            for document in _json_documents(body):
                for item in friend_records(document):
                    count += 1
                    found.setdefault(item["id"], item)
            responses["records"] += count

        page.on("response", on_response)
        page.goto(url, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(4000)
        scroller = page.evaluate(FIND_SCROLLER)
        print("scroller:", json.dumps(scroller, ensure_ascii=False))
        print("after load:", len(found), "| responses:", responses["count"])

        phase_log = []

        # Giai đoạn 1: mouse.wheel như code hiện tại
        before = len(found)
        for _ in range(30):
            page.mouse.move(700, 500)
            page.mouse.wheel(0, 1200)
            page.wait_for_timeout(1200)
        phase_log.append({"phase": "wheel", "added": len(found) - before, "total": len(found),
                          "dom": page.evaluate(STATUS)})
        print("phase 1 wheel:", phase_log[-1])

        # Giai đoạn 2: cuộn trực tiếp phần tử
        before = len(found)
        for _ in range(40):
            page.evaluate("""() => {
                const el = document.querySelector('[data-ffi-scroller="1"]');
                if (el) el.scrollTop = el.scrollHeight;
                else window.scrollTo(0, document.body.scrollHeight);
            }""")
            page.wait_for_timeout(1200)
        phase_log.append({"phase": "scrollTop", "added": len(found) - before, "total": len(found),
                          "dom": page.evaluate(STATUS)})
        print("phase 2 scrollTop:", phase_log[-1])

        # Giai đoạn 3: PageDown/End
        before = len(found)
        for _ in range(40):
            page.keyboard.press("End")
            page.wait_for_timeout(500)
            page.keyboard.press("PageDown")
            page.wait_for_timeout(900)
        phase_log.append({"phase": "keyboard", "added": len(found) - before, "total": len(found),
                          "dom": page.evaluate(STATUS)})
        print("phase 3 keyboard:", phase_log[-1])

        final_dom = page.evaluate(STATUS)
        context.close()
        browser.close()

    report = {"url": url, "unique_found": len(found), "graphql_responses": responses["count"],
              "records_sum": responses["records"], "phases": phase_log, "final_dom": final_dom,
              "scroller": scroller}
    out = ROOT / "docs" / "diagnose-scroll.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("unique_found", "graphql_responses", "final_dom")},
                     ensure_ascii=False))
    print("saved:", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
