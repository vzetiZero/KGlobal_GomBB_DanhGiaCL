"""Chẩn đoán trang bạn bè: thử nhiều biến thể URL, chụp màn hình, đếm hồ sơ.

Dùng khi thu thập ra quá ít hồ sơ hoặc không đọc được tổng số bạn bè.
    python tools/diagnostics/inspect_friends_page.py <phiên .json|thư mục Chrome> <url>
Ghi: logs/inspect-<biến thể>-top.png / -scrolled.png và in JSON tóm tắt.
Không in giá trị cookie. Đếm hồ sơ theo 2 nguồn độc lập: GraphQL và DOM.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from collectors import chrome_profile  # noqa: E402
from collectors.friends_collector import (  # noqa: E402
    _json_documents, friend_records, friends_list_hidden, friends_page_info,
    normalize_profile_url, parse_friend_total,
)

MARKERS = ["tất cả bạn bè", "all friends", "bạn chung", "mutual", "người theo dõi",
           "đang theo dõi", "followers", "following", "không có bạn bè", "no friends"]

#: Đọc tab con + liên kết hồ sơ trong vùng nội dung chính (không qua GraphQL).
DOM_PROBE = r"""() => {
  const main = document.querySelector('[role="main"]') || document.body;
  const tabs = [...main.querySelectorAll('[role="tab"]')]
      .map(t => (t.innerText || '').trim()).filter(Boolean).slice(0, 20);
  const seen = new Set();
  for (const a of main.querySelectorAll('a[href]')) {
    const h = a.getAttribute('href') || '';
    const txt = (a.innerText || '').trim();
    if (!txt || txt.length > 80) continue;
    if (/facebook\.com\/(profile\.php\?id=\d+|[A-Za-z0-9.]{3,})\/?(\?|$)/.test(h) ||
        /^\/(profile\.php\?id=\d+|[A-Za-z0-9.]{3,})\/?(\?|$)/.test(h)) {
      if (/\/(groups|pages|events|watch|marketplace|photo|reel|stories)/.test(h)) continue;
      seen.add(h.split('&')[0]);
    }
  }
  return {tabs, profile_links: seen.size};
}"""


def variants(url: str) -> dict[str, str]:
    base = normalize_profile_url(url)
    if "profile.php" in base:
        uid = base.split("id=")[-1]
        return {"sk_friends": f"{base}&sk=friends",
                "sk_friends_all": f"{base}&sk=friends_all",
                "mobile": f"https://m.facebook.com/profile.php?id={uid}&v=friends"}
    handle = base.rstrip("/").rsplit("/", 1)[-1]
    return {"sk_friends": f"{base}?sk=friends",
            "path_friends_all": f"{base}/friends_all",
            "mobile": f"https://m.facebook.com/{handle}/friends"}


def probe(browser, state, name: str, target: str, logs: Path) -> dict:
    mobile = name == "mobile"
    context = browser.new_context(
        storage_state=state,
        viewport={"width": 420, "height": 900} if mobile else {"width": 1400, "height": 950},
        user_agent=("Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/130.0 Mobile Safari/537.36") if mobile else None,
    )
    page = context.new_page()
    seen: dict[str, str] = {}
    infos: list = []

    def on_response(response):
        if "/api/graphql" not in response.url and "/ajax/" not in response.url:
            return
        try:
            body = response.text()
        except Exception:
            return
        for doc in _json_documents(body or ""):
            recs = friend_records(doc)
            if recs:
                info = friends_page_info(doc)
                infos.append(info["has_next_page"] if info else None)
            for r in recs:
                seen[r["id"]] = r["name"]

    page.on("response", on_response)
    row: dict = {"url": target}
    try:
        page.goto(target, wait_until="domcontentloaded", timeout=90000)
        page.wait_for_timeout(6000)
        text_top = page.inner_text("body")[:40000]
        page.screenshot(path=str(logs / f"inspect-{name}-top.png"))
        try:
            dom_top = page.evaluate(DOM_PROBE)
        except Exception:
            dom_top = {}
        page.mouse.move(200 if mobile else 760, 540)
        for _ in range(8):
            page.keyboard.press("PageDown")
            page.wait_for_timeout(1500)
        page.screenshot(path=str(logs / f"inspect-{name}-scrolled.png"))
        try:
            dom_end = page.evaluate(DOM_PROBE)
        except Exception:
            dom_end = {}
        low = text_top.lower()
        row.update({
            "final_url": page.url,
            "title": page.title()[:120],
            "displayed_total": parse_friend_total(text_top),
            "total_lines": [ln.strip() for ln in text_top.splitlines()
                            if re.search(r"\d[\d.,]*\s*(người bạn|friends|bạn chung|mutual)", ln, re.I)][:6],
            "markers_top": [m for m in MARKERS if m in low],
            "tabs_top": dom_top.get("tabs"),
            "hidden_detector": friends_list_hidden(text_top, parse_friend_total(text_top)),
            "profiles_graphql": len(seen),
            "profile_links_dom_top": dom_top.get("profile_links"),
            "profile_links_dom_scrolled": dom_end.get("profile_links"),
            "friend_payload_has_next": infos[-8:],
        })
    except Exception as exc:  # noqa: BLE001
        row["error"] = f"{type(exc).__name__}: {exc}"[:300]
    context.close()
    return row


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    session, url = sys.argv[1], sys.argv[2]
    state, health = chrome_profile.load_session(session)
    logs = ROOT / "logs"
    logs.mkdir(exist_ok=True)
    report: dict = {"session_ok": bool(health.get("has_login")), "variants": {}}

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        # Phiên đang đăng nhập là tài khoản nào? (chỉ lấy URL hồ sơ /me, không lấy cookie)
        try:
            ctx = browser.new_context(storage_state=state)
            pg = ctx.new_page()
            pg.goto("https://www.facebook.com/me", wait_until="domcontentloaded", timeout=60000)
            pg.wait_for_timeout(3000)
            report["session_account_url"] = pg.url
            report["session_is_target"] = (
                normalize_profile_url(url).rstrip("/").rsplit("/", 1)[-1].lower()
                in pg.url.lower())
            ctx.close()
        except Exception as exc:  # noqa: BLE001
            report["session_account_url"] = f"lỗi: {type(exc).__name__}"
        for name, target in variants(url).items():
            report["variants"][name] = probe(browser, state, name, target, logs)
        browser.close()

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
