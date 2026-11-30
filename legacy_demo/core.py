"""Validation, bounded collection, evaluation and exports; no GUI dependencies."""
from __future__ import annotations

import csv
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable
from urllib.parse import parse_qs, quote, unquote, urlparse


HOSTS = {"facebook.com", "www.facebook.com", "m.facebook.com", "mbasic.facebook.com", "web.facebook.com"}
RESERVED = {"groups", "pages", "people", "watch", "reel", "reels", "posts", "photo.php", "photos", "login", "login.php", "friends", "share", "sharer.php", "settings", "marketplace", "events", "search", "help", "story.php", "permalink.php", "home.php", "notifications", "messages", "gaming", "recover", "checkpoint"}
FIELDS = ["name", "url", "id", "profile_picture", "tagline", "coverage_score", "coverage_reason", "activity", "observed_at", "source", "is_demo"]
OPAQUE_ID = re.compile(r"pfbid[0-9A-Za-z]+")
NUMERIC_ID = re.compile(r"[0-9]{5,}")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def parse_profile(value: str) -> tuple[str, str]:
    """Return (account, canonical). Accepts /username, /profile.php?id=, /people/<slug>/<id>.

    Facebook redirects some numeric profiles to /people/<slug>/pfbid…/; that
    opaque identifier is a valid profile locator even though it is not numeric.
    """
    parsed = urlparse(value.strip())
    if parsed.scheme != "https" or parsed.hostname not in HOSTS or parsed.username or parsed.password or parsed.port not in (None, 443):
        raise ValueError("Nhập URL HTTPS thuộc facebook.com, không kèm tài khoản hoặc cổng lạ.")
    parts = [unquote(part) for part in parsed.path.strip("/").split("/") if part]
    if parts == ["profile.php"]:
        ids = parse_qs(parsed.query).get("id", [])
        if len(ids) != 1 or not re.fullmatch(r"[0-9]+", ids[0]):
            raise ValueError("URL profile.php cần một tham số id dạng số.")
        return ids[0], f"https://www.facebook.com/profile.php?id={ids[0]}"
    if len(parts) == 3 and parts[0].lower() == "people":
        slug, identifier = parts[1], parts[2]
        if not slug.strip() or not (NUMERIC_ID.fullmatch(identifier) or OPAQUE_ID.fullmatch(identifier)):
            raise ValueError("URL /people/ cần tên và mã hồ sơ dạng số hoặc pfbid…")
        return identifier, f"https://www.facebook.com/people/{quote(slug)}/{identifier}"
    if len(parts) != 1 or not re.fullmatch(r"[A-Za-z0-9.]+", parts[0]) or parts[0].lower() in RESERVED or not parts[0].strip("."):
        raise ValueError("Dùng URL gốc của profile: /username, /profile.php?id=123 hoặc /people/<tên>/<mã>.")
    account = parts[0].lower()
    if account.isdigit():
        return account, f"https://www.facebook.com/profile.php?id={account}"
    return account, f"https://www.facebook.com/{account}"


def parse_friend_link(link: str, fallback_id: str = "") -> tuple[str, str]:
    """Best-effort identity of a friend link; never raises.

    Unknown but plausible Facebook profile URLs are preserved instead of being
    discarded, because earlier strict validation silently dropped valid rows.
    """
    try:
        account, url = parse_profile(link)
        if NUMERIC_ID.fullmatch(account) and not fallback_id:
            fallback_id = account
        return fallback_id, url
    except ValueError:
        pass
    parsed = urlparse(link)
    if parsed.scheme == "https" and parsed.hostname in HOSTS:
        parts = [part for part in parsed.path.strip("/").split("/") if part]
        if parts and parts[0].lower() not in RESERVED:
            return fallback_id, link.split("?")[0].rstrip("/")
    if fallback_id:
        return fallback_id, f"https://www.facebook.com/profile.php?id={fallback_id}"
    return fallback_id, ""


def clean_text(value: object) -> str:
    return "" if value is None else str(value).strip()


def normalize(raw: dict, source: str, is_demo: bool) -> dict:
    user_id = clean_text(raw.get("id"))
    if not user_id.isascii() or not user_id.isdigit():
        user_id = ""
    link = clean_text(raw.get("link") or raw.get("url"))
    if link.startswith("/") and not link.startswith("//"):
        link = "https://www.facebook.com" + link
    user_id, url = parse_friend_link(link, user_id)
    image = clean_text(raw.get("profile_picture"))
    if urlparse(image).scheme != "https":
        image = ""
    record = {
        "name": clean_text(raw.get("name")), "url": url, "id": user_id,
        "profile_picture": image, "tagline": clean_text(raw.get("tagline")),
        "activity": "Chưa đủ dữ liệu", "observed_at": utc_now(),
        "source": source, "is_demo": is_demo,
    }
    observed = [label for field, label in (("name", "tên"), ("url", "URL"), ("id", "ID"), ("profile_picture", "liên kết ảnh"), ("tagline", "mô tả")) if record[field]]
    record["coverage_score"] = len(observed) * 20
    record["coverage_reason"] = f"{len(observed)}/5 trường có dữ liệu: " + ", ".join(observed)
    return record


def demo_records() -> Iterable[dict]:
    """Synthetic placeholders, never a snapshot of actual Facebook accounts."""
    for index in range(1, 25):
        record = {
            "name": f"Hồ sơ minh họa {index:02d}",
            "link": f"/demo.placeholder.{index:02d}?ref=synthetic",
            "id": "",  # No fabricated real-looking Facebook IDs.
            "profile_picture": "https://example.invalid/synthetic-avatar.png" if index % 3 else "",
            "tagline": "DỮ LIỆU GIẢ LẬP — phục vụ demo" if index % 4 else "",
        }
        yield record
        if index % 5 == 0:
            yield dict(record)


def collect(records: Iterable[dict], limit: int, source: str, is_demo: bool,
            emit: Callable[[dict], None], stopped: Callable[[], bool] = lambda: False) -> dict:
    if not 1 <= limit <= 5000:
        raise ValueError("Giới hạn phải từ 1 đến 5000.")
    summary = {"status": "no_data", "raw_count": 0, "unique_count": 0, "duplicates": 0, "invalid_count": 0}
    seen_ids: set[str] = set()
    seen_urls: set[str] = set()
    iterator = iter(records)
    try:
        while summary["unique_count"] < limit:
            if stopped():
                summary["status"] = "cancelled"
                break
            try:
                raw = next(iterator)
            except StopIteration:
                summary["status"] = "demo_finished" if is_demo else ("partial_unverified" if summary["unique_count"] else "no_data")
                break
            if stopped():
                summary["status"] = "cancelled"
                break
            summary["raw_count"] += 1
            record = normalize(raw, source, is_demo)
            if not record["id"] and not record["url"]:
                summary["invalid_count"] += 1
            elif (record["id"] and record["id"] in seen_ids) or (record["url"] and record["url"] in seen_urls):
                summary["duplicates"] += 1
                if record["id"]:
                    seen_ids.add(record["id"])
                if record["url"]:
                    seen_urls.add(record["url"])
            else:
                if record["id"]:
                    seen_ids.add(record["id"])
                if record["url"]:
                    seen_urls.add(record["url"])
                summary["unique_count"] += 1
                emit({"type": "record", "record": record})
            if summary["raw_count"] >= max(limit * 10, 100):
                summary["status"] = "scan_limit"
                break
        else:
            summary["status"] = "limit_reached"
    finally:
        close = getattr(iterator, "close", None)
        if close:
            close()
    return summary


def atomic_write(path: Path, writer: Callable) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(prefix=".export-", dir=path.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8-sig", newline="") as stream:
            writer(stream)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def export_report(path: Path, metadata: dict, records: list[dict]) -> None:
    """CSV repeats report metadata, including on an empty result; JSON preserves types."""
    if path.suffix.lower() == ".json":
        atomic_write(path, lambda stream: json.dump({"metadata": metadata, "records": records}, stream, ensure_ascii=False, indent=2))
        return
    if path.suffix.lower() != ".csv":
        raise ValueError("Chọn phần mở rộng .csv hoặc .json.")
    meta = {"run_" + key: value for key, value in metadata.items()}

    def safe_cell(value: object) -> object:
        if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
            return "'" + value
        return value

    def write_csv(stream):
        writer = csv.DictWriter(stream, fieldnames=list(meta) + FIELDS)
        writer.writeheader()
        for record in records or [{}]:
            writer.writerow({key: safe_cell(value) for key, value in {**meta, **record}.items()})

    atomic_write(path, write_csv)
