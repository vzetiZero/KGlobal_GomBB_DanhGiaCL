"""Đăng nhập Facebook tương tác: mở Chrome thật cho người dùng tự đăng nhập,
rồi lưu phiên ra storage_state JSON (di động, KHÔNG phụ thuộc DPAPI).

Dùng khi chưa có phiên hợp lệ — ví dụ bản sao Chrome thiếu c_user/xs, hoặc
cookie bị mã hóa app-bound (Chrome 127+) nên không giải mã được. Ở đây cookie
được lấy TRỰC TIẾP từ cửa sổ Chrome người dùng đăng nhập, nên bỏ qua hoàn toàn
khâu giải mã.

Chạy:
    python -m ffi.login                                   # lưu .auth/facebook.json
    python -m ffi.login --out .auth/facebook.json --timeout 300
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from collectors import chrome_profile  # noqa: E402

try:
    from app_paths import auth_file as _auth_file
except Exception:  # pragma: no cover
    _auth_file = None

FB_HOME = "https://www.facebook.com/"


def default_out() -> Path:
    if _auth_file:
        return _auth_file()
    return ROOT / ".auth" / "facebook.json"


def capture_login(out: Path, timeout_s: int = 300, poll_ms: int = 1000) -> dict:
    """Mở Chrome CÓ cửa sổ, chờ người dùng đăng nhập (xuất hiện c_user + xs),
    rồi ghi storage_state ra ``out``. Trả về health (không in giá trị cookie).
    """
    from playwright.sync_api import sync_playwright

    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    logged = False
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=False)
        context = browser.new_context(viewport={"width": 1280, "height": 900})
        page = context.new_page()
        try:
            page.goto(FB_HOME, wait_until="domcontentloaded", timeout=90000)
        except Exception as exc:
            try:
                context.close(); browser.close()
            except Exception:
                pass
            return {"ok": False, "reason": f"Không mở được Facebook: {type(exc).__name__}"}

        print("→ Hãy đăng nhập Facebook trong cửa sổ Chrome vừa mở. Đang chờ…", flush=True)
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            try:
                cookies = context.cookies("https://www.facebook.com")
            except Exception:
                # cửa sổ bị người dùng đóng
                break
            names = {c.get("name") for c in cookies}
            if "c_user" in names and "xs" in names:
                logged = True
                break
            page.wait_for_timeout(poll_ms)

        if logged:
            try:
                context.storage_state(path=str(out))
            except Exception as exc:
                logged = False
                reason = f"Lưu phiên thất bại: {type(exc).__name__}"
        try:
            context.close(); browser.close()
        except Exception:
            pass

    if not logged:
        return {"ok": False, "reason": locals().get("reason")
                or f"Chưa phát hiện đăng nhập trong {timeout_s}s (đóng cửa sổ hoặc hết giờ)"}

    # chỉ chủ sở hữu đọc được: tệp này tương đương phiên đăng nhập
    try:
        os.chmod(out, 0o600)
    except OSError:
        pass
    health = chrome_profile.summarize_auth_file(out)
    health["output"] = str(out)
    return health


def ensure_session(out: Path | str | None = None, chrome_copy: str | None = None,
                   timeout_s: int = 300) -> tuple[dict, dict]:
    """Bảo đảm có phiên hợp lệ. Thứ tự: tệp .auth sẵn có → bản sao Chrome →
    (nếu vẫn không có) mở Chrome cho người dùng đăng nhập. Trả (state, health).
    """
    out = Path(out) if out else default_out()

    if out.is_file():
        health = chrome_profile.summarize_auth_file(out)
        if health.get("ok"):
            return chrome_profile.read_auth_file(out), health

    if chrome_copy:
        try:
            health = chrome_profile.summarize(Path(chrome_copy))
            if health.get("has_login"):
                return chrome_profile.storage_state(Path(chrome_copy)), health
        except Exception:
            pass

    print("Chưa có phiên hợp lệ — mở Chrome để đăng nhập.", flush=True)
    health = capture_login(out, timeout_s=timeout_s)
    if not health.get("ok"):
        raise RuntimeError(health.get("reason", "Đăng nhập thất bại"))
    return chrome_profile.read_auth_file(out), health


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    parser = argparse.ArgumentParser(description="Đăng nhập Facebook tương tác, lưu phiên di động")
    parser.add_argument("--out", default=str(default_out()), help="Nơi lưu storage_state JSON")
    parser.add_argument("--timeout", type=int, default=300, help="Số giây chờ đăng nhập")
    args = parser.parse_args()
    health = capture_login(Path(args.out), timeout_s=args.timeout)
    print(json.dumps(health, ensure_ascii=False, indent=2))
    if health.get("ok"):
        print(f"\nĐÃ LƯU PHIÊN: {args.out}")
        print("Phiên này di động (không cần DPAPI). Dùng được ngay cho thu thập/benchmark.")
        return 0
    print("\nĐĂNG NHẬP THẤT BẠI:", health.get("reason"))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
