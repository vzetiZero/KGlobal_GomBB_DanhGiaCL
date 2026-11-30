"""So sánh URL đích: friends_all?sk=friends (hiện tại) vs /friends vs ?sk=friends."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collectors import chrome_profile  # noqa: E402
from collectors.friends_collector import _json_documents, friend_records  # noqa: E402

CANDIDATES = [
    "https://www.facebook.com/ds.phong.837723/friends_all?sk=friends",
    "https://www.facebook.com/ds.phong.837723/friends",
    "https://www.facebook.com/ds.phong.837723/friends/",
    "https://www.facebook.com/ds.phong.837723?sk=friends",
    "https://www.facebook.com/profile.php?id=100000000000000&sk=friends",
]

INFO = """() => {
  const text = document.body.innerText || '';
  const anchors = [...document.querySelectorAll('a[href*="profile.php?id="], a[href^="/people/"]')];
  const names = anchors.map(a => (a.innerText||'').trim()).filter(Boolean);
  return {
    url: location.href,
    title: document.title,
    hasDialog: !!document.querySelector('[role="dialog"]'),
    friendHint: (text.match(/([\\d.,]+)\\s*(?:người bạn|friends)/gi) || []).slice(0, 3),
    anchorCount: anchors.length,
    uniqueNames: new Set(names).size,
    looksLikeFullList: /tất cả bạn bè|all friends/i.test(text),
  };
}"""


def probe(page, url: str) -> dict:
    found: dict[str, dict] = {}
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

    handler = on_response
    page.on("response", handler)
    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(4000)
    info = page.evaluate(INFO)
    page.mouse.move(760, 520)
    for _ in range(25):
        page.mouse.wheel(0, 1500)
        page.wait_for_timeout(900)
    info["after_scroll_records"] = len(found)
    info["after_scroll_anchors"] = page.evaluate(INFO)["uniqueNames"]
    info["responses"] = counter["responses"]
    page.remove_listener("response", handler)
    return info


def main() -> int:
    copy = Path(sys.argv[1])
    state = chrome_profile.storage_state(copy)
    from playwright.sync_api import sync_playwright

    results = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=False)
        context = browser.new_context(storage_state=state, viewport={"width": 1400, "height": 900})
        page = context.new_page()
        for url in CANDIDATES[:4]:
            info = probe(page, url)
            results.append(info)
            print(json.dumps(info, ensure_ascii=False))
        context.close()
        browser.close()
    out = ROOT / "docs" / "diagnose-urls.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print("saved:", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
