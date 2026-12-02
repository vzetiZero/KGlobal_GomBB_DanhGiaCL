"""Pipeline: Chrome profile → thu thập bạn bè → làm giàu → chấm điểm → báo cáo.

Chạy thực tế:
    python -m ffi.pipeline --chrome-copy "<bản sao profile>" --url <profile> --enrich all

Không in giá trị cookies. Mọi bước ghi lại nguồn và thời điểm.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parents[1]

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
try:
    from app_paths import exports_dir as _exports_dir
except Exception:  # pragma: no cover - fallback khi chạy rời
    _exports_dir = None

from collectors import chrome_profile, friends_collector, profile_signals  # noqa: E402
from services import scoring, sources  # noqa: E402

DEFAULT_CRITERIA = {
    "name": "Đối tác bán lẻ túi xách – phụ kiện",
    "keywords": ["túi", "xách", "ví", "phụ kiện", "fashion", "thời trang", "bán buôn"],
    "categories": ["retail", "bán lẻ", "thời trang"],
    "partnership_terms": ["hợp tác", "đối tác", "bán buôn", "sỉ", "wholesale"],
    "need_terms": ["cần tìm", "tìm đối tác", "cần nhập", "tìm nguồn"],
}


#: Đọc chỉ số toàn bộ bạn bè quét được trên profile (khớp số bạn bè thực tế).
ENRICH_ALL = -1
#: Thời gian trung bình mở một hồ sơ để đọc chỉ số (giây), dùng để ước tính.
SECONDS_PER_PROFILE = 2.5
#: Số luồng đọc chỉ số chạy song song với bước quét (0 = tuần tự như cũ).
DEFAULT_ENRICH_WORKERS = 2


def resolve_enrich(enrich_limit: int | None, collected: int) -> int:
    """Số hồ sơ sẽ đọc chỉ số. ``None``/âm = toàn bộ bạn bè quét được."""
    if enrich_limit is None or enrich_limit < 0:
        return collected
    return min(enrich_limit, collected)


def parse_enrich(value: str) -> int:
    """Tham số --enrich: số nguyên ≥ 0, hoặc ``all`` = toàn bộ bạn bè quét được."""
    text = str(value).strip().lower()
    if text in ("all", "tat-ca", "-1"):
        return ENRICH_ALL
    number = int(text)
    if number < 0:
        raise argparse.ArgumentTypeError("--enrich phải ≥ 0 hoặc 'all'")
    return number


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def export_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = ["id", "name", "profile_url", "friends_count", "followers_count", "mutual_labels",
              "headline", "work", "city", "reach_tier", "reach_label",
              "reach_score", "network_score", "interaction_score", "signal_coverage",
              "observability", "observability_label",
              "dq_score", "bf_score", "bf_coverage", "classification", "reason", "locked"]
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            safe = {}
            for key in fields:
                value = row.get(key, "")
                if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
                    value = "'" + value
                safe[key] = value
            writer.writerow(safe)


def run(chrome_copy: str, profile_url: str, limit: int, enrich_limit: int | None,
        out_dir: Path, criteria: dict | None = None, headless: bool = False,
        on_event: Callable[[str, dict], None] | None = None,
        target_override: int | None = None,
        control=None, enrich_workers: int = DEFAULT_ENRICH_WORKERS,
        idle_rounds: int | None = None) -> dict:
    """Chạy toàn bộ pipeline.

    ``enrich_workers`` ≥ 1: đọc chỉ số song song với bước quét — mỗi bạn bè vừa
    tìm thấy vào hàng đợi, N luồng (mỗi luồng một Chrome) xử lý ngay. 0 = quét
    xong toàn bộ rồi mới đọc chỉ số tuần tự trong một Chrome (cách cũ).

    ``enrich_limit``: số hồ sơ mở đọc chỉ số; ``ENRICH_ALL`` (-1) hoặc ``None``
    = toàn bộ bạn bè quét được trên profile, 0 = bỏ qua bước đọc chỉ số.

    ``on_event(kind, payload)`` phát tiến trình ngay khi có dữ liệu:
    - ``("status", {"message": str})``
    - ``("friend", {"id", "name", "index", "total_hint"})``
    - ``("enrich", {"index", "total", "name", "friends", "followers", "locked",
      "worker", "pending", "scanning"})`` — ``total`` tăng dần khi đang quét song song
    - ``("phase", {"name": str, "percent": int})``
    """
    def emit(kind: str, payload: dict) -> None:
        if on_event:
            try:
                on_event(kind, payload)
            except Exception:
                pass

    criteria = criteria or DEFAULT_CRITERIA
    state, health = chrome_profile.load_session(chrome_copy)
    if not health.get("has_login"):
        raise RuntimeError("Bản sao profile không có cookies đăng nhập Facebook (c_user/xs).")

    emit("phase", {"name": "Đang thu thập danh sách bạn bè", "percent": 5})

    enrich_all = enrich_limit is None or enrich_limit < 0
    names: dict[str, str] = {}
    pool = None
    if enrich_workers and enrich_limit != 0:
        from collectors.enrich_pool import EnrichPool

        def enriched_live(row: dict, done: int, info: dict) -> None:
            total = info["submitted"]
            emit("enrich", {
                "index": done, "total": total,
                "name": names.get(row.get("id"), row.get("id", "")),
                "friends": row.get("friends_count"),
                "followers": row.get("followers_count"),
                "locked": bool(row.get("locked")),
                "worker": info["worker"], "pending": info["pending"],
                "scanning": not info["closed"],
            })
            if info["closed"]:
                percent = 45 + int(45 * done / max(total, 1))
                emit("phase", {"name": f"Đọc chỉ số {done}/{total} · còn {info['pending']} trong hàng đợi",
                               "percent": percent})

        pool = EnrichPool(
            state, workers=enrich_workers, headless=headless,
            max_items=limit if enrich_all else min(enrich_limit, limit),
            on_found=enriched_live,
            on_status=lambda message: emit("status", {"message": message}),
            control=control,
        ).start()

    def friend_found(record: dict, index: int) -> None:
        names[record.get("id", "")] = record.get("name", "")
        emit("friend", {"id": record.get("id", ""), "name": record.get("name", ""),
                        "index": index, "total_hint": limit})
        if pool is not None:
            pool.submit(record.get("id", ""), record.get("link", ""))

    try:
        collected = friends_collector.collect_friends(
            profile_url, state, limit=limit, headless=headless,
            on_found=friend_found,
            on_status=lambda message: emit("status", {"message": message}),
            on_total=lambda total: emit("total", {"displayed_total": total}),
            target_override=target_override,
            control=control,
            idle_rounds=idle_rounds or friends_collector.DEFAULT_IDLE_ROUNDS,
        )
    except BaseException:
        if pool is not None:
            pool.cancel()
            pool.join(timeout=30)
        raise
    records = collected["records"]
    meta = collected["metadata"]
    if control is not None and control.is_stopped:
        emit("status", {"message": "Người dùng đã dừng — tạo báo cáo từ dữ liệu đã thu"})
    if meta.get("displayed_total"):
        emit("status", {"message":
                        f"Facebook hiển thị {meta['displayed_total']} bạn bè; "
                        f"đã lấy {len(records)} hồ sơ",
                        "displayed_total": meta["displayed_total"]})
    emit("phase", {"name": f"Đã có {len(records)} hồ sơ — chuẩn bị đọc chỉ số", "percent": 45})

    enrich_limit = resolve_enrich(None if enrich_all else enrich_limit, len(records))
    if pool is not None:
        # Hàng đợi đã chạy song song trong lúc quét: chỉ còn phần đuôi.
        for record in records[:enrich_limit]:
            names.setdefault(record["id"], record.get("name", ""))
            pool.submit(record["id"], record.get("link", ""))  # bù hồ sơ chưa vào hàng đợi
        pool.close()
        left = pool.pending
        if enrich_limit:
            minutes = max(1, round(left * SECONDS_PER_PROFILE / max(pool.workers, 1) / 60))
            emit("status", {"message": f"Quét xong {len(records)} bạn bè; đã đọc chỉ số {pool.done}, "
                                       f"còn {left} trong hàng đợi ({pool.workers} luồng, ~{minutes} phút)",
                            "enrich_total": left})
        while not pool.join(timeout=1.0):
            pass
        for error in pool.errors:
            emit("status", {"message": f"Cảnh báo đọc chỉ số: {error}"})
        by_id = {row["id"]: row for row in pool.ordered([r["id"] for r in records])}
        loaded = [{**record, "signals": by_id.get(record["id"], {})} for record in records]
        enrich_limit = len(by_id)
    elif enrich_limit:
        minutes = max(1, round(enrich_limit * SECONDS_PER_PROFILE / 60))
        scope = "toàn bộ bạn bè quét được" if enrich_all else "theo cấu hình"
        emit("status", {"message": f"Đọc chỉ số {enrich_limit}/{len(records)} hồ sơ ({scope}), "
                                   f"ước tính ~{minutes} phút",
                        "enrich_total": enrich_limit})

    if pool is None and enrich_limit:
        # Cách cũ (enrich_workers=0): quét xong rồi đọc tuần tự trong một Chrome.
        loaded = []
        pairs = [(r["id"], r["link"]) for r in records[:enrich_limit]]
        total = len(pairs)

        def enriched(row: dict, index: int) -> None:
            emit("enrich", {
                "index": index, "total": total,
                "name": next((r["name"] for r in records if r["id"] == row.get("id")), row.get("id", "")),
                "friends": row.get("friends_count"),
                "followers": row.get("followers_count"),
                "locked": bool(row.get("locked")),
            })
            percent = 45 + int(45 * index / max(total, 1))
            emit("phase", {"name": f"Đọc chỉ số {index}/{total}", "percent": percent})

        enriched_rows = profile_signals.enrich(
            pairs, state, limit=enrich_limit, headless=headless,
            on_found=enriched,
            on_status=lambda message: emit("status", {"message": message}),
            control=control,
        )
        by_id = {item["id"]: item for item in enriched_rows}
        for record in records:
            loaded.append({**record, "signals": by_id.get(record["id"], {})})
    elif pool is None:
        loaded = [{**r, "signals": {}} for r in records]

    emit("phase", {"name": "Đang chấm điểm và tạo báo cáo", "percent": 92})

    results = []
    for item in loaded:
        signals = item.get("signals") or {}
        record = {
            "id": item["id"], "display_name": item["name"],
            "profile_url": item["link"],
            "business_category": " · ".join(signals.get("work") or []),
            # Chỉ headline và công việc là bằng chứng nghiệp vụ; học vấn/thành phố
            # vẫn dùng cho chất lượng dữ liệu nhưng không tạo Business Fit.
            "business_description": " · ".join(part for part in (
                signals.get("headline"), " · ".join(signals.get("work") or [])) if part),
            "tagline": signals.get("city") or "",
            "education_text": " · ".join(signals.get("education") or []),
            "applicable_fields": {"display_name", "profile_url", "business_category", "business_description"},
        }
        analysis = scoring.analyze(record, criteria, source_reliability=70, signals=signals)
        results.append({
            "id": item["id"], "name": item["name"], "profile_url": item["link"],
            "friends_count": signals.get("friends_count"),
            "followers_count": signals.get("followers_count"),
            "mutual_labels": signals.get("mutual_friend_labels"),
            "headline": signals.get("headline") or "",
            "work": " · ".join(signals.get("work") or []),
            "city": signals.get("city") or "",
            "locked": bool(signals.get("locked")),
            "reach_score": analysis.signals["reach_score"],
            "reach_tier": analysis.reach_tier,
            "reach_label": analysis.reach_label,
            "network_score": analysis.signals["network_score"],
            "interaction_score": analysis.signals["interaction_score"],
            "signal_coverage": analysis.signals["signal_coverage"],
            "observability": analysis.observability,
            "observability_label": analysis.observability_label,
            "dq_score": analysis.dq_score, "bf_score": analysis.bf_score,
            "bf_coverage": analysis.coverage, "classification": analysis.label,
            "reason": analysis.reason, "scoring_version": scoring.SCORING_VERSION,
        })

    # Mỗi profile nguồn một thư mục riêng: exports/uid-<UID>/ffi-<UID>-<giờ>.json
    uid = sources.source_uid(profile_url)
    report = {
        "metadata": {**meta, "source_uid": uid, "generated_at": now(), "health": health,
                     "criteria": criteria, "enriched": enrich_limit,
                     "enrich_mode": "all" if enrich_all else "fixed",
                     "enrich_workers": pool.workers if pool is not None else 0,
                     "scoring_version": scoring.SCORING_VERSION},
        "summary": summarize(results),
        "results": results,
        "errors": [],  # enrich failures are stored per-row in the raw JSON when present
    }
    report["summary"]["displayed_total"] = meta.get("displayed_total")
    report["summary"]["complete"] = meta.get("complete", False)
    report["summary"]["missing"] = meta.get("missing")
    json_path, csv_path = sources.report_paths(out_dir, uid)
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    export_csv(csv_path, results)
    emit("phase", {"name": "Đã lưu báo cáo", "percent": 100})
    return {"summary": report["summary"], "json": str(json_path), "csv": str(csv_path),
            "source_uid": uid}


def summarize(results: list[dict]) -> dict:
    from collections import Counter

    labels = Counter(r["classification"] for r in results)
    reach = Counter(r["reach_tier"] for r in results)
    obs = Counter(r["observability"] for r in results)
    return {
        "profiles": len(results),
        "classified": {k: v for k, v in labels.items()},
        "reach_tiers": {k: v for k, v in reach.items()},
        "observability": {k: v for k, v in obs.items()},
        "locked": sum(1 for r in results if r["locked"]),
        "with_followers": sum(1 for r in results if r["followers_count"] is not None),
        "high_reach": sum(1 for r in results if r["reach_tier"] == "HIGH"),
        "enriched": sum(1 for r in results if r["signal_coverage"] > 0),
    }


def main() -> int:
    # Khi stdout bị chuyển hướng (pipe, log, Task Scheduler) Windows dùng cp1252:
    # in tiếng Việt / tên hồ sơ sẽ UnicodeEncodeError sau khi đã thu thập xong.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    parser = argparse.ArgumentParser(description="FFI live pipeline")
    parser.add_argument("--chrome-copy", required=True, help="Bản sao thư mục User Data của Chrome, hoặc tệp .json phiên đã xuất")
    parser.add_argument("--url", required=True)
    parser.add_argument("--limit", type=int, default=3000)
    parser.add_argument("--enrich", type=parse_enrich, default=ENRICH_ALL,
                        help="Số hồ sơ mở đọc chỉ số; 'all' (mặc định) = toàn bộ bạn bè quét được, 0 = bỏ qua")
    parser.add_argument("--out", default=str(ROOT / "exports"))
    parser.add_argument("--headless", action="store_true",
                        help="Chạy Chrome ẩn, không hiện cửa sổ")
    parser.add_argument("--ai", action="store_true", help="Tạo tổng hợp AI sau khi thu thập")
    parser.add_argument("--ai-model", default="gpt-6.2-astra")
    parser.add_argument("--target", type=int, default=None,
                        help="Tổng số bạn bè kỳ vọng khi trang không hiển thị rõ")
    parser.add_argument("--idle-rounds", type=int, default=None,
                        help="Số vòng cuộn liên tiếp không có bạn bè mới thì dừng quét (mặc định 20)")
    parser.add_argument("--workers", type=int, default=DEFAULT_ENRICH_WORKERS,
                        help="Số luồng đọc chỉ số song song với bước quét (0 = tuần tự, tối đa 4)")
    parser.add_argument("--devtools-port", type=int, default=None, metavar="PORT",
                        help="Mở cổng CDP 127.0.0.1:PORT để chrome-devtools-mcp gắn vào (chẩn đoán)")
    args = parser.parse_args()
    if args.devtools_port:
        from collectors import devtools

        devtools.enable(args.devtools_port)
        print(f"DevTools: {devtools.browser_url()} (chrome-devtools-mcp --browserUrl)", flush=True)
    result = run(args.chrome_copy, args.url, args.limit, args.enrich, Path(args.out),
                 headless=args.headless, target_override=args.target,
                 enrich_workers=args.workers, idle_rounds=args.idle_rounds)
    if args.ai:
        from services import ai_summary

        report = json.loads(Path(result["json"]).read_text(encoding="utf-8"))
        summary = ai_summary.analyze(report["results"], report["summary"],
                                     report["metadata"].get("criteria", {}), model=args.ai_model)
        summary["model"] = args.ai_model
        report["metadata"]["ai_summary"] = summary
        Path(result["json"]).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        result["ai_groups"] = len(summary["groups"])
    print(json.dumps(result, ensure_ascii=False))
    # Không có hồ sơ nào thì trả mã lỗi để collect.bat (errorlevel) báo thất bại.
    return 0 if result["summary"].get("profiles") else 1


if __name__ == "__main__":
    raise SystemExit(main())
