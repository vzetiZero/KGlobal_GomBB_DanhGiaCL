"""Interactive login and DOM collection in a dedicated browser context."""
import json
import queue
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

from core import atomic_write, collect, utc_now
from graphql_friends import extract_friends

AUTH = Path(__file__).resolve().parent / ".auth" / "facebook.json"

EXTRACT = """() => {
 const profile = href => /^https:\\/\\/www\\.facebook\\.com\\/(people\\/[^/?#]+\\/[^?#]+\\/?|[A-Za-z0-9.]+\\/?$|profile\\.php\\?id=\\d+)/.test(href);
 const excluded = /suggest|recommend|people you may know|gợi ý|có thể biết|add friend|kết bạn|thêm bạn|message|nhắn tin/i;
 const cards = [];
 const seen = new Set();
 const main = document.querySelector('[role="main"]') || document.querySelector('main');
 if (!main) return [];
 // Scope to the Friends heading when present, but fall back to the whole main region.
 const headings = [...main.querySelectorAll('h1,h2,h3,[role="heading"]')];
 const heading = headings.find(h => /^(friends|bạn bè)(\\s*[·(]?\\s*[\\d.,]+\\s*\\)?)?$/i.test(h.innerText.trim()));
 let region = main;
 if (heading) {
   region = heading.parentElement;
   for (let i = 0; i < 6 && region && !region.querySelector('img'); i++) region = region.parentElement;
   if (!region) region = main;
 }
 for (const a of region.querySelectorAll('a[href]')) {
   if (!profile(a.href) || a.href.includes('/friends') || a.href.includes('profile.php?id=')) continue;
   const name = (a.innerText || '').trim();
   if (!name || name.length > 160 || /\\n/.test(name)) continue;
   const card = a.parentElement?.parentElement || a.parentElement;
   if (!card || !card.querySelector('img') || excluded.test(card.innerText || '')) continue;
   const key = a.href.split('?')[0].replace(/\\/$/, '');
   if (seen.has(key)) continue;
   seen.add(key);
   cards.push({name, link: a.href.split('?')[0], profile_picture: card.querySelector('img')?.src || '', tagline: ''});
 }
 return cards;
}"""


def run_browser(account, canonical, limit, emit):
    from playwright.sync_api import sync_playwright

    commands = queue.Queue()

    def read_commands():
        for line in sys.stdin:
            commands.put(line.strip())
        commands.put("stop")

    threading.Thread(target=read_commands, daemon=True).start()
    stopped = False

    def check_stop():
        nonlocal stopped
        while not commands.empty():
            if commands.get_nowait() == "stop":
                stopped = True
        return stopped

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=False)
        state = json.loads(AUTH.read_text(encoding="utf-8-sig")) if AUTH.exists() else None
        context = browser.new_context(storage_state=state, viewport={"width": 1280, "height": 800})
        try:
            page = context.new_page()
            friends_url = canonical + ("&" if "?" in canonical else "?") + "sk=friends"
            page.goto(friends_url, wait_until="domcontentloaded", timeout=45000)
            emit({"type": "navigated", "requested_url": friends_url, "final_url": page.url})
            emit({"type": "waiting_login", "message": "Đăng nhập trong cửa sổ Chromium, mở danh sách Bạn bè rồi bấm 'Đã đăng nhập / Lấy dữ liệu' trên GUI."})
            ready = False
            while not stopped and not ready:
                page.wait_for_timeout(250)
                while not commands.empty():
                    command = commands.get_nowait()
                    if command == "stop":
                        stopped = True
                    elif command == "collect":
                        names = {c["name"] for c in context.cookies("https://www.facebook.com")}
                        if not {"c_user", "xs"}.issubset(names):
                            emit({"type": "waiting_login", "message": "Chưa thấy cookies đăng nhập Facebook. Hoàn tất đăng nhập rồi bấm lại."})
                        else:
                            ready = True
            if stopped:
                return {"status": "cancelled", "unique_count": 0}
            state = context.storage_state()
            state["cookies"] = [c for c in state["cookies"] if c["domain"].lstrip(".") in {"facebook.com", "www.facebook.com", "m.facebook.com"}]
            state["origins"] = [o for o in state["origins"] if (urlparse(o["origin"]).hostname or "").endswith(".facebook.com") or urlparse(o["origin"]).hostname == "facebook.com"]
            atomic_write(AUTH, lambda stream: json.dump(state, stream))
            emit({"type": "message", "message": "Đã lưu phiên cục bộ trong .auth/facebook.json. Đang đọc danh sách hiển thị."})
            captured: list[dict] = []
            counter = {"xhr": 0}

            def on_response(response):
                try:
                    if "facebook.com/api/graphql" not in response.url:
                        return
                    body = response.text()
                    if not body or len(body) > 4_000_000:
                        return
                    decoded = json.loads(body.lstrip("for (;;);"))
                except Exception:
                    return
                counter["xhr"] += 1
                captured.extend(extract_friends(decoded))

            page.on("response", on_response)
            page.goto(friends_url, wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(2500)
            final_url = page.url
            emit({"type": "navigated", "requested_url": friends_url, "final_url": final_url})
            emit({"type": "message", "message": "Facebook đã chuyển hướng tới: " + final_url.split("?")[0]})

            def rows():
                seen = set()
                idle = 0
                # GraphQL payloads arrive as the list scrolls; DOM cards are
                # virtualized, so network capture is the primary source and DOM
                # is the fallback when no payload was seen.
                for _ in range(400):
                    if check_stop():
                        return
                    page.wait_for_timeout(1200)
                    page.mouse.wheel(0, 900)
                    batch = list(captured)
                    del captured[:]
                    if not batch and counter["xhr"] == 0:
                        batch = page.evaluate(EXTRACT)
                    found = 0
                    for row in batch:
                        key = (row.get("id") or row.get("link") or row.get("name", "")).split("?")[0].rstrip("/")
                        if key and key not in seen:
                            seen.add(key)
                            found += 1
                            yield row
                    idle = 0 if found else idle + 1
                    if idle >= 12:
                        emit({"type": "message", "message": f"Kết thúc: {counter['xhr']} phản hồi GraphQL, {len(seen)} hồ sơ."})
                        return

            summary = collect(rows(), limit, "playwright", False, emit, check_stop)
            if stopped:
                summary["status"] = "cancelled"
            summary["finished_at"] = utc_now()
            return summary
        finally:
            context.close()
            browser.close()
