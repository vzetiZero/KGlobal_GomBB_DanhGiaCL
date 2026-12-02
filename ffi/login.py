"""Đăng nhập Facebook bằng Chrome thật rồi lưu phiên di động.

Ba cách lấy phiên, theo thứ tự ưu tiên:

1. ``--check``: kiểm tra ``.auth/facebook.json`` hiện có (không mở trình duyệt).
2. ``--from-chrome``: đọc cookies từ profile Chrome đang đăng nhập trên máy này
   (Chrome phải đóng hoàn toàn). Không cần shadow copy, không cần admin.
3. Mặc định: mở một cửa sổ Chrome riêng, chờ người dùng đăng nhập, rồi lưu
   ``.auth/facebook.json``. Đây là cách dùng cho máy mới, không có sẵn phiên.

Tệp ``.auth/facebook.json`` là ``storage_state`` của Playwright (JSON thuần),
không phụ thuộc DPAPI nên chép được sang máy khác khi phiên còn hiệu lực.

Chạy:
    python -m ffi.login                # mở Chrome để đăng nhập
    python -m ffi.login --check        # kiểm tra phiên, exit 0 nếu hợp lệ
    python -m ffi.login --from-chrome  # nhập phiên từ Chrome đang dùng
    python -m ffi.login --open         # mở Chrome thật bằng phiên đã lưu để tự kiểm tra
    python -m ffi.login --verify       # kiểm tra thật (Chrome ẩn), exit 0 nếu còn đăng nhập

Lưu ý: ``--check`` chỉ xem tệp có cookies c_user/xs. Facebook có thể huỷ phiên phía
máy chủ (đăng xuất nơi khác, đổi mật khẩu, kiểm tra bảo mật) dù cookie chưa hết hạn;
chỉ ``--open``/``--verify`` mới phát hiện được trường hợp đó.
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

LOGIN_URL = "https://www.facebook.com/"
CHECKPOINT = "/checkpoint"


def default_out() -> Path:
    """Cùng vị trí app dùng: .auth/facebook.json cạnh app hoặc mã nguồn."""
    try:
        from app_paths import auth_file

        return auth_file()
    except Exception:  # pragma: no cover - chạy rời khỏi dự án
        return ROOT / ".auth" / "facebook.json"


def default_profile_dir() -> Path:
    """Profile Chrome riêng của công cụ, tách khỏi Chrome cá nhân."""
    try:
        from app_paths import config_dir

        return config_dir() / ".chrome-login"
    except Exception:  # pragma: no cover - chạy rời khỏi dự án
        return ROOT / ".chrome-login"


def chrome_user_data_dir() -> Path | None:
    """Thư mục ``User Data`` của Chrome cài trên máy, nếu có."""
    candidates = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Google" / "Chrome" / "User Data",
        Path.home() / "AppData" / "Local" / "Google" / "Chrome" / "User Data",
    ]
    for candidate in candidates:
        if (candidate / "Local State").is_file():
            return candidate
    return None


def facebook_cookies(cookies: list[dict]) -> list[dict]:
    """Chỉ giữ cookies thuộc facebook.com để tệp phiên gọn và dễ kiểm tra."""
    keep = []
    for cookie in cookies:
        domain = str(cookie.get("domain") or "").lower()
        if domain.endswith("facebook.com"):
            keep.append(cookie)
    return keep


def has_login(cookies: list[dict]) -> bool:
    names = {cookie.get("name") for cookie in cookies}
    return all(name in names for name in chrome_profile.LOGIN_COOKIES)


def write_auth(out: Path, cookies: list[dict]) -> dict:
    """Ghi ``storage_state`` nguyên tử; tệp tương đương phiên đăng nhập."""
    if not has_login(cookies):
        raise RuntimeError("Phiên thiếu cookies đăng nhập (c_user/xs); chưa ghi tệp.")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    state = {"cookies": facebook_cookies(cookies), "origins": []}
    temporary = out.with_suffix(out.suffix + ".tmp")
    temporary.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        os.chmod(temporary, 0o600)
    except OSError:
        pass
    os.replace(temporary, out)
    return {
        "output": str(out),
        "cookies": len(state["cookies"]),
        "has_login": True,
        "note": "Tệp chứa cookies phiên đăng nhập; không chia sẻ công khai.",
    }


def check(out: Path | None = None) -> dict:
    path = Path(out or default_out())
    if not path.is_file():
        return {"ok": False, "path": str(path), "reason": "chưa có tệp phiên"}
    health = chrome_profile.summarize_auth_file(path)
    return {"ok": bool(health.get("ok")), "path": str(path), **health}


def import_from_chrome(out: Path | None = None, profile: str = "Default",
                       source: Path | None = None) -> dict:
    """Đọc cookies từ profile Chrome thật rồi xuất tệp phiên di động."""
    source = Path(source) if source else chrome_user_data_dir()
    if source is None:
        raise RuntimeError("Không tìm thấy Chrome User Data trên máy này.")
    health = chrome_profile.summarize(source, profile)
    if not health.get("has_login"):
        raise RuntimeError(
            f"Chrome profile '{profile}' chưa đăng nhập Facebook. "
            "Đăng nhập Facebook bằng Chrome của máy này rồi chạy lại, "
            "hoặc chạy login.bat để đăng nhập trong cửa sổ riêng.")
    state = chrome_profile.storage_state(source, profile)
    result = write_auth(Path(out or default_out()), state["cookies"])
    result["source"] = str(source)
    return result


def login(out: Path | None = None, profile_dir: Path | None = None,
          timeout: int = 600, force: bool = False) -> dict:
    """Mở Chrome thật, chờ đăng nhập, lưu phiên. Trả dict mô tả kết quả."""
    target = Path(out or default_out())
    if not force and target.is_file():
        current = check(target)
        if current.get("ok"):
            return {**current, "already_valid": True,
                    "message": "Phiên hiện có hợp lệ; không cần đăng nhập lại."}

    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import sync_playwright
    except ImportError as exc:  # pragma: no cover - thiếu thư viện
        raise RuntimeError("Chưa cài Playwright. Chạy install.bat trước.") from exc

    profile_dir = Path(profile_dir or default_profile_dir())
    profile_dir.mkdir(parents=True, exist_ok=True)
    print(f"Phiên sẽ lưu vào: {target}")
    print("Đang mở Chrome… Hãy đăng nhập Facebook trong cửa sổ vừa mở.")
    print("Xong rồi chỉ cần để đó; công cụ tự phát hiện và lưu phiên.")
    print("Ctrl+C để hủy.\n")

    with sync_playwright() as pw:
        try:
            context = pw.chromium.launch_persistent_context(
                str(profile_dir),
                channel="chrome",
                headless=False,
                viewport={"width": 1280, "height": 900},
                args=["--disable-blink-features=AutomationControlled"],
            )
        except PlaywrightError as exc:
            raise RuntimeError(
                "Không mở được Google Chrome. Kiểm tra Chrome đã cài chưa "
                f"và chạy install.bat lại. Chi tiết: {exc}") from exc

        try:
            page = context.pages[0] if context.pages else context.new_page()
            try:
                page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=60000)
            except PlaywrightError:
                # Mất mạng tạm thời vẫn có thể đăng nhập bằng cách tải lại.
                print("Chưa tải được trang đăng nhập; bạn có thể tự mở facebook.com.")

            deadline = None if timeout <= 0 else time.time() + timeout
            last_hint = time.time()
            while True:
                try:
                    cookies = context.cookies()
                except PlaywrightError:
                    raise RuntimeError("Cửa sổ Chrome đã đóng trước khi đăng nhập xong.")
                if has_login(cookies):
                    break
                if deadline is not None and time.time() > deadline:
                    raise RuntimeError(
                        f"Hết {timeout} giây mà chưa thấy đăng nhập. Chạy lại login.bat khi sẵn sàng.")
                if time.time() - last_hint >= 30:
                    last_hint = time.time()
                    print("  … vẫn đang chờ đăng nhập Facebook")
                try:
                    page.wait_for_timeout(2000)
                except PlaywrightError:
                    time.sleep(2)

            # Chờ cookie xs ổn định sau khi chuyển trang.
            try:
                page.wait_for_timeout(1500)
            except PlaywrightError:
                pass
            try:
                cookies = context.cookies()
            except PlaywrightError:
                raise RuntimeError("Cửa sổ Chrome đã đóng trước khi lưu phiên.")
            try:
                current_url = page.url
            except PlaywrightError:
                current_url = ""
            if CHECKPOINT in current_url:
                print("CẢNH BÁO: Facebook đang yêu cầu xác minh (checkpoint). "
                      "Hoàn tất xác minh trong cửa sổ Chrome rồi chạy lại login.bat.")
            result = write_auth(target, cookies)
        finally:
            try:
                context.close()
            except Exception:
                pass

    print(f"\nĐã lưu phiên: {result['output']} ({result['cookies']} cookies)")
    print("Tệp này dùng được trên máy khác khi phiên còn hiệu lực.")
    return result


LOGIN_FORM = "input[name='email'], input[name='pass'], form#login_form, form[data-testid='royal_login_form']"


def live_status(context, page) -> dict:
    """Trạng thái đăng nhập thật sau khi đã tải facebook.com trong ``page``.

    - ``logged_in``: còn c_user/xs và không có form đăng nhập
    - ``checkpoint``: Facebook yêu cầu xác minh
    - ``logged_out``: phiên đã bị huỷ (Facebook xoá cookie hoặc hiện form đăng nhập)
    """
    from playwright.sync_api import Error as PlaywrightError

    try:
        url = page.url
    except PlaywrightError:
        url = ""
    try:
        cookies = context.cookies()
    except PlaywrightError:
        cookies = []
    try:
        login_form = page.locator(LOGIN_FORM).count() > 0
    except PlaywrightError:
        login_form = False
    names = {c.get("name") for c in cookies}
    if CHECKPOINT in url:
        state = "checkpoint"
    elif has_login(cookies) and not login_form:
        state = "logged_in"
    else:
        state = "logged_out"
    return {"state": state, "url": url, "login_form": login_form,
            "has_c_user": "c_user" in names, "has_xs": "xs" in names, "cookies": cookies}


STATE_TEXT = {
    "logged_in": "CÒN ĐĂNG NHẬP — phiên trong tệp vẫn dùng được.",
    "logged_out": "ĐÃ BỊ ĐĂNG XUẤT — Facebook đã huỷ phiên này (cookie chưa hết hạn nhưng không còn hiệu lực).",
    "checkpoint": "FACEBOOK YÊU CẦU XÁC MINH (checkpoint) — hoàn tất xác minh trong cửa sổ Chrome.",
}


def _public(status: dict) -> dict:
    return {k: v for k, v in status.items() if k != "cookies"}


def open_session(out: Path | None = None, headless: bool = False, timeout: int = 600,
                 wait_close: bool = True) -> dict:
    """Mở Chrome thật bằng đúng cookies trong tệp phiên rồi kiểm tra đăng nhập.

    Có cửa sổ (mặc định): in kết quả và để Chrome mở cho người dùng tự xem.
    Nếu đã bị đăng xuất/checkpoint, người dùng đăng nhập lại ngay trong cửa sổ đó;
    công cụ tự lưu phiên mới vào tệp. Phiên còn hiệu lực cũng được lưu lại cookies
    mới nhất (Facebook hay xoay vòng ``xs``). Không in giá trị cookie.
    """
    path = Path(out or default_out())
    if not path.is_file():
        raise RuntimeError(f"Chưa có tệp phiên: {path}. Chạy login.bat để đăng nhập.")
    state = chrome_profile.read_auth_file(path)

    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        try:
            browser = pw.chromium.launch(
                channel="chrome", headless=headless,
                args=["--disable-blink-features=AutomationControlled"])
        except PlaywrightError as exc:
            raise RuntimeError(f"Không mở được Google Chrome: {exc}") from exc
        try:
            context = browser.new_context(storage_state=state,
                                          viewport=None if not headless else {"width": 1280, "height": 900})
            page = context.new_page()
            try:
                page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=60000)
                page.wait_for_timeout(3000)
            except PlaywrightError as exc:
                raise RuntimeError(f"Không tải được facebook.com: {exc}") from exc
            status = live_status(context, page)
            print(f"Tệp phiên: {path}")
            print("Kết quả:", STATE_TEXT[status["state"]])
            result = {"path": str(path), **_public(status), "saved": False}

            if status["state"] == "logged_in":
                result["saved"] = bool(write_auth(path, status["cookies"]))
            elif not headless:
                print("\nĐăng nhập lại Facebook ngay trong cửa sổ Chrome vừa mở;")
                print("công cụ tự phát hiện và lưu phiên mới. Ctrl+C để huỷ.")
                deadline = None if timeout <= 0 else time.time() + timeout
                while True:
                    try:
                        page.wait_for_timeout(2000)
                    except PlaywrightError:
                        raise RuntimeError("Cửa sổ Chrome đã đóng trước khi đăng nhập lại.")
                    status = live_status(context, page)
                    if status["state"] == "logged_in":
                        write_auth(path, status["cookies"])
                        result.update(_public(status), saved=True, relogged=True)
                        print(f"\nĐã đăng nhập lại và lưu phiên mới: {path}")
                        break
                    if deadline is not None and time.time() > deadline:
                        raise RuntimeError(f"Hết {timeout} giây mà chưa đăng nhập lại.")

            if not headless and wait_close:
                print("\nChrome vẫn mở để bạn tự kiểm tra. Đóng cửa sổ Chrome để kết thúc.")
                while True:
                    try:
                        if not browser.is_connected() or not context.pages:
                            break
                        context.pages[0].wait_for_timeout(1000)
                    except PlaywrightError:
                        break
            return result
        finally:
            try:
                browser.close()
            except Exception:
                pass


def main(argv: list[str] | None = None) -> int:
    # Bản .exe windowed (console=False) có sys.stdout = None; thay bằng stream rỗng
    # để print không làm hỏng luồng đăng nhập.
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    parser = argparse.ArgumentParser(description="Đăng nhập Facebook và lưu phiên di động")
    parser.add_argument("--check", action="store_true",
                        help="Chỉ kiểm tra tệp phiên; exit 0 nếu hợp lệ")
    parser.add_argument("--from-chrome", action="store_true",
                        help="Nhập phiên từ Chrome đang đăng nhập (đóng Chrome trước)")
    parser.add_argument("--auto", action="store_true",
                        help="Kiểm tra → nhập từ Chrome → mở Chrome đăng nhập")
    parser.add_argument("--force", action="store_true", help="Đăng nhập lại dù phiên còn hạn")
    parser.add_argument("--open", action="store_true",
                        help="Mở Chrome thật bằng phiên đã lưu để tự kiểm tra; bị đăng xuất thì đăng nhập lại ngay")
    parser.add_argument("--verify", action="store_true",
                        help="Kiểm tra thật bằng Chrome ẩn; exit 0 nếu còn đăng nhập, 2 nếu không")
    parser.add_argument("--out", default=None, help="Đường dẫn tệp phiên")
    parser.add_argument("--profile", default="Default", help="Profile Chrome khi nhập từ Chrome")
    parser.add_argument("--profile-dir", default=None, help="Thư mục profile riêng khi đăng nhập")
    parser.add_argument("--timeout", type=int, default=600,
                        help="Số giây chờ đăng nhập; 0 = chờ mãi (mặc định 600)")
    args = parser.parse_args(argv)

    out = Path(args.out) if args.out else default_out()

    if args.open or args.verify:
        try:
            result = open_session(out, headless=args.verify, timeout=args.timeout)
        except RuntimeError as exc:
            print(f"\nLỖI: {exc}")
            return 1
        except KeyboardInterrupt:
            print("\nĐã huỷ.")
            return 1
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("state") == "logged_in" else 2

    if args.check:
        health = check(out)
        print(json.dumps(health, ensure_ascii=False, indent=2))
        return 0 if health.get("ok") else 2

    if args.from_chrome:
        try:
            result = import_from_chrome(out, args.profile)
        except Exception as exc:
            print(f"LỖI: {exc}")
            print("Gợi ý: đóng hoàn toàn Chrome (kể cả khay hệ thống) rồi chạy lại, "
                  "hoặc dùng login.bat để đăng nhập trong cửa sổ riêng.")
            return 1
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    if args.auto:
        health = check(out)
        if health.get("ok"):
            print("Phiên hiện có hợp lệ — không cần đăng nhập.")
            return 0
        try:
            result = import_from_chrome(out, args.profile)
            print("Đã nhập phiên từ Chrome đang dùng.")
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0
        except Exception as exc:
            print(f"Không nhập được từ Chrome: {exc}")

    try:
        result = login(out, Path(args.profile_dir) if args.profile_dir else None,
                       timeout=args.timeout, force=args.force)
    except RuntimeError as exc:
        print(f"\nLỖI: {exc}")
        return 1
    except KeyboardInterrupt:
        print("\nĐã hủy đăng nhập.")
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
