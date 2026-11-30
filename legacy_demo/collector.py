"""Isolated collector process. stdout contains JSON events, never raw exceptions."""
from __future__ import annotations

import argparse
import importlib.metadata
import json
import logging
import sys
from pathlib import Path

from core import collect, demo_records, parse_profile, utc_now


def emit(event: dict) -> None:
    print(json.dumps(event, ensure_ascii=True), flush=True)


def describe_error(exc: Exception) -> tuple[str, str]:
    name = type(exc).__name__
    if name in {"LoginRequired", "InvalidCookies", "LoginError"}:
        return "authentication_required", "Cần xác thực lại; kiểm tra file cookies cục bộ."
    if name in {"TemporarilyBanned", "AccountDisabled"}:
        return "access_restricted", "Facebook hạn chế truy cập; tác vụ đã dừng."
    if name in {"Timeout", "ReadTimeout", "ConnectTimeout", "ConnectionError", "HTTPError", "SSLError"}:
        return "network_error", "Lỗi kết nối hoặc HTTP; chưa thể xác nhận khả năng truy cập danh sách."
    if isinstance(exc, (ImportError, ModuleNotFoundError)):
        return "dependency_error", "Thiếu hoặc lỗi phụ thuộc. Cài requirements.txt trong môi trường .venv riêng."
    if isinstance(exc, (FileNotFoundError, PermissionError)):
        return "configuration_error", "Không đọc được file cookies đã chọn."
    return "extraction_error", f"Không trích xuất được dữ liệu ({name}); có thể thư viện không còn tương thích."


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["demo", "live", "browser"], default="demo")
    parser.add_argument("--url", required=True)
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--cookies", default="")
    parser.add_argument("--timeout", type=int, default=20)
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    try:
        account, canonical = parse_profile(args.url)
        if not 1 <= args.limit <= 5000 or not 5 <= args.timeout <= 120:
            raise ValueError("Giới hạn hoặc timeout không hợp lệ.")
    except ValueError:
        emit({"type": "error", "status": "configuration_error", "message": "URL, giới hạn hoặc timeout không hợp lệ."})
        return 2
    version = "not_installed"
    try:
        version = importlib.metadata.version("facebook-scraper")
    except importlib.metadata.PackageNotFoundError:
        pass
    emit({"type": "started", "metadata": {
        "schema_version": 1, "started_at": utc_now(), "profile_url": canonical,
        "mode": args.mode, "is_demo": args.mode == "demo", "requested_limit": args.limit,
        "python_version": sys.version.split()[0], "scraper_version": version,
        "completeness": "unverified", "status": "running",
    }})
    try:
        if args.mode == "browser":
            from browser_collector import run_browser
            summary = run_browser(account, canonical, args.limit, emit)
            emit({"type": "finished", "summary": summary})
            return 0
        if args.mode == "demo":
            records = demo_records()
        else:
            import facebook_scraper

            facebook_scraper.unset_cookies()
            cookies = None
            if args.cookies:
                cookies = str(Path(args.cookies).resolve(strict=True))
            # Stream friends directly: get_profile() buffers and makes unrelated requests.
            records = facebook_scraper.get_friends(account, cookies=cookies, timeout=args.timeout, friends=args.limit)
        summary = collect(records, args.limit, args.mode, args.mode == "demo", emit)
        emit({"type": "finished", "summary": {**summary, "finished_at": utc_now()}})
        return 0
    except Exception as exc:
        status, message = describe_error(exc)
        emit({"type": "error", "status": status, "message": message})
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
