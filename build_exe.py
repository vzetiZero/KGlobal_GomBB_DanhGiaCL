"""Bản build onedir của FFI: giao diện + engine, không kèm bí mật.

Chạy:  .venv\\Scripts\\python.exe build_exe.py
Kết quả: dist/FacebookFriendIntelligence/FacebookFriendIntelligence.exe
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NAME = "FacebookFriendIntelligence"
DIST = ROOT / "dist" / NAME

#: Thư mục mã nguồn phải có trong bundle để `pipeline.ROOT` tìm thấy.
SOURCE_DIRS = ["collectors", "ffi", "services", "ui"]
ROOT_FILES = ["main.py"]


def main() -> int:
    args = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean",
        "--onedir",
        "--windowed",
        f"--name={NAME}",
        # Playwright cần dữ liệu trình điều khiển Node.
        "--collect-all=playwright",
        # Cryptography dùng backend Rust, phải gom thư viện kèm.
        "--collect-all=cryptography",
        "--hidden-import=PySide6.QtNetwork",
        "--hidden-import=PySide6.QtSvg",
        "--hidden-import=openpyxl",
    ]
    docs = ROOT / "docs"
    if docs.is_dir():
        args += ["--add-data", f"{docs};docs"]
    args.append(str(ROOT / "main.py"))

    print("PyInstaller:", " ".join(args[1:4]), "...")
    result = subprocess.run(args, cwd=ROOT)
    if result.returncode != 0:
        print("Build thất bại")
        return result.returncode

    # Chép mã nguồn mà pipeline dùng để suy ra đường dẫn gốc.
    for folder in SOURCE_DIRS:
        src = ROOT / folder
        if src.is_dir():
            dst = DIST / folder
            if dst.exists():
                shutil.rmtree(dst)
            shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    for name in ROOT_FILES:
        src = ROOT / name
        if src.is_file():
            shutil.copy2(src, DIST / name)

    # Script hỗ trợ người dùng, không chứa bí mật.
    for name in ("README.md",):
        src = ROOT / name
        if src.is_file():
            shutil.copy2(src, DIST / name)

    print()
    print("Đã build:", DIST / f"{NAME}.exe")
    print("Bước tiếp theo: chạy build_portable.bat để thêm vilao.key và phiên .auth")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
