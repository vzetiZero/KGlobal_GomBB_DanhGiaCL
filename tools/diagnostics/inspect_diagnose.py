from __future__ import annotations

import json
from pathlib import Path

path = Path(__file__).resolve().parents[1] / "docs" / "diagnose-collect.json"
data = json.loads(path.read_text(encoding="utf-8"))
print("unique:", data["unique_found"], "| sum:", data["sum_records_per_response"],
      "| responses:", data["graphql_responses"])
print("docs:", data["docs"])
print("dom:", data["dom"])
print("progress tail:", data["progress_tail"])
print()
for index, item in enumerate(data["responses"]):
    flags = []
    if item.get("end"):
        flags.append(f"END({item.get('marker')})")
    if item.get("has_next_page_false"):
        flags.append("has_next_page:false")
    print(f"{index:02d} size={item['size']:>8} rec={item['records']:>3} "
          f"cursor={item['cursors']} doc={item.get('doc') or '-':<22} {' '.join(flags)}")
