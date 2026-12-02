"""Quản lý dữ liệu hồ sơ đã lưu trong thư mục exports (thống kê, xoá toàn bộ).

Chỉ đụng tới tệp do ứng dụng tạo trong ``exports``: báo cáo ``*.json``,
``*.csv``, ``*.xlsx``/``*.xls``, tệp tạm ``._*``, thư mục ``_selfcheck`` và các
thư mục theo profile nguồn ``uid-<UID>``.
Không xoá ``.gitkeep``, không xoá phiên đăng nhập ``.auth`` hay cấu hình khác,
và không đụng tới tệp người dùng đã xuất ra ngoài thư mục exports.
"""
from __future__ import annotations

import shutil
from pathlib import Path

DATA_SUFFIXES = {".json", ".csv", ".xlsx", ".xls"}
DATA_DIRS = {"_selfcheck"}
KEEP = {".gitkeep"}
#: Thư mục dữ liệu theo profile nguồn (services.sources.UID_DIR_PREFIX).
UID_PREFIX = "uid-"


def _is_data_file(path: Path) -> bool:
    if path.name in KEEP or not path.is_file():
        return False
    return path.suffix.lower() in DATA_SUFFIXES or path.name.startswith("._")


def data_entries(exports_dir: Path) -> list[Path]:
    """Các tệp/thư mục dữ liệu sẽ bị xoá (chỉ cấp đầu của exports)."""
    exports_dir = Path(exports_dir)
    if not exports_dir.is_dir():
        return []
    entries = []
    for path in sorted(exports_dir.iterdir()):
        if path.is_symlink():
            continue  # không theo liên kết ra ngoài thư mục exports
        if path.is_dir() and (path.name in DATA_DIRS or path.name.startswith(UID_PREFIX)):
            entries.append(path)
        elif _is_data_file(path):
            entries.append(path)
    return entries


def _size(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def stats(exports_dir: Path) -> dict:
    """Số báo cáo, số tệp và dung lượng dữ liệu đang lưu."""
    entries = data_entries(exports_dir)
    reports = [p for p in entries if p.is_file() and p.name.startswith("ffi-")
               and p.suffix.lower() == ".json"]
    for folder in entries:
        if folder.is_dir() and folder.name.startswith(UID_PREFIX):
            reports.extend(folder.glob("ffi-*.json"))
    files = sum(1 if p.is_file() else sum(1 for q in p.rglob("*") if q.is_file())
                for p in entries)
    return {
        "reports": len(reports),
        "files": files,
        "bytes": sum(_size(p) for p in entries),
        "path": str(Path(exports_dir)),
    }


def clear_all(exports_dir: Path) -> dict:
    """Xoá vĩnh viễn toàn bộ dữ liệu trong exports. Trả về số mục đã xoá và lỗi."""
    removed, errors = 0, []
    for path in data_entries(exports_dir):
        try:
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()
            removed += 1
        except OSError as exc:  # tệp đang mở trong Excel, không có quyền...
            errors.append(f"{path.name}: {exc}")
    return {"removed": removed, "errors": errors}


def human_size(num: int) -> str:
    size = float(num)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{num} B"
