"""Chẩn đoán trang bạn bè: thử nhiều biến thể URL, chụp màn hình, đếm hồ sơ.

Dùng khi thu thập ra quá ít hồ sơ hoặc không đọc được tổng số bạn bè.
    python tools/diagnostics/inspect_friends_page.py <phiên .json|thư mục Chrome> <url>
Ghi: logs/inspect-<biến thể>.png và in JSON tóm tắt (không in cookie).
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
    _json_documents, friend_records, friends_page_info, normalize_profile_url,
    parse_friend_total,
)

MARKERS = ["bạn chung", "mutual friends", "không có bạn bè", "no friends to show",
           "tất cả bạn bè", "all friends", "người bạn", "friends"]


def variants(url: str) -> dict[str, str]:
    base = normalize_profile_url(url)
    if "profile.php" in base:
        return {"sk_friends": f"{base}&sk=friends",
                "sk_friends_all": f"{base}&sk=friends_all"}
    return {"sk_friends": f"{base}?sk=friends",
            "path_friends_all": f"{base}/friends_all",
            "path_friends": f"{base}/friends"}


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    session, url = sys.argv[1], sys.argv[2]
    state, health = chrome_profile.load_session(session)
    logs = ROOT / "logs"
    logs.mkdir(exist_ok=True)
    report = {"session_ok": bool(health.get("has_login")), "variants": {}}

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        for name, target in variants(url).items():
            context = browser.new_context(storage_state=state,
                                          viewport={"width": 1400, "height": 950})
            page = context.new_page()
            seen: dict[str, str] = {}
            infos: list = []

            def on_response(response):
                if "/api/graphql" not in response.url:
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
                page.mouse.move(760, 540)
                for _ in range(6):
                    page.keyboard.press("PageDown")
                    page.wait_for_timeout(1500)
                text = page.inner_text("body")[:30000]
                low = text.lower()
                row.update({
                    "final_url": page.url,
                    "title": page.title()[:120],
                    "displayed_total": parse_friend_total(text),
                    "total_lines": [ln.strip() for ln in text.splitlines()
                                    if re.search(r"\d[\d.,]*\s*(người bạn|friends|bạn chung)", ln, re.I)][:6],
                    "markers": [m for m in MARKERS if m in low],
                    "profiles_from_graphql": len(seen),
                    "friend_payload_has_next": infos[-8:],
                })
                shot = logs / f"inspect-{name}.png"
                page.screenshot(path=str(shot))
                row["screenshot"] = str(shot)
            except Exception as exc:  # noqa: BLE001
                row["error"] = f"{type(exc).__name__}: {exc}"[:300]
            report["variants"][name] = row
            context.close()
        browser.close()

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
