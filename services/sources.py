"""Tách dữ liệu theo profile nguồn (UID đầu vào) để không lẫn giữa các phiên.

Mỗi lần thu thập là danh sách bạn bè của MỘT người. Trước đây mọi báo cáo nằm
chung ``exports/ffi-report-<giờ>.json`` nên chạy 2-3 người khác nhau thì khó biết
tệp nào của ai. Module này:

- rút UID từ URL đầu vào (``profile.php?id=…`` → số; ``facebook.com/<tên>`` → tên),
- lưu báo cáo mới vào ``exports/uid-<UID>/ffi-<UID>-<giờ>.json``,
- lập chỉ mục mọi báo cáo (cả tệp cũ nằm phẳng trong exports) theo UID,
- gộp nhiều phiên của cùng UID (loại trùng theo ID bạn bè) và xuất theo từng UID.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, urlparse

UID_DIR_PREFIX = "uid-"
NO_UID = ""  # nhóm cho báo cáo nhập từ tệp, không có profile nguồn

#: Đoạn đường dẫn không phải tên người dùng.
_RESERVED = {"profile.php", "people", "pages", "groups", "friends", "watch", "marketplace",
             "home.php", "login", "share", "permalink.php", "story.php"}
_SAFE = re.compile(r"[^0-9A-Za-z._-]")


def source_uid(url: str | None) -> str | None:
    """UID của profile nguồn từ URL đầu vào; ``None`` nếu không nhận ra."""
    if not url:
        return None
    text = str(url).strip()
    if re.fullmatch(r"\d{5,}", text):
        return text
    if "://" not in text:
        text = "https://" + text
    parsed = urlparse(text)
    host = (parsed.hostname or "").lower()
    if not (host == "facebook.com" or host.endswith(".facebook.com")):
        return None
    query = parse_qs(parsed.query)
    parts = [p for p in parsed.path.split("/") if p]
    if parts and parts[0].lower() == "profile.php":
        value = (query.get("id") or [""])[0]
        return value if re.fullmatch(r"\d{5,}", value) else None
    if len(parts) >= 2 and parts[0].lower() == "people" and re.fullmatch(r"\d{5,}", parts[-1]):
        return parts[-1]
    if parts and parts[0].lower() not in _RESERVED:
        name = _SAFE.sub("", parts[0])
        return name.lower() or None
    return None


def safe_uid(uid: str) -> str:
    return _SAFE.sub("_", uid)[:80] or "unknown"


def uid_dir(exports_dir: Path, uid: str) -> Path:
    return Path(exports_dir) / f"{UID_DIR_PREFIX}{safe_uid(uid)}"


def report_uid(report: dict) -> str | None:
    meta = report.get("metadata") or {}
    return meta.get("source_uid") or source_uid(meta.get("profile_url"))


def report_paths(exports_dir: Path, uid: str | None, stamp: str | None = None) -> tuple[Path, Path]:
    """Đường dẫn JSON/CSV cho một phiên mới; không ghi đè tệp đã có."""
    stamp = stamp or datetime.now().strftime("%Y%m%d-%H%M%S")
    if uid:
        folder = uid_dir(exports_dir, uid)
        base = f"ffi-{safe_uid(uid)}-{stamp}"
    else:
        folder = Path(exports_dir)
        base = f"ffi-report-{stamp}"
    folder.mkdir(parents=True, exist_ok=True)
    candidate, counter = base, 2
    while (folder / f"{candidate}.json").exists():
        candidate = f"{base}-{counter}"
        counter += 1
    return folder / f"{candidate}.json", folder / f"{candidate}.csv"


# --------------------------------------------------------------------- chỉ mục
def _report_files(exports_dir: Path) -> list[Path]:
    exports_dir = Path(exports_dir)
    if not exports_dir.is_dir():
        return []
    files = [p for p in exports_dir.glob("*.json")
             if p.name.startswith(("ffi-report-", "ffi-")) and not p.name.startswith("._")]
    for folder in exports_dir.glob(f"{UID_DIR_PREFIX}*"):
        if folder.is_dir() and not folder.is_symlink():
            files.extend(p for p in folder.glob("ffi-*.json") if not p.name.startswith("._"))
    return files


def _session(path: Path) -> dict | None:
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(report, dict) or "results" not in report:
        return None
    meta = report.get("metadata") or {}
    return {
        "path": path,
        "uid": report_uid(report) or NO_UID,
        "profile_url": meta.get("profile_url") or "",
        "source_name": meta.get("source_name") or "",
        "generated_at": meta.get("generated_at") or "",
        "mtime": path.stat().st_mtime,
        "profiles": len(report.get("results") or []),
        "displayed_total": (report.get("summary") or {}).get("displayed_total"),
    }


def index(exports_dir: Path) -> list[dict]:
    """Nhóm mọi báo cáo theo UID nguồn, nhóm mới nhất đứng đầu.

    Mỗi nhóm: ``uid``, ``profile_url``, ``sessions`` (cũ → mới), ``latest``.
    Báo cáo nhập từ tệp (không có UID) gom chung vào nhóm ``uid == ""``.
    """
    groups: dict[str, dict] = {}
    for path in _report_files(exports_dir):
        session = _session(path)
        if session is None:
            continue
        group = groups.setdefault(session["uid"], {"uid": session["uid"], "sessions": []})
        group["sessions"].append(session)
    for group in groups.values():
        group["sessions"].sort(key=lambda s: (s["mtime"], s["path"].name))
        group["latest"] = group["sessions"][-1]
        group["profile_url"] = next(
            (s["profile_url"] for s in reversed(group["sessions"]) if s["profile_url"]), "")
    return sorted(groups.values(), key=lambda g: g["latest"]["mtime"], reverse=True)


def latest_report(exports_dir: Path) -> Path | None:
    groups = index(exports_dir)
    return groups[0]["latest"]["path"] if groups else None


def label(group: dict) -> str:
    """Nhãn ngắn cho danh sách chọn UID."""
    latest = group["latest"]
    when = datetime.fromtimestamp(latest["mtime"]).strftime("%d/%m %H:%M")
    name = group["uid"] or "Nhập từ tệp (không có UID)"
    total = latest.get("displayed_total")
    count = f"{latest['profiles']}/{total}" if total else str(latest["profiles"])
    return f"{name} · {count} hồ sơ · {len(group['sessions'])} phiên · {when}"


# ------------------------------------------------------------- gộp và xuất
def load(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def merge(group: dict) -> dict:
    """Gộp mọi phiên của một UID: loại trùng theo ID, phiên mới hơn thắng."""
    sessions = group["sessions"]
    base = load(sessions[-1]["path"])
    rows: dict[str, dict] = {}
    order: list[str] = []
    for session in sessions:  # cũ → mới
        for row in load(session["path"]).get("results") or []:
            key = str(row.get("id") or row.get("profile_url") or row.get("name"))
            if key not in rows:
                order.append(key)
            rows[key] = row
    results = [rows[key] for key in order]
    base["results"] = results
    meta = base.setdefault("metadata", {})
    meta["source_uid"] = group["uid"] or None
    meta["merged_sessions"] = [s["path"].name for s in sessions]
    summary = base.setdefault("summary", {})
    summary["profiles"] = len(results)
    counter: dict[str, int] = {}
    for row in results:
        counter[row.get("classification") or ""] = counter.get(row.get("classification") or "", 0) + 1
    summary["classified"] = counter
    summary["locked"] = sum(1 for r in results if r.get("locked"))
    summary["high_reach"] = sum(1 for r in results if r.get("reach_tier") == "HIGH")
    total = summary.get("displayed_total")
    if total:
        summary["missing"] = max(int(total) - len(results), 0)
        summary["complete"] = len(results) >= int(total)
    return base


def write_report(report: dict, target_base: Path, kinds: tuple[str, ...]) -> list[Path]:
    """Ghi ``report`` ra ``<target_base>.<kind>`` cho từng định dạng."""
    from ffi.pipeline import export_csv
    from services import excel_export

    target_base = Path(target_base)
    target_base.parent.mkdir(parents=True, exist_ok=True)
    written = []
    for kind in kinds:
        target = target_base.with_name(f"{target_base.name}.{kind}")
        if kind == "json":
            target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        elif kind == "csv":
            export_csv(target, report.get("results") or [])
        elif kind == "xlsx":
            temp = target.with_name(f"._{target.stem}.json")
            temp.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
            try:
                excel_export.export(temp, target)
            finally:
                temp.unlink(missing_ok=True)
        else:
            raise ValueError(f"Định dạng không hỗ trợ: {kind}")
        written.append(target)
    return written


def export_group(group: dict, out_dir: Path, kinds: tuple[str, ...] = ("xlsx", "csv", "json"),
                 merge_sessions: bool = False, stamp: str | None = None) -> list[Path]:
    """Xuất dữ liệu của một UID ra ``out_dir/ffi-<UID>-<giờ>.<kind>``."""
    report = merge(group) if merge_sessions else load(group["latest"]["path"])
    if group["uid"]:
        report.setdefault("metadata", {}).setdefault("source_uid", group["uid"])
    stamp = stamp or datetime.now().strftime("%Y%m%d-%H%M%S")
    name = safe_uid(group["uid"]) if group["uid"] else "nhap-tu-tep"
    return write_report(report, Path(out_dir) / f"ffi-{name}-{stamp}", kinds)


def export_all(exports_dir: Path, out_dir: Path, kinds: tuple[str, ...] = ("xlsx", "csv", "json"),
               merge_sessions: bool = False) -> dict[str, list[Path]]:
    """Mỗi UID một thư mục con ``out_dir/uid-<UID>/`` chứa tệp của riêng UID đó."""
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    written: dict[str, list[Path]] = {}
    for group in index(exports_dir):
        folder = uid_dir(out_dir, group["uid"]) if group["uid"] else Path(out_dir) / "nhap-tu-tep"
        written[group["uid"]] = export_group(group, folder, kinds, merge_sessions, stamp)
    return written
