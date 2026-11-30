"""Kiểm chứng phiên .auth/facebook.json chạy được như bản sao Chrome."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collectors import chrome_profile  # noqa: E402
from collectors.friends_collector import collect_friends  # noqa: E402


def main() -> int:
    auth = ROOT / ".auth" / "facebook.json"
    if not auth.is_file():
        print("thiếu .auth/facebook.json — chạy ffi.export_auth trước")
        return 1
    state, health = chrome_profile.load_session(str(auth))
    print("health:", json.dumps(health, ensure_ascii=False))
    seen = {"n": 0}

    def on_found(record: dict, index: int) -> None:
        seen["n"] += 1
        if index <= 2:
            print(f"  found {index}: {record.get('name')} ({record.get('id')})", flush=True)

    result = collect_friends(
        "https://www.facebook.com/ds.phong.837723/friends_all", state,
        limit=60, headless=True, on_found=on_found,
        on_status=lambda m: print("  ->", m, flush=True),
        max_rounds=20, idle_rounds=6,
    )
    meta = result["metadata"]
    print(json.dumps({"records": len(result["records"]),
                      "displayed": meta.get("displayed_total"),
                      "rounds": meta.get("rounds"),
                      "gql": meta.get("graphql_responses")}, ensure_ascii=False))
    return 0 if len(result["records"]) > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
