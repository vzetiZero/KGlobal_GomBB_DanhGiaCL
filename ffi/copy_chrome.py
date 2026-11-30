"""Sao chép profile Chrome đang khóa bằng Volume Shadow Copy.

Chrome giữ khóa độc quyền trên tệp Cookies. Bản sao VSS cho phép đọc nhất quán
mà không cần đóng Chrome. Script chỉ đọc dữ liệu, không ghi vào profile gốc.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

LOCAL = Path.home() / "AppData" / "Local" / "Google" / "Chrome" / "User Data"
DEFAULT_OUT = Path.home() / "AppData" / "Local" / "Temp" / "opencode" / "ffi-chrome"


def latest_shadow() -> str:
    powershell = (
        "Get-CimInstance Win32_ShadowCopy | Sort-Object InstallDate -Descending | "
        "Select-Object -First 1 -ExpandProperty DeviceObject"
    )
    result = subprocess.run(["powershell", "-NoProfile", "-Command", powershell],
                            capture_output=True, text=True, timeout=120)
    device = [line.strip() for line in (result.stdout or "").splitlines() if line.strip()]
    if not device:
        raise RuntimeError("Không tìm thấy shadow copy; hãy chạy create-shadow.bat trước.")
    return device[0]


def copy_profile(profile_root: Path, output: Path, profile: str) -> dict:
    shadow = latest_shadow()
    # pathlib làm hỏng tiền tố \\?\GLOBALROOT, nên ghép chuỗi trực tiếp.
    parts = Path(profile_root).parts
    # parts[0] trả về 'C:\\' (có dấu gạch chéo), không phải 'C:'.
    has_drive = bool(parts) and parts[0].rstrip("\\").endswith(":")
    relative = "\\".join(parts[1:]) if has_drive else str(profile_root)
    source_raw = shadow.rstrip("\\") + "\\" + relative
    cookies_raw = source_raw + "\\" + profile + "\\Network\\Cookies"
    if not os.path.isfile(cookies_raw):
        raise RuntimeError(
            "Không thấy Cookies trong shadow copy. Đóng Chrome hoàn toàn rồi chạy lại, "
            "hoặc kiểm tra ổ đĩa chứa profile Chrome có shadow copy hay không."
        )
    output.mkdir(parents=True, exist_ok=True)
    copied = []
    for item in ("Local State", f"{profile}\\Preferences", f"{profile}\\Network\\Cookies"):
        src = source_raw + "\\" + item
        if not os.path.isfile(src):
            continue
        destination = output / item.replace("\\", "/")
        destination.parent.mkdir(parents=True, exist_ok=True)
        with open(src, "rb") as reader, open(destination, "wb") as writer:
            shutil.copyfileobj(reader, writer)
        copied.append(item.replace("\\", "/"))
    if f"{profile}/Network/Cookies" not in copied:
        raise RuntimeError("Không sao chép được Cookies; đóng Chrome rồi chạy lại.")
    return {"shadow": shadow, "output": str(output), "profile": profile, "copied": copied}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default=str(LOCAL))
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--profile", default="Default")
    args = parser.parse_args()
    result = copy_profile(Path(args.source), Path(args.out), args.profile)
    print(json.dumps(result, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
