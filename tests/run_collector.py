"""Chạy collector thật và báo cáo độ đầy đủ so với số hiển thị trên trang."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collectors import chrome_profile  # noqa: E402
from collectors.friends_collector import collect_friends  # noqa: E402


def main() -> int:
    copy = Path(sys.argv[1])
    url = sys.argv[2]
    headless = len(sys.argv) > 3 and sys.argv[3].lower() in {"1", "true", "headless"}
    limit = int(sys.argv[4]) if len(sys.argv) > 4 else 5000
    target_override = int(sys.argv[5]) if len(sys.argv) > 5 else None
    state = chrome_profile.storage_state(copy)
    started = time.monotonic()

    def progress(count: int, message: str) -> None:
        print(f"  [{time.monotonic() - started:6.1f}s] {message}", flush=True)

    result = collect_friends(
        url, state, limit=limit, headless=headless,
        on_progress=progress,
        on_status=lambda m: print("  →", m, flush=True),
        on_total=lambda t: print("  → tổng hiển thị:", t, flush=True),
        target_override=target_override,
    )
    meta = result["metadata"]
    report = {k: meta.get(k) for k in
              ("profile_url", "title", "displayed_total", "unique_records", "complete",
               "missing", "rounds", "scrolls", "graphql_responses", "payloads_skipped",
               "stopped_early", "idle_rounds", "strategy", "browser_error", "total_source")}
    report["elapsed_seconds"] = round(time.monotonic() - started, 1)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    out = ROOT / "docs" / "collector-run.json"
    out.write_text(json.dumps({"metadata": meta, "records": result["records"]},
                              ensure_ascii=False, indent=2), encoding="utf-8")
    print("saved:", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
