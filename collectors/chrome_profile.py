"""Đọc cookies Facebook từ bản sao profile Chrome thật.

Không ghi ngược vào Chrome, không đọc Cookies đang bị khóa bởi tiến trình Chrome.
Người dùng phải tạo bản sao nhất quán (VSS hoặc tắt Chrome) trước khi gọi.
"""
from __future__ import annotations

import base64
import ctypes
import hashlib
import json
import shutil
import sqlite3
import tempfile
from ctypes import Structure, byref, c_char_p, c_ulong, c_void_p
from pathlib import Path

FB_DOMAINS = {
    ".facebook.com", "facebook.com", ".www.facebook.com", "www.facebook.com",
    ".m.facebook.com", "m.facebook.com", ".web.facebook.com", "web.facebook.com",
}
LOGIN_COOKIES = ("c_user", "xs")
SAMESITE = {-1: "Lax", 0: "None", 1: "Lax", 2: "Strict"}


class DATA_BLOB(Structure):
    _fields_ = [("cbData", c_ulong), ("pbData", c_void_p)]


class ChromeProfileError(RuntimeError):
    pass


def _dpapi(data: bytes) -> bytes:
    blob_in = DATA_BLOB(len(data), ctypes.cast(c_char_p(data), c_void_p))
    blob_out = DATA_BLOB()
    if not ctypes.windll.crypt32.CryptUnprotectData(byref(blob_in), None, None, None, None, 0, byref(blob_out)):
        raise ChromeProfileError("Không giải mã được DPAPI; profile không thuộc tài khoản Windows hiện tại.")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(blob_out.pbData))


def master_key(profile_root: Path) -> bytes:
    state_file = profile_root / "Local State"
    if not state_file.is_file():
        raise ChromeProfileError("Không tìm thấy Local State trong bản sao profile.")
    try:
        state = json.loads(state_file.read_text(encoding="utf-8"))
        encrypted = state["os_crypt"]["encrypted_key"]
    except (json.JSONDecodeError, KeyError) as exc:
        raise ChromeProfileError("Local State không hợp lệ hoặc thiếu os_crypt.encrypted_key.") from exc
    return _dpapi(base64.b64decode(encrypted)[5:])


def _aes_gcm(key: bytes, nonce: bytes, ciphertext: bytes, tag: bytes) -> bytes:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    return AESGCM(key).decrypt(nonce, ciphertext + tag, None)


def decrypt_value(key: bytes, blob: bytes, host: str = "") -> str:
    if blob[:3] in (b"v10", b"v11"):
        nonce, cipher, tag = blob[3:15], blob[15:-16], blob[-16:]
        raw = _aes_gcm(key, nonce, cipher, tag)
        if host and len(raw) > 32 and raw[:32] == hashlib.sha256(host.encode()).digest():
            raw = raw[32:]
        return raw.decode("utf-8")
    return _dpapi(blob).decode("utf-8")


def read_facebook_cookies(profile_root: Path, profile: str = "Default") -> list[dict]:
    key = master_key(profile_root)
    database = profile_root / profile / "Network" / "Cookies"
    if not database.is_file():
        raise ChromeProfileError(f"Không thấy Cookies của profile '{profile}'.")
    tmpdir = Path(tempfile.mkdtemp(prefix="ffi-cookies-"))
    copy = tmpdir / "Cookies"
    shutil.copy2(database, copy)
    rows: list[dict] = []
    try:
        conn = sqlite3.connect(f"file:{copy}?mode=ro", uri=True)
        try:
            query = ("select host_key,name,encrypted_value,path,expires_utc,is_secure,is_httponly,samesite "
                     "from cookies")
            for host, name, encrypted, path, expires, secure, http_only, same_site in conn.execute(query):
                if host not in FB_DOMAINS:
                    continue
                try:
                    value = decrypt_value(key, encrypted, host)
                except Exception:
                    continue
                if not value:
                    continue
                rows.append({
                    "name": name, "value": value, "domain": host, "path": path or "/",
                    "expires": (expires / 1_000_000 - 11644473600) if expires else -1,
                    "httpOnly": bool(http_only), "secure": bool(secure),
                    "sameSite": SAMESITE.get(same_site, "Lax"),
                })
        finally:
            conn.close()
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    return rows


def storage_state(profile_root: Path, profile: str = "Default") -> dict:
    return {"cookies": read_facebook_cookies(profile_root, profile), "origins": []}


def summarize(profile_root: Path, profile: str = "Default") -> dict:
    """Redacted health check; never returns cookie values."""
    try:
        cookies = read_facebook_cookies(profile_root, profile)
    except ChromeProfileError as exc:
        return {"ok": False, "reason": str(exc)}
    names = {c["name"] for c in cookies}
    return {
        "ok": all(n in names for n in LOGIN_COOKIES),
        "cookies": len(cookies),
        "has_login": all(n in names for n in LOGIN_COOKIES),
        "has_datr": "datr" in names,
    }
