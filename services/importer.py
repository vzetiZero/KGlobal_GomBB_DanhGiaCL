"""Nhập hồ sơ từ CSV/XLSX/JSON, chuẩn hóa, loại trùng và chấm điểm.

Một điểm vào duy nhất để GUI và pipeline dùng chung cấu trúc báo cáo.
Không tự đoán cột: người dùng ánh xạ hoặc dùng gợi ý có thể sửa được.
"""
from __future__ import annotations

import csv
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from services import scoring

SUPPORTED = {".csv": "csv", ".json": "json", ".xlsx": "xlsx", ".xlsm": "xlsx"}

# Tên cột gợi ý cho từng trường; người dùng vẫn sửa được trong GUI.
FIELD_ALIASES = {
    "id": {"id", "profile_id", "user_id", "uid", "facebook_id", "fbid"},
    "name": {"name", "display_name", "full_name", "tên", "ten", "ho_ten"},
    "profile_url": {"url", "profile_url", "link", "facebook_url", "href"},
    "headline": {"headline", "bio", "description", "mô_tả", "mo_ta", "gioi_thieu"},
    "work": {"work", "company", "job", "employer", "công_việc", "cong_viec", "noi_lam"},
    "city": {"city", "location", "hometown", "thành_phố", "thanh_pho", "dia_chi"},
    "followers_count": {"followers", "followers_count", "follower", "nguoi_theo_doi"},
    "friends_count": {"friends", "friends_count", "friend_count", "ban_be"},
    "business_description": {"business_description", "about", "notes", "ghi_chu"},
    "business_category": {"business_category", "category", "industry", "nganh"},
    "tagline": {"tagline", "slogan"},
}

PROFILE_URL = re.compile(r"^https://(?:www|m|web)\.facebook\.com/(?:profile\.php\?id=\d+|people/[^/?#]+/[^/?#]+|[^/?#]+)", re.I)


def detect_kind(path: Path) -> str:
    suffix = Path(path).suffix.lower()
    if suffix not in SUPPORTED:
        raise ValueError(f"Định dạng không hỗ trợ: {suffix or '(không có)'}. Dùng CSV, XLSX hoặc JSON.")
    return SUPPORTED[suffix]


def read_rows(path: Path) -> tuple[list[str], list[dict]]:
    """Trả về (danh sách cột, danh sách dòng). Không đọc toàn bộ file vào RAM khi có thể."""
    kind = detect_kind(path)
    if kind == "csv":
        for encoding in ("utf-8-sig", "utf-8", "cp1258"):
            try:
                with Path(path).open(encoding=encoding, newline="") as handle:
                    reader = csv.DictReader(handle)
                    rows = [dict(row) for row in reader]
                    return list(reader.fieldnames or []), rows
            except UnicodeDecodeError:
                continue
        raise ValueError("Không đọc được CSV; thử lưu lại với UTF-8.")
    if kind == "json":
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        if isinstance(data, dict):
            for key in ("records", "results", "profiles", "data"):
                if isinstance(data.get(key), list):
                    data = data[key]
                    break
        if not isinstance(data, list) or not data:
            raise ValueError("JSON cần một mảng hồ sơ hoặc object có 'records'/'results'.")
        columns: list[str] = []
        for row in data:
            if isinstance(row, dict):
                for key in row:
                    if key not in columns:
                        columns.append(key)
        return columns, [row for row in data if isinstance(row, dict)]
    from openpyxl import load_workbook

    workbook = load_workbook(path, read_only=True, data_only=True)
    sheet = workbook.active
    rows_iter = sheet.iter_rows(values_only=True)
    try:
        header = next(rows_iter)
    except StopIteration:
        raise ValueError("File Excel trống.")
    columns = [str(cell).strip() if cell is not None else f"col_{i}" for i, cell in enumerate(header)]
    rows = []
    for values in rows_iter:
        if values is None or all(v is None for v in values):
            continue
        rows.append({columns[i]: values[i] for i in range(min(len(columns), len(values)))})
    workbook.close()
    return columns, rows


def suggest_mapping(columns: list[str]) -> dict[str, str]:
    """Gợi ý ánh xạ cột; trả về {trường hệ thống: cột nguồn}."""
    mapping: dict[str, str] = {}
    normalized = {col: re.sub(r"[\s\-]+", "_", str(col).strip().lower()) for col in columns}
    for field, aliases in FIELD_ALIASES.items():
        for col, norm in normalized.items():
            if norm in aliases:
                mapping[field] = col
                break
    return mapping


def _clean(value) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _to_int(value) -> int | None:
    if value is None or value == "":
        return None
    text = str(value).strip().replace(",", "").replace(".", "").replace(" ", "")
    try:
        return int(text)
    except ValueError:
        return None


def normalize_row(row: dict, mapping: dict[str, str]) -> dict:
    get = lambda field: _clean(row.get(mapping.get(field, ""), "")) if field in mapping else ""
    profile_url = get("profile_url")
    user_id = re.sub(r"\D", "", get("id"))
    if not user_id and profile_url:
        match = re.search(r"[?&]id=(\d+)", profile_url)
        if match:
            user_id = match.group(1)
    if profile_url and not PROFILE_URL.match(profile_url):
        profile_url = ""
    return {
        "id": user_id,
        "name": get("name"),
        "profile_url": profile_url,
        "headline": get("headline"),
        "work": get("work"),
        "city": get("city"),
        "tagline": get("tagline"),
        "business_description": get("business_description") or get("headline"),
        "business_category": get("business_category") or get("work"),
        "followers_count": _to_int(row.get(mapping.get("followers_count", ""))),
        "friends_count": _to_int(row.get(mapping.get("friends_count", ""))),
    }


def dedupe(records: list[dict]) -> tuple[list[dict], int]:
    """Ưu tiên ID, sau đó URL chuẩn hóa. Không dùng tên đơn lẻ làm khóa."""
    seen: dict[str, dict] = {}
    duplicates = 0
    for record in records:
        key = record["id"] or record["profile_url"].split("?")[0].rstrip("/") or ""
        if not key:
            key = f"anonymous:{len(seen)}"
        if key in seen:
            duplicates += 1
            existing = seen[key]
            for field, value in record.items():
                if not existing.get(field) and value:
                    existing[field] = value
            continue
        seen[key] = dict(record)
    return list(seen.values()), duplicates


def validate(records: list[dict]) -> list[dict]:
    """Phân biệt lỗi (không dùng được) và thiếu dữ liệu (vẫn dùng được)."""
    issues = []
    for index, record in enumerate(records):
        if not record["name"]:
            issues.append({"row": index + 2, "level": "error", "field": "name", "message": "Thiếu tên hiển thị"})
        if not record["id"] and not record["profile_url"]:
            issues.append({"row": index + 2, "level": "error", "field": "identity",
                           "message": "Không có ID hoặc URL hợp lệ để nhận diện"})
        if not record["business_description"]:
            issues.append({"row": index + 2, "level": "warning", "field": "business_description",
                           "message": "Thiếu mô tả nghề nghiệp — Business Fit sẽ chưa xác định"})
    return issues


def build_report(records: list[dict], source_name: str, duplicates: int, issues: list[dict],
                 criteria: dict | None = None, source_reliability: float = 60.0,
                 meta_extra: dict | None = None) -> dict:
    results = []
    for record in records:
        signals = {
            "friends_count": record.get("friends_count"),
            "followers_count": record.get("followers_count"),
            "mutual_friend_labels": None,
            "headline": record.get("headline"),
            "work": [record["work"]] if record.get("work") else [],
            "locked": False,
        }
        analysis = scoring.analyze(record, criteria, source_reliability, signals)
        results.append({
            "id": record["id"], "name": record["name"], "profile_url": record["profile_url"],
            "friends_count": record.get("friends_count"),
            "followers_count": record.get("followers_count"),
            "mutual_labels": None,
            "headline": record.get("headline") or "",
            "work": record.get("work") or "",
            "city": record.get("city") or "",
            "locked": False,
            "reach_score": analysis.signals["reach_score"],
            "reach_tier": analysis.reach_tier,
            "reach_label": analysis.reach_label,
            "network_score": analysis.signals["network_score"],
            "interaction_score": analysis.signals["interaction_score"],
            "signal_coverage": analysis.signals["signal_coverage"],
            "observability": analysis.observability,
            "observability_label": analysis.observability_label,
            "dq_score": analysis.dq_score,
            "bf_score": analysis.bf_score,
            "bf_coverage": analysis.coverage,
            "classification": analysis.label,
            "reason": analysis.reason,
            "scoring_version": scoring.SCORING_VERSION,
        })
    summary = {
        "profiles": len(results),
        "duplicates": duplicates,        "valid": sum(1 for r in results if r["id"] or r["profile_url"]),
        "classified": {},
        "reach_tiers": {},
        "observability": {},
        "locked": 0,
        "with_followers": sum(1 for r in results if r["followers_count"] is not None),
        "high_reach": sum(1 for r in results if r["reach_tier"] == "HIGH"),
        "enriched": sum(1 for r in results if r["signal_coverage"] > 0),
        "issues": {"error": sum(1 for i in issues if i["level"] == "error"),
                   "warning": sum(1 for i in issues if i["level"] == "warning")},
    }
    for key in ("classification", "reach_tier", "observability"):
        counter: dict[str, int] = {}
        bucket = {"classification": "classified", "reach_tier": "reach_tiers", "observability": "observability"}[key]
        for row in results:
            counter[row[key]] = counter.get(row[key], 0) + 1
        summary[bucket] = counter
    meta = {
        "source": "import",
        "source_name": source_name,
        "profile_url": (meta_extra or {}).get("profile_url", ""),
        "title": (meta_extra or {}).get("title", ""),
        "started_at": (meta_extra or {}).get("started_at", ""),
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "criteria": criteria or {},
        "enriched": summary["enriched"],
        "scoring_version": scoring.SCORING_VERSION,
        "health": (meta_extra or {}).get("health", {}),
        "import": {"rows": len(records) + duplicates, "duplicates": duplicates, "issues": len(issues)},
    }
    return {"metadata": meta, "summary": summary, "results": results, "errors": issues}


def import_file(path: Path, mapping: dict[str, str] | None = None,
                criteria: dict | None = None, source_reliability: float = 60.0) -> dict:
    columns, rows = read_rows(Path(path))
    mapping = mapping or suggest_mapping(columns)
    required = {"name"}
    if not required & set(mapping):
        raise ValueError("Cần ánh xạ ít nhất cột tên hiển thị.")
    records = [normalize_row(row, mapping) for row in rows]
    unique, duplicates = dedupe(records)
    # Giữ cả lỗi: người dùng cần biết dòng nào bị loại và vì sao.
    issues = validate(unique)
    usable = [r for r in unique if r["name"] and (r["id"] or r["profile_url"])]
    dropped = len(unique) - len(usable)
    report = build_report(usable, Path(path).name, duplicates, issues, criteria, source_reliability)
    report["metadata"]["columns"] = columns
    report["metadata"]["mapping"] = mapping
    report["metadata"]["dropped_rows"] = dropped
    return report


def save_report(report: dict, exports_dir: Path) -> Path:
    exports_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = exports_dir / f"ffi-report-{stamp}.json"
    counter = 2
    while target.exists():
        target = exports_dir / f"ffi-report-{stamp}-{counter}.json"
        counter += 1
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return target
