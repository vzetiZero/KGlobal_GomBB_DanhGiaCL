"""Điểm khởi động Facebook Friend Intelligence (PySide6)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def self_check() -> int:
    """Kiểm tra môi trường khi chạy trên máy mới; không mở giao diện.

    Chạy: FacebookFriendIntelligence.exe --self-check
    """
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    import app_paths

    info = app_paths.describe()
    try:
        from services import ai_summary

        provider = ai_summary.load_provider()
        info["api_key_usable"] = bool(provider.get("api_key"))
        info["api_key_source"] = provider.get("source", "opencode_config")
    except Exception as exc:  # pragma: no cover - chẩn đoán
        info["api_key_usable"] = False
        info["api_key_source"] = str(exc)
    info["chrome_found"] = any(
        Path(p).is_file() for p in (
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        )
    )
    info["session_ok"] = False
    info["session_reason"] = "chưa có tệp phiên"
    if app_paths.auth_file().is_file():
        try:
            from collectors import chrome_profile

            health = chrome_profile.summarize_auth_file(app_paths.auth_file())
            info["session_ok"] = bool(health.get("ok"))
            info["session_cookies"] = health.get("cookies", 0)
            info["session_reason"] = "hợp lệ" if health.get("ok") else health.get("reason", "không hợp lệ")
        except Exception as exc:  # pragma: no cover - chẩn đoán
            info["session_reason"] = str(exc)
    print(json.dumps(info, ensure_ascii=False, indent=2))
    ok = info.get("api_key_usable") and info["session_ok"] and info["chrome_found"]
    print("\nKẾT LUẬN:", "SẴN SÀNG" if ok else "THIẾU ĐIỀU KIỆN (xem các trường false ở trên)")
    return 0 if ok else 2


def ai_test() -> int:
    """Gọi thử API AI bằng dữ liệu mẫu; chứng minh key trong bản build dùng được."""
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    from services import ai_summary

    rows = [
        {"id": "1", "name": "Shop Túi Mẫu", "friends_count": 480, "followers_count": 1200,
         "reach_tier": "HIGH", "observability": "PUBLIC", "dq_score": 82, "bf_score": 74,
         "bf_coverage": 0.9, "classification": "Tiềm năng cao", "locked": False},
        {"id": "2", "name": "Cá nhân Mẫu", "friends_count": 90, "followers_count": 120,
         "reach_tier": "LOW", "observability": "LIMITED", "dq_score": 55, "bf_score": 20,
         "bf_coverage": 0.4, "classification": "Ít phù hợp", "locked": True},
    ]
    summary = {"profiles": 2, "high_reach": 1, "locked": 1, "enriched": 2}
    criteria = {"name": "Đối tác bán lẻ túi xách", "keywords": ["túi", "xách"]}
    try:
        result = ai_summary.analyze(rows, summary, criteria)
    except Exception as exc:
        print("AI LỖI:", exc)
        return 2
    print(json.dumps({k: result.get(k) for k in ("headline", "model", "usage")},
                     ensure_ascii=False, indent=2)[:1200])
    print("\nAI OK")
    return 0


def collect_test(url: str, limit: int) -> int:
    """Thu thập headless một lượng nhỏ để chứng minh bản build chạy được."""
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    import app_paths

    if not app_paths.auth_file().is_file():
        print("Thiếu tệp phiên:", app_paths.auth_file())
        return 2
    from ffi import pipeline

    out = app_paths.exports_dir() / "_selfcheck"
    result = pipeline.run(
        str(app_paths.auth_file()), url, limit=limit, enrich_limit=0,
        out_dir=out, headless=True,
        on_event=lambda kind, payload: print(kind, payload, flush=True)
        if kind in ("status", "phase") else None,
    )
    summary = result.get("summary", {})
    print(json.dumps({
        "profiles": summary.get("profiles"),
        "displayed_total": summary.get("displayed_total"),
        "complete": summary.get("complete"),
        "missing": summary.get("missing"),
        "json": result.get("json"),
    }, ensure_ascii=False, indent=2))
    return 0 if summary.get("profiles") else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Facebook Friend Intelligence")
    parser.add_argument("--report", help="Mở báo cáo JSON chỉ định")
    parser.add_argument("--self-check", action="store_true",
                        help="Kiểm tra cấu hình (key, phiên, Chrome) rồi thoát")
    parser.add_argument("--collect-test", metavar="URL",
                        help="Chạy thử thu thập headless rồi thoát (kiểm chứng bản build)")
    parser.add_argument("--ai-test", action="store_true",
                        help="Gọi thử API AI bằng dữ liệu mẫu rồi thoát")
    parser.add_argument("--login", action="store_true",
                        help="Mở Chrome để đăng nhập Facebook rồi lưu phiên (.auth/facebook.json)")
    parser.add_argument("--login-timeout", type=int, default=300,
                        help="Số giây chờ đăng nhập khi dùng --login")
    parser.add_argument("--limit", type=int, default=30, help="Giới hạn hồ sơ khi chạy thử")
    args = parser.parse_args()

    if args.self_check:
        return self_check()

    if args.login:
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
        import app_paths
        from ffi import login as login_mod

        health = login_mod.capture_login(app_paths.auth_file(), timeout_s=args.login_timeout)
        print(json.dumps(health, ensure_ascii=False, indent=2))
        if health.get("ok"):
            print(f"\nĐÃ LƯU PHIÊN: {app_paths.auth_file()}")
            return 0
        print("\nĐĂNG NHẬP THẤT BẠI:", health.get("reason"))
        return 2

    if args.ai_test:
        return ai_test()

    if args.collect_test:
        return collect_test(args.collect_test, args.limit)

    from PySide6.QtWidgets import QApplication

    from ui.main_window import MainWindow
    from ui.theme import apply_theme

    app = QApplication(sys.argv[:1])
    app.setApplicationName("Facebook Friend Intelligence")
    app.setOrganizationName("FFI")
    apply_theme(app)

    window = MainWindow()
    window.show()
    if args.report:
        window.load_path(Path(args.report))
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
