"""Thu thập danh sách bạn bè qua GraphQL trong phiên Chrome thật.

Bài học từ chẩn đoán thực tế (profile 606 bạn bè chỉ lấy được ~290):
- Facebook trả ~7-8 hồ sơ mỗi phản hồi GraphQL, cần hàng trăm phản hồi cho
  profile lớn. Khi chỉ cuộn một kiểu, dừng sau 16 vòng "không tăng" là quá sớm;
  nay cuộn luân phiên 3 kiểu nên mặc định dừng sau 20 vòng không có bạn mới
  (chỉnh được: ``idle_rounds`` / ``--idle-rounds`` / ô trên màn hình Thu thập).
- Danh sách nằm trong dialog/cột cuộn riêng, nên `mouse.wheel` chỉ có tác dụng
  khi trỏ chuột vào đúng vùng cuộn; phải cuộn cả window và mọi container cuộn.
- Trang hiển thị tổng số bạn bè ("606 người bạn"); dùng số đó làm mục tiêu xác
  minh, không dừng chỉ vì "thấy đủ lâu".
"""
from __future__ import annotations

import json
import re
from typing import Callable

from urllib.parse import quote

#: Số vòng cuộn liên tiếp không có bạn bè mới thì kết thúc bước quét.
#: 20 vòng ≈ 35 giây không có dữ liệu mới; trước đây 45 vòng và còn đếm lại từ
#: đầu mỗi khi Facebook gửi phản hồi GraphQL không chứa bạn bè (≈ 2-3 phút chờ).
DEFAULT_IDLE_ROUNDS = 20


class IdleStop:
    """Quy tắc dừng bước quét: đủ ``limit`` rounds liên tiếp không thêm hồ sơ nào."""

    def __init__(self, limit: int = DEFAULT_IDLE_ROUNDS):
        self.limit = max(1, int(limit))
        self.idle = 0

    def update(self, added: int) -> bool:
        """Ghi nhận một vòng cuộn; trả True khi nên kết thúc."""
        self.idle = 0 if added else self.idle + 1
        return self.idle >= self.limit


class SessionExpiredError(RuntimeError):
    """Phiên đăng nhập trong tệp không còn hiệu lực với Facebook."""


def session_lost(cookies: list[dict]) -> list[str]:
    """Tên cookie đăng nhập bị thiếu sau khi tải trang (rỗng = còn đăng nhập)."""
    names = {c.get("name") for c in cookies}
    return [name for name in ("c_user", "xs") if name not in names]


PROFILE_URL = re.compile(r"^https://(?:(?:www|m|web)\.)?facebook\.com/[^\s?#]+")

#: Tổng số bạn bè hiển thị trên trang (dùng để xác minh độ đầy đủ).
FRIEND_TOTAL_RE = re.compile(r"([\d.,]+[KMB]?)\s*(?:người bạn|friends)\b", re.I)

#: Cuộn mọi vùng cuộn được, không chỉ window.
SCROLL_ALL = """(step) => {
  const moved = [];
  const delta = step || 1200;
  const roots = [document.scrollingElement, ...document.querySelectorAll('div')];
  for (const el of roots) {
    if (!el) continue;
    let scrollable = false;
    if (el === document.scrollingElement) {
      scrollable = document.body.scrollHeight > window.innerHeight + 50;
    } else {
      const st = getComputedStyle(el);
      scrollable = /(auto|scroll)/.test(st.overflowY) &&
                   el.scrollHeight - el.clientHeight > 80;
    }
    if (!scrollable) continue;
    const before = el.scrollTop;
    el.scrollTop = Math.min(el.scrollTop + delta, el.scrollHeight);
    if (el.scrollTop !== before) moved.push(el.scrollTop);
  }
  window.scrollBy(0, delta);
  return moved.length;
}"""

#: Đưa mọi vùng cuộn về cuối để buộc tải thêm.
SCROLL_END = """() => {
  let count = 0;
  for (const el of [document.scrollingElement, ...document.querySelectorAll('div')]) {
    if (!el) continue;
    if (el === document.scrollingElement) {
      if (document.body.scrollHeight > window.innerHeight + 50) {
        el.scrollTop = el.scrollHeight; count++;
      }
      continue;
    }
    const st = getComputedStyle(el);
    if (/(auto|scroll)/.test(st.overflowY) && el.scrollHeight - el.clientHeight > 80) {
      el.scrollTop = el.scrollHeight; count++;
    }
  }
  return count;
}"""

#: Đếm số thẻ hồ sơ đang có trong DOM.
COUNT_CARDS = """() => {
  const anchors = [...document.querySelectorAll(
    'a[href*="profile.php?id="], a[href^="/people/"], a[href^="https://www.facebook.com/"]')];
  const names = anchors.map(a => (a.innerText || '').trim()).filter(Boolean);
  return {anchors: anchors.length, unique: new Set(names).size,
          text: (document.body.innerText || '').slice(0, 4000)};
}"""

#: Chiều cao nội dung trang — tăng nghĩa là danh sách đã render thêm thẻ.
PAGE_HEIGHT = """() => Math.max(
    document.body.scrollHeight, document.documentElement.scrollHeight,
    document.querySelector('[role="main"]')?.scrollHeight || 0)"""


def normalize_profile_url(value: str) -> str:
    value = (value or "").strip()
    # Bỏ hậu tố tab (/friends_all, /friends) vì collector tự thêm sk=friends.
    value = re.sub(r"/friends(_all)?/?$", "", value)
    if re.fullmatch(r"\d{5,}", value):
        return f"https://www.facebook.com/profile.php?id={value}"
    if "facebook.com/profile.php" in value:
        return value.split("&sk=")[0]
    return value


def parse_friend_total(text: str) -> int | None:
    """Đọc '606 người bạn' / '5.2K friends' thành số nguyên."""
    match = FRIEND_TOTAL_RE.search(text or "")
    if not match:
        return None
    raw = match.group(1).strip().upper().replace(" ", "")
    factor = {"K": 1_000, "M": 1_000_000, "B": 1_000_000_000}
    mult = 1
    if raw and raw[-1] in factor:
        mult = factor[raw[-1]]
        raw = raw[:-1]
    if "," in raw and "." in raw:
        raw = raw.replace(".", "").replace(",", ".")
    elif "," in raw:
        head, _, tail = raw.rpartition(",")
        raw = (head.replace(".", "") + tail) if len(tail) == 3 and head else raw.replace(",", ".")
    elif "." in raw:
        head, _, tail = raw.rpartition(".")
        raw = (head.replace(".", "") + tail) if len(tail) == 3 and head else raw
    try:
        return int(round(float(raw) * mult))
    except ValueError:
        return None


def _json_documents(body: str):
    """Facebook streams JSON objects back-to-back; decode each one and skip noise."""
    text = body.lstrip("\ufeff")
    for prefix in ("for (;;);", "for(;;);"):
        if text.startswith(prefix):
            text = text[len(prefix):]
    decoder = json.JSONDecoder()
    index = 0
    length = len(text)
    while index < length:
        while index < length and text[index] in " \r\n\t":
            index += 1
        if index >= length:
            return
        try:
            value, end = decoder.raw_decode(text, index)
        except json.JSONDecodeError:
            return
        yield value
        index = end


def friend_records(payload) -> list[dict]:
    """Trích xuất mọi hồ sơ bạn bè từ payload GraphQL bất kỳ."""
    found: dict[str, dict] = {}

    def add(user_id: str, name: str, link: str = "", picture: str = "",
            friendship: str = "") -> None:
        link = link if link and "facebook.com" in link else ""
        if user_id in found:
            entry = found[user_id]
            # Link mặc định (profile.php?id=) không được chặn link thật.
            if link and not entry.get("_link_explicit"):
                entry["link"] = link
                entry["_link_explicit"] = True
            if not entry["profile_picture"] and picture:
                entry["profile_picture"] = picture
            return
        found[user_id] = {
            "id": user_id,
            "name": name.strip()[:160],
            "link": link or f"https://www.facebook.com/profile.php?id={user_id}",
            "profile_picture": picture,
            "tagline": "",
            "friendship_status": friendship,
            "_link_explicit": bool(link),
        }

    def visit(node):
        if isinstance(node, dict):
            node_type = (node.get("__typename") or "").lower()
            # Dạng 1: node User/Profile trực tiếp có name + id
            name = node.get("name")
            user_id = node.get("id")
            if (isinstance(name, str) and name.strip()
                    and isinstance(user_id, str) and re.fullmatch(r"\d{5,}", user_id)
                    and (not node_type or "user" in node_type or "friend" in node_type
                         or "profile" in node_type)):
                link = node.get("url") if isinstance(node.get("url"), str) else ""
                if link and "facebook.com" not in link:
                    link = ""
                picture = ""
                image = node.get("image_v2") or node.get("profile_picture")
                if isinstance(image, dict):
                    picture = image.get("uri") or ""
                elif isinstance(image, str):
                    picture = image
                add(user_id, name, link, picture, node.get("friendship_status") or "")

            # Dạng 2: TimelineAppCollection item có title.text + url, id nằm trong action
            title = node.get("title")
            if isinstance(title, dict) and isinstance(title.get("text"), str):
                owner = _deep_first(node, "profile_owner")
                if isinstance(owner, dict) and isinstance(owner.get("id"), str):
                    add(owner["id"], title["text"],
                        node.get("url") if isinstance(node.get("url"), str) else "",
                        _picture_of(node), owner.get("friendship_status") or "")

            # Dạng 3: profile_owner trực tiếp
            if isinstance(node.get("profile_owner"), dict):
                owner = node["profile_owner"]
                if (isinstance(owner.get("id"), str) and isinstance(owner.get("name"), str)
                        and re.fullmatch(r"\d{5,}", owner["id"])):
                    add(owner["id"], owner["name"], "", "",
                        owner.get("friendship_status") or "")

            for value in node.values():
                visit(value)
        elif isinstance(node, list):
            for value in node:
                visit(value)

    visit(payload)
    for record in found.values():
        record.pop("_link_explicit", None)
    return list(found.values())


def _deep_first(node, key: str, depth: int = 0):
    """Tìm giá trị đầu tiên của ``key`` trong cây con (giới hạn độ sâu)."""
    if depth > 30:
        return None
    if isinstance(node, dict):
        if key in node:
            return node[key]
        for value in node.values():
            found = _deep_first(value, key, depth + 1)
            if found is not None:
                return found
    elif isinstance(node, list):
        for value in node:
            found = _deep_first(value, key, depth + 1)
            if found is not None:
                return found
    return None


def _picture_of(node: dict) -> str:
    image = node.get("image_v2") or node.get("image") or node.get("profile_picture")
    if isinstance(image, dict):
        return image.get("uri") or ""
    if isinstance(image, str):
        return image
    return ""


def collect_friends(profile_url: str, state: dict, limit: int = 5000,
                    on_progress: Callable[[int, str], None] | None = None,
                    should_stop: Callable[[], bool] | None = None,
                    headless: bool = False,
                    on_found: Callable[[dict, int], None] | None = None,
                    on_status: Callable[[str], None] | None = None,
                    on_total: Callable[[int | None], None] | None = None,
                    max_rounds: int = 0,
                    idle_rounds: int = DEFAULT_IDLE_ROUNDS,
                    scroll_delay_ms: int = 1500,
                    target_override: int | None = None,
                    control=None) -> dict:
    """Thu danh sách bạn bè, xác minh theo tổng số hiển thị trên trang.

    Chiến lược đã được kiểm chứng thực tế trên profile 606 bạn bè:
    - Cuộn chậm bằng PageDown hiệu quả hơn wheel nhanh (483 vs 459 hồ sơ).
    - Facebook giới hạn số trang mỗi phiên; đổi phiên mới không lấy thêm được.
    - Vì vậy tăng thời gian chờ mỗi vòng, dùng nhiều kiểu cuộn luân phiên, và
      chỉ dừng khi đã đạt tổng hiển thị HOẶC thực sự không còn dữ liệu mới.

    ``max_rounds`` = 0 nghĩa là không giới hạn số vòng cuộn.
    """
    from playwright.sync_api import sync_playwright

    url = normalize_profile_url(profile_url)
    separator = "&" if "?" in url else "?"
    friends_url = f"{url}{separator}sk=friends"
    found: dict[str, dict] = {}
    meta = {
        "source": "graphql", "profile_url": url, "friends_url": friends_url,
        "started_final_url": "", "title": "", "graphql_responses": 0,
        "scrolls": 0, "stopped_early": False, "headless": headless,
        "displayed_total": None, "complete": False, "missing": None,
        "max_rounds": max_rounds, "idle_rounds": idle_rounds,
        "payloads_skipped": 0, "dom_cards": 0, "page_height": 0,
        "strategy": "pagedown+wheel+scrollend, delay=%dms" % scroll_delay_ms,
    }

    def status(message: str) -> None:
        if on_status:
            on_status(message)

    with sync_playwright() as pw:
        status("Đang mở Chrome" + (" ẩn" if headless else " có cửa sổ") + "…")
        from collectors import devtools

        # FFI_DEVTOOLS_PORT bật cổng CDP cho chrome-devtools-mcp (mặc định tắt).
        browser = pw.chromium.launch(channel="chrome", headless=headless,
                                     args=devtools.launch_args())
        context = browser.new_context(storage_state=state, viewport={"width": 1400, "height": 950})
        page = context.new_page()
        context.set_default_timeout(60000)

        def on_response(response):
            if "/api/graphql" not in response.url:
                return
            meta["graphql_responses"] += 1
            try:
                body = response.text()
            except Exception:
                return
            if not body or len(body) > 20_000_000:
                meta["payloads_skipped"] += 1
                return
            for document in _json_documents(body):
                for record in friend_records(document):
                    if record["id"] in found:
                        continue
                    if len(found) >= limit:
                        return
                    found[record["id"]] = record
                    if on_found:
                        on_found(record, len(found))

        page.on("response", on_response)
        status("Đang tải trang bạn bè…")
        page.goto(friends_url, wait_until="domcontentloaded", timeout=90000)
        meta["started_final_url"] = page.url
        meta["title"] = (page.title() or "")[:120]
        page.wait_for_timeout(5000)
        # Facebook huỷ phiên phía máy chủ thì xoá c_user/xs ngay khi tải trang và
        # chỉ hiện trang công khai: dừng hẳn thay vì lưu báo cáo rỗng gây hiểu nhầm.
        missing = session_lost(context.cookies())
        if missing:
            browser.close()
            raise SessionExpiredError(
                "Phiên Facebook đã bị đăng xuất (Facebook xoá cookie "
                + "/".join(missing) + "). Bấm 'Mở Chrome kiểm tra' hoặc chạy "
                "login.bat --open để đăng nhập lại, rồi thu thập lại.")

        try:
            snapshot = page.evaluate(COUNT_CARDS)
            meta["displayed_total"] = parse_friend_total(snapshot.get("text", ""))
        except Exception:
            meta["displayed_total"] = None
        if target_override:
            # Cho phép người dùng/CLI chỉ định tổng số khi trang không hiển thị rõ.
            meta["displayed_total"] = target_override
            meta["total_source"] = "override"
        target = meta["displayed_total"]
        if on_total:
            on_total(target)
        if target:
            status(f"Trang hiển thị {target} bạn bè · mục tiêu lấy đủ")
        else:
            status("Không đọc được tổng số bạn bè hiển thị; sẽ cuộn đến khi hết dữ liệu")

        page.mouse.move(760, 540)
        page.wait_for_timeout(800)

        stopper = IdleStop(idle_rounds)
        round_index = 0
        crashed = False
        while True:
            if should_stop and should_stop():
                meta["stopped_early"] = True
                meta["stop_reason"] = "callback"
                break
            if control is not None:
                if control.is_stopped:
                    meta["stopped_early"] = True
                    meta["stop_reason"] = "user_stop"
                    break
                if control.is_paused and not meta.get("paused_once"):
                    meta["paused_once"] = True
                    status("Đã tạm dừng theo yêu cầu")
                # Chặn tại đây nếu đang tạm dừng; trả False khi người dùng dừng.
                if not control.checkpoint():
                    meta["stopped_early"] = True
                    meta["stop_reason"] = "user_stop"
                    break
            if len(found) >= limit:
                break
            if target and len(found) >= target:
                meta["complete"] = True
                break
            if max_rounds and round_index >= max_rounds:
                break

            round_index += 1
            before = len(found)

            # Bọc toàn bộ thao tác trang: nếu Chrome/trang bị đóng giữa chừng,
            # giữ dữ liệu đã thu và báo trạng thái thay vì văng lỗi.
            try:
                mode = round_index % 3
                if mode == 1:
                    page.keyboard.press("PageDown")
                elif mode == 2:
                    try:
                        page.evaluate(SCROLL_ALL, 1500)
                    except Exception:
                        pass
                    page.mouse.wheel(0, 1500)
                else:
                    try:
                        page.evaluate(SCROLL_END)
                    except Exception:
                        pass
                page.wait_for_timeout(scroll_delay_ms)
                if round_index % 5 == 0:
                    page.wait_for_timeout(1200)
            except Exception as exc:  # noqa: BLE001 - lỗi trình duyệt
                crashed = True
                meta["browser_error"] = type(exc).__name__
                status(f"Trình duyệt đóng giữa chừng ({type(exc).__name__}); "
                       f"giữ {len(found)} hồ sơ đã thu")
                break

            meta["scrolls"] = round_index
            added = len(found) - before
            finished = stopper.update(added)

            if on_progress and (added or round_index % 5 == 0):
                suffix = f"/{target}" if target else ""
                on_progress(len(found), f"Vòng {round_index} — {len(found)}{suffix} hồ sơ")

            # Dừng khi đủ N vòng liên tiếp không có bạn bè mới. Không đếm lại khi
            # chỉ có phản hồi GraphQL rỗng (trạng thái online, quảng cáo…): đó là
            # nguyên nhân bước quét từng chờ thêm vài phút sau khi đã lấy hết.
            if finished:
                status(f"Không còn bạn bè mới sau {stopper.idle} vòng "
                       f"({len(found)} hồ sơ, {meta['graphql_responses']} phản hồi GraphQL) — kết thúc quét")
                meta["stop_reason"] = "exhausted"
                break

        try:
            meta["final_url"] = page.url
        except Exception:
            meta["final_url"] = meta.get("started_final_url", "")
        meta["rounds"] = round_index
        if target:
            meta["missing"] = max(0, target - len(found))
            meta["complete"] = len(found) >= target
        status(
            f"Thu được {len(found)}"
            + (f"/{target}" if target else "")
            + f" hồ sơ sau {round_index} vòng, {meta['graphql_responses']} phản hồi GraphQL"
        )
        try:
            context.close()
            browser.close()
        except Exception:
            pass

    meta["unique_records"] = len(found)
    meta["paused_count"] = getattr(control, "pause_count", 0) if control else 0
    if control is not None and control.is_stopped:
        meta["stop_reason"] = meta.get("stop_reason") or "user_stop"
    return {"metadata": meta, "records": list(found.values())}


def search_url(query: str) -> str:
    return f"https://www.facebook.com/search/people/?q={quote(query)}"
