"""Thêm đường dẫn tài nguyên cho bản build và kiểm tra sức khoẻ khi khởi động.

Khi chạy dạng exe, ``__file__`` nằm trong ``_internal``. Mọi đường dẫn dữ liệu
phải trỏ về thư mục chứa ``.exe`` để tìm ``vilao.key`` và ``.auth`` cạnh đó.
"""
from __future__ import annotations

import sys
from pathlib import Path


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def app_dir() -> Path:
    """Thư mục gốc người dùng thấy: nơi chứa .exe, hoặc gốc mã nguồn."""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def data_dir() -> Path:
    """Thư mục chứa tài nguyên chỉ đọc (docs, module .py đi kèm)."""
    if is_frozen():
        # PyInstaller onedir: tài nguyên --add-data nằm trong _internal.
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
        return base
    return Path(__file__).resolve().parent


def config_dir() -> Path:
    """Nơi đặt file cấu hình người dùng: .auth, vilao.key, exports, logs."""
    root = app_dir()
    root.mkdir(parents=True, exist_ok=True)
    return root


def auth_file() -> Path:
    return config_dir() / ".auth" / "facebook.json"


def api_key_file() -> Path:
    return config_dir() / "vilao.key"


def exports_dir() -> Path:
    path = config_dir() / "exports"
    path.mkdir(parents=True, exist_ok=True)
    return path


def describe() -> dict:
    """Thông tin để hiển thị trong log, không chứa bí mật."""
    return {
        "frozen": is_frozen(),
        "app_dir": str(app_dir()),
        "api_key_found": api_key_file().is_file(),
        "auth_file_found": auth_file().is_file(),
        "exports_dir": str(exports_dir()),
    }
