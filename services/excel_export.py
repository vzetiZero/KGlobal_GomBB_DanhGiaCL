"""Xuất báo cáo FFI ra Excel 5 sheet theo SRS."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

HEADER_FILL = PatternFill("solid", fgColor="243B53")
HEADER_FONT = Font(bold=True, color="FFFFFF")


def _safe(value):
    """Chặn Excel formula injection cho mọi giá trị chuỗi."""
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def _sheet(workbook, title, headers, rows):
    sheet = workbook.create_sheet(title)
    sheet.append(headers)
    for row in rows:
        sheet.append([_safe(value) for value in row])
    sheet.freeze_panes = "A2"
    if sheet.max_row > 1:
        sheet.auto_filter.ref = sheet.dimensions
    for cell in sheet[1]:
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center")
    for column in sheet.columns:
        length = max((len(str(c.value or "")) for c in column), default=10)
        sheet.column_dimensions[get_column_letter(column[0].column)].width = min(max(length + 2, 12), 48)
    return sheet


def export(report_path: Path, output_path: Path) -> Path:
    data = json.loads(Path(report_path).read_text(encoding="utf-8"))
    meta = data.get("metadata", {})
    summary = data.get("summary", {})
    results = data.get("results", [])
    ai = meta.get("ai_summary") or {}

    workbook = Workbook()
    overview = workbook.active
    overview.title = "Summary"
    overview_rows = [
        ("Hồ sơ gốc", meta.get("profile_url", "")),
        ("Tiêu đề trang", meta.get("title", "")),
        ("Thu thập lúc", meta.get("started_at", "")),
        ("Báo cáo tạo lúc", meta.get("generated_at", "")),
        ("Nguồn dữ liệu", meta.get("source", "")),
        ("Số hồ sơ", summary.get("profiles", len(results))),
        ("Đã làm giàu", summary.get("enriched", 0)),
        ("Tầm ảnh hưởng cao", summary.get("high_reach", 0)),
        ("Quan sát tốt", summary.get("observability", {}).get("OPEN", 0)),
        ("Hạn chế thông tin", summary.get("observability", {}).get("LIMITED", 0)),
        ("Bị khóa", summary.get("locked", 0)),
        ("Có điểm phù hợp", sum(1 for r in results if r.get("bf_score") is not None)),
        ("Phiên bản chấm điểm", meta.get("scoring_version", "")),
        ("Xuất lúc", datetime.now(timezone.utc).isoformat(timespec="seconds")),
    ]
    overview.append(["Chỉ số", "Giá trị"])
    for name, value in overview_rows:
        overview.append([_safe(name), _safe(value)])
    for cell in overview[1]:
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
    overview.column_dimensions["A"].width = 30
    overview.column_dimensions["B"].width = 70

    _sheet(workbook, "Profiles", [
        "Profile ID", "Tên hiển thị", "Profile URL", "Bạn bè", "Người theo dõi",
        "Mô tả công khai", "Công việc", "Thành phố", "Tầm ảnh hưởng", "Mức quan sát",
    ], [
        (r.get("id"), r.get("name"), r.get("profile_url"), r.get("friends_count"),
         r.get("followers_count"), r.get("headline"), r.get("work"), r.get("city"),
         r.get("reach_label"), r.get("observability_label"))
        for r in results
    ])

    _sheet(workbook, "Analysis", [
        "Profile ID", "Tên", "DQ", "BF", "Độ phủ BF", "Điểm tiếp cận", "Điểm mạng lưới",
        "Điểm tương tác", "Phân loại", "Lý do", "Phiên bản chấm điểm",
    ], [
        (r.get("id"), r.get("name"), r.get("dq_score"), r.get("bf_score"), r.get("bf_coverage"),
         r.get("reach_score"), r.get("network_score"), r.get("interaction_score"),
         r.get("classification"), r.get("reason"), r.get("scoring_version"))
        for r in results
    ])

    _sheet(workbook, "Import_Errors", ["Profile ID", "Tên", "Vấn đề", "Ghi chú"], [
        (r.get("id"), r.get("name"), "Không đủ dữ liệu đánh giá", r.get("reason"))
        for r in results if r.get("bf_score") is None
    ])

    criteria = meta.get("criteria", {})
    _sheet(workbook, "Criteria", ["Tham số", "Giá trị"], [
        ("Tên chiến dịch", criteria.get("name", "")),
        ("Từ khoá", ", ".join(criteria.get("keywords", []))),
        ("Danh mục", ", ".join(criteria.get("categories", []))),
        ("Điều khoản hợp tác", ", ".join(criteria.get("partnership_terms", []))),
        ("Ngưỡng Strong", "DQ ≥ 80 và BF ≥ 80"),
        ("Ngưỡng Potential", "DQ ≥ 60 và BF ≥ 65"),
        ("Độ phủ tối thiểu", "50%"),
        ("Trọng số DQ", "C 35% · V 30% · R 20% · S 15%"),
        ("Trọng số BF", "Liên quan 35% · Hợp tác 30% · Nhu cầu 20% · Bằng chứng 15%"),
    ])

    if ai:
        ai_rows: list[tuple] = [("Mô hình", f"{ai.get('model', '')}")]
        ai_rows.append(("Tổng hợp", ai.get("summary", "")))
        for group in ai.get("groups", []):
            ai_rows.append((f"Nhóm: {group.get('label')}", f"{group.get('count')} hồ sơ · {group.get('criteria')}"))
        for title, key in (("Nhận định", "observations"), ("Chưa chứng minh", "cautions"),
                           ("Hành động tiếp theo", "next_actions")):
            for item in ai.get(key, []):
                ai_rows.append((title, item))
        _sheet(workbook, "AI_Summary", ["Hạng mục", "Nội dung"], ai_rows)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(output_path)
    return output_path


if __name__ == "__main__":
    import sys
    source = Path(sys.argv[1])
    target = source.with_suffix(".xlsx")
    print(export(source, target))
