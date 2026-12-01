"""Sao chép profile Chrome đang khóa bằng Volume Shadow Copy.

Chrome giữ khóa độc quyền trên tệp Cookies. Bản sao VSS cho phép đọc nhất quán
mà không cần đóng Chrome. Script chỉ đọc dữ liệu, không ghi vào profile gốc.

Nếu VSS không dùng được (dịch vụ tắt, thiếu quyền admin, ổ đĩa không hỗ trợ),
script tự chuyển sang sao chép trực tiếp — cách này cần đóng Chrome hoàn toàn.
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
SECTOR = "C:\\"


def _powershell(script: str, timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["powershell", "-NoProfile", "-Command", script],
        capture_output=True, text=True, timeout=timeout,
    )


def latest_shadow() -> str:
    powershell = (
        "Get-CimInstance Win32_ShadowCopy | Sort-Object InstallDate -Descending | "
        "Select-Object -First 1 -ExpandProperty DeviceObject"
    )
    result = _powershell(powershell)
    device = [line.strip() for line in (result.stdout or "").splitlines() if line.strip()]
    if not device:
        raise RuntimeError("Không tìm thấy shadow copy nào trên ổ C:.")
    return device[0]


def create_shadow(sector: str = SECTOR) -> str:
    """Tạo một shadow copy mới; cần quyền Administrator và dịch vụ VSS đang chạy."""
    script = (
        f"$c = (Get-CimInstance -ClassName Win32_ShadowCopy -List).Create('{sector}','ClientAccessible'); "
        "if ($c.ReturnValue -ne 0) { Write-Error \"VSS ReturnValue=$($c.ReturnValue)\"; exit 1 }; "
        "$c.ShadowID"
    )
    result = _powershell(script, timeout=180)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip().splitlines()
        reason = detail[0] if detail else "không rõ lý do"
        raise RuntimeError(
            "Không tạo được shadow copy (cần chạy bằng quyền Administrator và dịch vụ VSS). "
            f"Chi tiết: {reason}"
        )
    return latest_shadow()


def _copy_files(source_root: str, output: Path, profile: str) -> list[str]:
    copied: list[str] = []
    for item in ("Local State", f"{profile}\\Preferences", f"{profile}\\Network\\Cookies"):
        src = source_root + "\\" + item
        if not os.path.isfile(src):
            continue
        destination = output / item.replace("\\", "/")
        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            with open(src, "rb") as reader, open(destination, "wb") as writer:
                shutil.copyfileobj(reader, writer)
        except PermissionError as exc:
            raise RuntimeError(
                f"Chrome đang khóa tệp '{item}'. Hãy đóng hoàn toàn Chrome rồi chạy lại, "
                "hoặc chạy install.bat bằng quyền Administrator để dùng Volume Shadow Copy."
            ) from exc
        copied.append(item.replace("\\", "/"))
    return copied


def _shadow_source(profile_root: Path, shadow: str) -> str:
    # pathlib làm hỏng tiền tố \\?\GLOBALROOT, nên ghép chuỗi trực tiếp.
    parts = Path(profile_root).parts
    # parts[0] trả về 'C:\\' (có dấu gạch chéo), không phải 'C:'.
    has_drive = bool(parts) and parts[0].rstrip("\\").endswith(":")
    relative = "\\".join(parts[1:]) if has_drive else str(profile_root)
    return shadow.rstrip("\\") + "\\" + relative


def copy_profile(profile_root: Path, output: Path, profile: str,
                 allow_direct: bool = True, create_if_missing: bool = True,
                 use_shadow: bool = True) -> dict:
    """Sao chép Local State + cookies Facebook từ Chrome sang ``output``.

    Thử VSS trước (Chrome có thể đang mở). Nếu VSS không khả dụng và
    ``allow_direct`` bật, sao chép trực tiếp (nên đóng Chrome trước).
    """
    metadata: dict = {"output": str(output), "profile": profile}
    source_root: str | None = None
    shadow_reason = ""

    if not use_shadow:
        source_root = str(profile_root)
        metadata["source"] = "direct"
    else:
        try:
            try:
                shadow = latest_shadow()
                metadata["shadow"] = shadow
            except RuntimeError as exc:
                if not create_if_missing:
                    raise
                shadow_reason = str(exc)
                shadow = create_shadow()
                metadata["shadow"] = shadow
            source_root = _shadow_source(profile_root, shadow)
            metadata["source"] = "shadow"
        except RuntimeError as exc:
            shadow_reason = str(exc)
            if not allow_direct:
                raise
            source_root = str(profile_root)
            metadata["source"] = "direct"
            metadata["warning"] = (
                "Không dùng được Volume Shadow Copy nên đã sao chép trực tiếp. "
                "Hãy đóng Chrome hoàn toàn để cookies đồng bộ; nếu lỗi, chạy install.bat "
                "bằng quyền Administrator."
            )
            if shadow_reason:
                metadata["shadow_reason"] = shadow_reason

    cookies_check = source_root + "\\" + profile + "\\Network\\Cookies"
    if not os.path.isfile(cookies_check):
        raise RuntimeError(
            "Không thấy Cookies của profile này. Kiểm tra Chrome đã đăng nhập Facebook "
            "trong profile '" + profile + "', hoặc chọn profile khác bằng --profile."
        )

    output.mkdir(parents=True, exist_ok=True)
    copied = _copy_files(source_root, output, profile)
    if f"{profile}/Network/Cookies" not in copied:
        raise RuntimeError("Không sao chép được Cookies; đóng Chrome rồi chạy lại.")
    metadata["copied"] = copied
    return metadata


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default=str(LOCAL))
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--profile", default="Default")
    parser.add_argument("--direct", action="store_true",
                        help="Bỏ qua VSS, sao chép trực tiếp (cần đóng Chrome)")
    parser.add_argument("--no-create-shadow", action="store_true",
                        help="Không tự tạo shadow copy mới khi chưa có")
    args = parser.parse_args()
    try:
        result = copy_profile(
            Path(args.source), Path(args.out), args.profile,
            allow_direct=True,
            create_if_missing=not args.no_create_shadow,
            use_shadow=not args.direct,
        )
    except (RuntimeError, OSError) as exc:
        print(f"LỖI: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
