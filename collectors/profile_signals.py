"""Read observable profile signals through a real Chrome session.

Only fields a normal viewer can see are read. Output is evidence, not a
judgement about the person: a locked or incomplete profile is recorded as
"not observable", never as "fake".
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Callable, Iterable

FRIENDS = re.compile(r"([\d.,]+[KMB]?)\s*(?:người bạn|friends)\b", re.I)
FOLLOWERS = re.compile(r"([\d.,]+[KMB]?)\s*(?:người theo dõi|followers)\b", re.I)
FOLLOWING = re.compile(r"([\d.,]+[KMB]?)\s*(?:đang theo dõi|following)\b", re.I)
LOCKED_MARKERS = (
    "đã khóa trang cá nhân", "trang cá nhân này đã bị khóa", "khóa trang cá nhân",
    "profile is locked", "locked profile", "this profile is locked",
    "tài khoản này đã bị vô hiệu hóa", "account is deactivated",
    "nội dung này hiện không khả dụng", "this content isn't available",
)
UNAVAILABLE = ("không tìm thấy trang", "page isn't available", "trang này không khả dụng", "trang bạn yêu cầu không thể được hiển thị")


def parse_count(text: str) -> int | None:
    """Đọc số Facebook hiển thị, xử lý dấu thập phân kiểu Việt Nam (4,5K = 4500)."""
    if not text:
        return None
    raw = text.strip().upper().replace(" ", "")
    multiplier = {"K": 1_000, "M": 1_000_000, "B": 1_000_000_000}
    factor = 1
    if raw and raw[-1] in multiplier:
        factor = multiplier[raw[-1]]
        raw = raw[:-1]
    if "," in raw and "." in raw:
        # 1.234,5 hoặc 1,234.5 — dấu xuất hiện sau cùng là dấu thập phân.
        if raw.rfind(",") > raw.rfind("."):
            raw = raw.replace(".", "").replace(",", ".")
        else:
            raw = raw.replace(",", "")
    elif "," in raw:
        head, _, tail = raw.rpartition(",")
        # "1,234" (3 chữ số) là dấu nghìn; "4,5" là dấu thập phân.
        raw = head.replace(".", "") + tail if len(tail) == 3 and head else raw.replace(",", ".")
    elif "." in raw:
        head, _, tail = raw.rpartition(".")
        raw = head.replace(".", "") + tail if len(tail) == 3 and head else raw
    try:
        return int(round(float(raw) * factor))
    except ValueError:
        return None


def extract_signals(body_text: str, html: str = "") -> dict:
    text = body_text or ""
    lowered = text.lower()
    locked = any(marker in lowered for marker in LOCKED_MARKERS)
    unavailable = any(marker in lowered for marker in UNAVAILABLE)
    friends = FRIENDS.search(text)
    followers = FOLLOWERS.search(text)
    following = FOLLOWING.search(text)
    # "Thêm bạn bè" means not a friend; "Bạn bè" alone is ambiguous, so mutual
    # friend counts are a weak but usable interaction signal.
    mutual = len(re.findall(r"(\d+)\s*bạn chung", text, re.I))
    posts = text.count("Bài viết")
    work, education, city = _profile_sections(text)
    headline = _headline([line.strip() for line in text.splitlines() if line.strip()])
    return {
        "friends_count": parse_count(friends.group(1)) if friends else None,
        "followers_count": parse_count(followers.group(1)) if followers else None,
        "following_count": parse_count(following.group(1)) if following else None,
        "locked": locked,
        "unavailable": unavailable,
        "mutual_friend_labels": mutual,
        "has_timeline": "Bài viết" in text,
        "work": work,
        "education": education,
        "city": city,
        "headline": headline,
        "text_length": len(text),
        "profile_text_head": " ".join(text.split())[:400],
    }


SECTION_LABELS = ("công việc", "work", "giáo dục", "education", "sống ở", "lives in", "đến từ", "from")
STOP_LABELS = ("bạn bè", "friends", "ảnh", "photos", "check in", "xem thêm", "see more", "giới thiệu", "about", "reels", "bài viết", "posts")


def _profile_sections(text: str) -> tuple[list[str], list[str], str]:
    """Tách mục Công việc/Giáo dục/Sống ở từ phần giới thiệu công khai."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    work: list[str] = []
    education: list[str] = []
    city = ""
    lowered = [line.lower() for line in lines]

    def capture(label_idx: int, target: list[str]) -> None:
        for line in lines[label_idx + 1: label_idx + 4]:
            low = line.lower()
            if low in STOP_LABELS or any(low.startswith(s) for s in STOP_LABELS):
                break
            if len(line) > 120:
                break
            cleaned = _clean_item(line)
            if cleaned:
                target.append(cleaned)

    for index, low in enumerate(lowered):
        if low in ("công việc", "work") and not work:
            capture(index, work)
        elif low in ("giáo dục", "education") and not education:
            capture(index, education)
        elif low.startswith(("sống ở ", "lives in ")) and not city:
            city = low.split(" ", 2)[-1] if low.startswith("sống ở ") else low.replace("lives in ", "", 1)
            city = city.strip()
    return work, education, city


UI_NOISE = {
    "thêm bạn bè", "bạn bè", "nhắn tin", "tìm kiếm", "xem thêm", "tất cả", "giới thiệu",
    "ảnh", "check in", "reels", "bài viết", "xem tất cả bạn bè", "theo dõi", "đang theo dõi",
    "add friend", "message", "search", "see more", "all", "about", "photos", "friends",
    "follow", "following", "xem tất cả", "bộ lọc",
}


def _headline(lines: list[str]) -> str:
    """Dòng mô tả/ngành nghề công khai ngay dưới tên (headline Facebook)."""
    if not lines:
        return ""
    name = lines[0].strip().lower()
    for line in lines[1:8]:
        low = line.lower().strip(" ·•")
        if not low or low in UI_NOISE:
            continue
        # Tên xuất hiện lại ở tiêu đề trang; không phải mô tả nghề nghiệp.
        if low == name:
            continue
        if line.endswith("|") or "người bạn" in low or "người theo dõi" in low:
            continue
        if re.search(r"\d", low) and ("bạn" in low or "theo dõi" in low):
            continue
        if 3 <= len(line) <= 100:
            return line
    return ""


DATE_LINE = re.compile(r"(\d{1,2}\s*tháng\s*\d{1,2},?\s*\d{4}|\d{4}\s*-\s*(hiện tại|present)|\d+\s*năm,?\s*\d+\s*tháng|·\s*\d{1,2}\s*tháng)", re.I)


def _clean_item(line: str) -> str:
    text = line.strip().strip("·•").strip()
    if not text or text.lower() in SECTION_LABELS or text.lower() in STOP_LABELS:
        return ""
    if DATE_LINE.search(text):
        return ""
    return text


def _wait_for_profile(page, timeout_ms: int = 20000) -> str:
    """Chờ nội dung hồ sơ ổn định trước khi đọc, tránh đọc trang còn tải dở.

    Các phần tử trên trang render lần lượt: tên → follow → số bạn bè → tab nội dung.
    Chỉ chờ dòng follow sẽ trả về quá sớm và mất số bạn bè.
    """
    import re as _re
    import time as _time

    counts = _re.compile(r"(\d[\d.,]*[KMB]?\s*(?:người bạn|friends)|\d[\d.,]*[KMB]?\s*(?:người theo dõi|followers))", _re.I)
    sections = _re.compile(r"(Bài viết|Photos|Ảnh|Giới thiệu|About)", _re.I)
    deadline = _time.monotonic() + timeout_ms / 1000
    body = ""
    stable = 0
    previous_len = 0
    while _time.monotonic() < deadline:
        try:
            body = page.inner_text("body")
        except Exception:
            body = ""
        ready = len(counts.findall(body)) >= 1 and sections.search(body) is not None and len(body) > 400
        if ready and len(body) == previous_len:
            stable += 1
            if stable >= 2:
                return body
        else:
            stable = 0
        previous_len = len(body)
        page.wait_for_timeout(400)
    return body


def read_profile(page, user_id: str, url: str = "", delay_ms: int = 1200) -> dict:
    """Mở một hồ sơ trong ``page`` và đọc chỉ số hiển thị. Không raise; lỗi ghi vào row."""
    target = url or f"https://www.facebook.com/profile.php?id={user_id}"
    row = {"id": user_id, "url": target, "http": None, "final_url": ""}
    try:
        response = page.goto(target, wait_until="domcontentloaded", timeout=45000)
        row["http"] = response.status if response else None
        body = _wait_for_profile(page, timeout_ms=max(6000, delay_ms * 4))
        row["final_url"] = page.url
        row.update(extract_signals(body))
        row["error"] = ""
    except Exception as exc:
        row["error"] = type(exc).__name__
    return row


def enrich(profile_urls: Iterable[tuple[str, str]], state: dict, limit: int = 40,
           delay_ms: int = 1200, on_progress=None, headless: bool = False,
           on_found: Callable[[dict, int], None] | None = None,
           on_status: Callable[[str], None] | None = None,
           control=None) -> list[dict]:
    """Open each profile in a real Chrome session and read visible signals."""
    from playwright.sync_api import sync_playwright

    def status(message: str) -> None:
        if on_status:
            on_status(message)

    results: list[dict] = []
    with sync_playwright() as pw:
        status("Đang mở Chrome để đọc chỉ số hồ sơ…")
        from collectors import devtools

        # FFI_DEVTOOLS_PORT bật cổng CDP cho chrome-devtools-mcp (mặc định tắt).
        browser = pw.chromium.launch(channel="chrome", headless=headless,
                                     args=devtools.launch_args())
        context = browser.new_context(storage_state=state, viewport={"width": 1400, "height": 900})
        page = context.new_page()
        try:
            for index, (user_id, url) in enumerate(profile_urls):
                if index >= limit:
                    break
                if control is not None and not control.checkpoint():
                    status("Đã dừng đọc chỉ số theo yêu cầu")
                    break
                row = read_profile(page, user_id, url, delay_ms)
                results.append(row)
                if on_progress:
                    on_progress(index + 1, row)
                if on_found:
                    on_found(row, index + 1)
        finally:
            context.close()
            browser.close()
    return results


if __name__ == "__main__":
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from collectors.chrome_profile import storage_state

    root = Path(sys.argv[1])
    source = Path(sys.argv[2])
    rows = json.loads(source.read_text(encoding="utf-8"))["records"]
    state = storage_state(root)
    pairs = [(r.get("id", ""), r.get("link", "")) for r in rows][: int(sys.argv[3]) if len(sys.argv) > 3 else 3]
    for item in enrich(pairs, state, limit=len(pairs)):
        print(json.dumps({k: v for k, v in item.items() if k != "profile_text_head"}, ensure_ascii=False))
