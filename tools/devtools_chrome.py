"""Mở Chrome có phiên Facebook + cổng debug để chrome-devtools-mcp gắn vào.

chrome-devtools-mcp (https://github.com/ChromeDevTools/chrome-devtools-mcp) là
MCP server cho agent (OpenCode, Claude Code, VS Code...) điều khiển và soi một
Chrome đang chạy: request mạng, DOM, console, ảnh chụp, hiệu năng. Script này mở
Chrome thật, nạp phiên ``.auth/facebook.json`` (hoặc bản sao Chrome), bật
``--remote-debugging-port`` và giữ cửa sổ mở. Cấu hình MCP trong dự án
(``.mcp.json``, ``opencode.json``, ``.vscode/mcp.json``) gắn vào
``http://127.0.0.1:<port>``.

Chạy:
    python tools/devtools_chrome.py                      # mở trang bạn bè mặc định
    python tools/devtools_chrome.py --url <profile> --port 9222

Đóng cửa sổ Chrome để kết thúc. Hồ sơ Chrome dùng thư mục tạm, xoá khi đóng;
không đụng vào Chrome chính của bạn.
"""
from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collectors import chrome_profile  # noqa: E402
from collectors.friends_collector import normalize_profile_url  # noqa: E402

DEFAULT_PORT = 9222


def default_session() -> str:
    auth = ROOT / ".auth" / "facebook.json"
    if auth.is_file():
        return str(auth)
    return str(Path.home() / "AppData" / "Local" / "Temp" / "opencode" / "ffi-chrome")


def friends_url(url: str) -> str:
    base = normalize_profile_url(url)
    return f"{base}{'&' if '?' in base else '?'}sk=friends"


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    parser = argparse.ArgumentParser(description="Chrome + cổng debug cho chrome-devtools-mcp")
    parser.add_argument("--session", default=default_session(),
                        help="Tệp .auth/facebook.json hoặc thư mục bản sao Chrome")
    parser.add_argument("--url", default="", help="URL profile để mở sẵn tab bạn bè")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = parser.parse_args()

    state, health = chrome_profile.load_session(args.session)
    if not health.get("has_login"):
        print("CẢNH BÁO: phiên không có cookie đăng nhập (c_user/xs). "
              "Chạy 'main.py --login' trước nếu cần xem trang cần đăng nhập.")

    from playwright.sync_api import sync_playwright

    profile_dir = Path(tempfile.mkdtemp(prefix="ffi-devtools-"))
    try:
        with sync_playwright() as pw:
            # Ngữ cảnh mặc định (persistent) để chrome-devtools-mcp thấy đúng tab.
            context = pw.chromium.launch_persistent_context(
                str(profile_dir), channel="chrome", headless=False,
                viewport={"width": 1400, "height": 950},
                args=[f"--remote-debugging-port={args.port}"],
            )
            if state.get("cookies"):
                context.add_cookies(state["cookies"])
            page = context.pages[0] if context.pages else context.new_page()
            target = friends_url(args.url) if args.url else "https://www.facebook.com/"
            page.goto(target, wait_until="domcontentloaded", timeout=90000)
            print(f"Chrome sẵn sàng · DevTools: http://127.0.0.1:{args.port}")
            print(f"Đã mở: {target}")
            print("chrome-devtools-mcp gắn vào bằng --browser-url=http://127.0.0.1:%d" % args.port)
            print("Đóng cửa sổ Chrome để kết thúc.")
            try:
                while context.pages:
                    time.sleep(1)
            except Exception:
                pass
            try:
                context.close()
            except Exception:
                pass
    finally:
        shutil.rmtree(profile_dir, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
