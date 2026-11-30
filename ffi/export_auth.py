"""Xuất phiên Facebook *di động được* để đóng gói kèm bản build.

Vì sao không đóng gói ``Local State`` + ``Cookies``:
- Chrome mã hoá cookie bằng DPAPI, khoá gắn với **(user SID, máy)**.
- File ``Local State`` chỉ giải mã được trên đúng máy + đúng user Windows đó.
- Chép sang máy khác sẽ nhận ``CryptUnprotectData failed``; cookies không đọc được.

Cách di động: giải mã cookies ngay trên máy này, rồi ghi ra ``storage_state``
của Playwright (JSON thuần). Tệp này không phụ thuộc DPAPI và dùng được trên
máy khác, chừng nào phiên Facebook còn hiệu lực.

Chạy:
    python -m ffi.export_auth --chrome-copy <bản sao Chrome> --out .auth/facebook.json
"""
from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from collectors import chrome_profile

DEFAULT_OUT = Path(__file__).resolve().parents[1] / ".auth" / "facebook.json"


def export(chrome_copy: Path, out: Path) -> dict:
    health = chrome_profile.summarize(chrome_copy)
    if not health.get("has_login"):
        raise RuntimeError(
            "Bản sao Chrome không có cookies đăng nhập (c_user/xs). "
            "Đăng nhập Facebook trên Chrome của máy này rồi tạo lại bản sao."
        )
    state = chrome_profile.storage_state(chrome_copy)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    # Chỉ chủ sở hữu đọc được: tệp này tương đương phiên đăng nhập.
    try:
        os.chmod(out, 0o600)
    except OSError:
        pass
    return {
        "output": str(out),
        "cookies": len(state.get("cookies", [])),
        "domains": sorted({c["domain"] for c in state.get("cookies", [])}),
        "has_login": True,
        "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "note": "Tệp này chứa cookies phiên đăng nhập; không chia sẻ công khai.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Xuất phiên Facebook di động")
    parser.add_argument("--chrome-copy", required=True)
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    args = parser.parse_args()
    result = export(Path(args.chrome_copy), Path(args.out))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
