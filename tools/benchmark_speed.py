"""Benchmark tốc độ: đo thời gian check 1 profile theo số lượng bạn bè khác nhau.

Cơ chế đo (trung thực, hạn chế chạm Facebook):
  1. Nạp phiên Chrome 1 lần                  -> t_session
  2. Gom danh sách bạn bè 1 lần              -> t_collect (kèm số thu/được hiển thị)
  3. "Check" (enrich) TĂNG DẦN theo các mốc  -> mỗi chặng mở đúng phần hồ sơ mới,
     nhờ vậy mỗi hồ sơ chỉ mở 1 lần, đo được:
        - thời gian từng chặng
        - trung bình mỗi hồ sơ
        - thời gian cộng dồn để check tới N hồ sơ

Chạy (trong .venv của dự án):
  .venv\\Scripts\\python.exe tools\\benchmark_speed.py ^
      --chrome-copy "%LOCALAPPDATA%\\Temp\\opencode\\ffi-chrome" ^
      --url "https://www.facebook.com/profile.php?id=61594641522088" ^
      --steps 5,10,25,50,100 --headless

Kết quả: in bảng Markdown ra màn hình + ghi exports\\benchmark-<thời điểm>.{json,csv}
Không in giá trị cookies. Không gọi AI.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from collectors import chrome_profile, friends_collector, profile_signals  # noqa: E402

try:
    from app_paths import exports_dir as _exports_dir
except Exception:  # pragma: no cover
    _exports_dir = None


def _out_dir() -> Path:
    if _exports_dir:
        return _exports_dir()
    return ROOT / "exports"


def _fmt(seconds: float) -> str:
    seconds = float(seconds)
    if seconds < 60:
        return f"{seconds:.1f}s"
    m, s = divmod(int(round(seconds)), 60)
    return f"{m}m{s:02d}s"


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    ap = argparse.ArgumentParser(description="Benchmark tốc độ check 1 profile")
    ap.add_argument("--chrome-copy", required=True, help="Bản sao thư mục User Data của Chrome")
    ap.add_argument("--url", required=True, help="URL profile cần đo")
    ap.add_argument("--limit", type=int, default=3000, help="Trần số hồ sơ khi gom danh sách")
    ap.add_argument("--steps", default="5,10,25,50,100",
                    help="Các mốc số lượng hồ sơ để đo thời gian check (cộng dồn)")
    ap.add_argument("--headless", action="store_true", help="Chạy Chrome ẩn (khuyến nghị khi đo)")
    ap.add_argument("--target", type=int, default=None,
                    help="Tổng bạn bè kỳ vọng nếu trang không hiển thị rõ")
    args = ap.parse_args()

    steps = sorted({int(x) for x in args.steps.split(",") if x.strip()})
    log = lambda m: print(m, flush=True)

    log(f"[benchmark] URL: {args.url}")
    log(f"[benchmark] headless={args.headless}  limit={args.limit}  steps={steps}")

    # 1) Nạp phiên ------------------------------------------------------------
    t0 = time.perf_counter()
    state, health = chrome_profile.load_session(args.chrome_copy)
    t_session = time.perf_counter() - t0
    if not health.get("has_login"):
        log("[benchmark] LỖI: bản sao profile không có cookies đăng nhập (c_user/xs).")
        return 2
    log(f"[benchmark] Nạp phiên: {_fmt(t_session)}")

    # 2) Gom danh sách (1 lần) ------------------------------------------------
    t1 = time.perf_counter()
    collected = friends_collector.collect_friends(
        args.url, state, limit=args.limit, headless=args.headless,
        target_override=args.target,
        on_status=lambda m: log(f"    · {m}"),
    )
    t_collect = time.perf_counter() - t1
    records = collected["records"]
    meta = collected.get("metadata", {})
    n = len(records)
    displayed = meta.get("displayed_total")
    log(f"[benchmark] Gom danh sách: {_fmt(t_collect)} — thu {n}"
        + (f"/{displayed} hiển thị" if displayed else " hồ sơ"))

    if n == 0:
        log("[benchmark] Không thu được hồ sơ nào, dừng.")
        return 1

    steps = [s for s in steps if s <= n] or [n]
    if steps[-1] < n:
        steps.append(n)  # luôn đo tới hết danh sách đã thu

    # 3) Check (enrich) tăng dần ---------------------------------------------
    rows = []
    prev = 0
    cum_enrich = 0.0
    for step in steps:
        batch_pairs = [(r["id"], r["link"]) for r in records[prev:step]]
        size = len(batch_pairs)
        if size == 0:
            continue
        tb = time.perf_counter()
        profile_signals.enrich(
            batch_pairs, state, limit=size, headless=args.headless,
            on_status=lambda m: None,
        )
        dt = time.perf_counter() - tb
        cum_enrich += dt
        rows.append({
            "friends_checked": step,
            "batch_size": size,
            "batch_seconds": round(dt, 1),
            "per_profile_seconds": round(dt / size, 2),
            "cumulative_enrich_seconds": round(cum_enrich, 1),
            "total_elapsed_seconds": round(t_session + t_collect + cum_enrich, 1),
        })
        log(f"[benchmark] Check {prev}->{step} ({size} hồ sơ): {_fmt(dt)}"
            f"  (~{dt / size:.2f}s/hồ sơ)  | cộng dồn check {_fmt(cum_enrich)}")
        prev = step

    # 4) Ghi kết quả ----------------------------------------------------------
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out = _out_dir()
    out.mkdir(parents=True, exist_ok=True)
    report = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "url": args.url,
        "headless": args.headless,
        "limit": args.limit,
        "session_seconds": round(t_session, 1),
        "collect_seconds": round(t_collect, 1),
        "collected": n,
        "displayed_total": displayed,
        "complete": meta.get("complete"),
        "missing": meta.get("missing"),
        "steps": rows,
    }
    json_path = out / f"benchmark-{stamp}.json"
    csv_path = out / f"benchmark-{stamp}.csv"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    with csv_path.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()) if rows else ["friends_checked"])
        w.writeheader()
        for r in rows:
            w.writerow(r)

    # 5) Bảng Markdown --------------------------------------------------------
    print("\n==================== KẾT QUẢ BENCHMARK ====================")
    print(f"Profile      : {args.url}")
    print(f"Nạp phiên    : {_fmt(t_session)}")
    print(f"Gom danh sách: {_fmt(t_collect)}  (thu {n}"
          + (f"/{displayed}" if displayed else "") + " hồ sơ)")
    if displayed and meta.get("missing"):
        print(f"Độ đầy đủ    : {n}/{displayed}  (thiếu {meta.get('missing')})")
    print()
    print("| Đã check | +Thêm | TG chặng | ~TG/hồ sơ | Cộng dồn check | Tổng từ đầu |")
    print("|---------:|------:|---------:|----------:|---------------:|------------:|")
    for r in rows:
        print(f"| {r['friends_checked']:>8} | {r['batch_size']:>5} "
              f"| {_fmt(r['batch_seconds']):>8} | {r['per_profile_seconds']:>6.2f}s "
              f"| {_fmt(r['cumulative_enrich_seconds']):>14} | {_fmt(r['total_elapsed_seconds']):>11} |")
    print("===========================================================")
    print(f"Đã ghi: {json_path}")
    print(f"        {csv_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
