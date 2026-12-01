"""Thu thập danh sách bạn bè qua GraphQL trong phiên Chrome thật.

Bài học từ chẩn đoán thực tế (profile 606 bạn bè chỉ lấy được ~290):
- Facebook trả ~7-8 hồ sơ mỗi phản hồi GraphQL, cần hàng trăm phản hồi cho
  profile lớn. Dừng sau 16 vòng "không tăng" là quá sớm.
- Danh sách nằm trong dialog/cột cuộn riêng, nên `mouse.wheel` chỉ có tác dụng
  khi trỏ chuột vào đúng vùng cuộn; phải cuộn cả window và mọi container cuộn.
- Trang hiển thị tổng số bạn bè ("606 người bạn"); dùng số đó làm mục tiêu xác
  minh, không dừng chỉ vì "thấy đủ lâu".
"""
from __future__ import annotations

import json
import os
import re
from typing import Callable

from urllib.parse import quote


def devtools_launch_args() -> list[str]:
    """Đối số mở cổng debug khi đặt FFI_DEVTOOLS_PORT (cho chrome-devtools-mcp gắn vào)."""
    port = (os.environ.get("FFI_DEVTOOLS_PORT") or "").strip()
    return [f"--remote-debugging-port={int(port)}"] if port.isdigit() else []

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


_ALL_FRIENDS_TAB = ("tất cả bạn bè", "all friends")
_FOLLOWERS_TAB = ("người theo dõi", "followers")
_FOLLOWING_TAB = ("đang theo dõi", "following")


_NO_FRIENDS_SHOWN = ("không có bạn bè để hiển thị", "no friends to show")


def friends_list_hidden(page_text: str, displayed_total: int | None = None) -> bool:
    """Nhận diện tab Bạn bè bị ẩn với người xem hiện tại.

    Khi chủ profile ẩn danh sách bạn bè, tab Bạn bè chỉ còn "Người theo dõi"
    và/hoặc "Đang theo dõi", không có "Tất cả bạn bè". Dòng "N người bạn" ở đầu
    trang VẪN có thể hiện (đã gặp thực tế: 61 người bạn nhưng chỉ có tab Đang theo
    dõi), nên ``displayed_total`` không chứng minh được danh sách xem được.
    """
    low = (page_text or "").lower()
    if any(key in low for key in _ALL_FRIENDS_TAB):
        return False
    if any(key in low for key in _NO_FRIENDS_SHOWN):
        return True
    return any(k in low for k in _FOLLOWERS_TAB) or any(k in low for k in _FOLLOWING_TAB)


def is_friends_list_query(friendly_name: str) -> bool:
    """Request GraphQL có phải query danh sách bạn bè (vd
    ``ProfileCometAppCollectionNonSelfFriendsListRendererPaginationQuery``)?"""
    return "friendslist" in (friendly_name or "").lower()


#: Số vòng chờ thêm sau khi Facebook đã báo has_next_page=false (phòng phản hồi
#: cuối đến trễ). Nhỏ hơn nhiều so với idle_rounds nên tài khoản nhỏ xong nhanh.
END_GRACE_ROUNDS = 8


def idle_stop_reason(idle: int, idle_rounds: int, has_next_page: bool | None,
                     found: int = 0, target: int | None = None) -> str | None:
    """Quyết định có dừng cuộn không, theo số vòng không có hồ sơ mới.

    - ``has_next_page is False`` và KHÔNG thiếu so với tổng hiển thị: Facebook báo
      hết → dừng sau ``END_GRACE_ROUNDS``.
    - Đã biết tổng (``target``) mà ``found < target``: không bao giờ dừng nhanh,
      chờ đủ ``idle_rounds`` (tín hiệu "hết" có thể đến từ khung xem trước).
    - ``has_next_page is True``: còn trang → cho cuộn tới ``2 × idle_rounds``.
    - Không rõ (``None``): dừng sau ``idle_rounds`` như trước.
    Luôn trả về một lý do khi idle đủ lớn, nên vòng lặp chắc chắn kết thúc.
    """
    short_of_target = bool(target) and found < target
    if (has_next_page is False and not short_of_target
            and idle >= min(idle_rounds, END_GRACE_ROUNDS)):
        return "end_of_list"
    if has_next_page is True:
        return "stalled" if idle >= idle_rounds * 2 else None
    return "exhausted" if idle >= idle_rounds else None


def friends_page_info(payload) -> dict | None:
    """Đọc ``page_info`` của danh sách bạn bè (``pageItems`` hoặc ``edges``).

    Trả ``{"has_next_page": bool, "end_cursor": str}`` của trang cuối gặp được,
    hoặc ``None`` nếu payload không có. Chỉ nên gọi cho payload đã có hồ sơ bạn
    bè, để không lẫn ``page_info`` của các query khác trên trang.
    """
    result: dict | None = None

    def visit(node, depth: int = 0) -> None:
        nonlocal result
        if depth > 40:
            return
        if isinstance(node, dict):
            info = node.get("page_info")
            if (isinstance(info, dict) and isinstance(info.get("has_next_page"), bool)
                    and ("edges" in node or "pageItems" in node or "items" in node)):
                result = {"has_next_page": info["has_next_page"],
                          "end_cursor": info.get("end_cursor") or ""}
            for value in node.values():
                visit(value, depth + 1)
        elif isinstance(node, list):
            for value in node:
                visit(value, depth + 1)

    visit(payload)
    return result


def collect_friends(profile_url: str, state: dict, limit: int = 5000,
                    on_progress: Callable[[int, str], None] | None = None,
                    should_stop: Callable[[], bool] | None = None,
                    headless: bool = False,
                    on_found: Callable[[dict, int], None] | None = None,
                    on_status: Callable[[str], None] | None = None,
                    on_total: Callable[[int | None], None] | None = None,
                    max_rounds: int = 0,
                    idle_rounds: int = 45,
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
        # Tín hiệu phân trang từ chính payload danh sách bạn bè:
        # None = chưa thấy, True = Facebook báo còn trang, False = hết danh sách.
        "friend_payloads": 0, "has_next_page": None, "end_cursor_seen": False,
        "friends_hidden": False, "friends_list_payloads": 0,
        "strategy": "pagedown+wheel+scrollend, delay=%dms" % scroll_delay_ms,
    }

    def status(message: str) -> None:
        if on_status:
            on_status(message)

    with sync_playwright() as pw:
        status("Đang mở Chrome" + (" ẩn" if headless else " có cửa sổ") + "…")
        debug_args = devtools_launch_args()
        browser = pw.chromium.launch(channel="chrome", headless=headless, args=debug_args)
        if debug_args:
            meta["devtools_port"] = debug_args[0].split("=")[1]
            status(f"Cổng DevTools mở tại http://127.0.0.1:{meta['devtools_port']} "
                   "(chrome-devtools-mcp có thể gắn vào)")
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
            if meta.get("friends_hidden"):
                return
            try:
                friendly = response.request.headers.get("x-fb-friendly-name", "") or ""
            except Exception:
                friendly = ""
            # Chỉ query phân trang danh sách bạn bè mới cho tín hiệu has_next_page
            # đáng tin; khung xem trước bạn bè / bạn chung cũng có page_info riêng.
            is_friends_list = is_friends_list_query(friendly)
            for document in _json_documents(body):
                records = friend_records(document)
                if records:
                    meta["friend_payloads"] += 1
                    info = friends_page_info(document) if is_friends_list else None
                    if is_friends_list:
                        meta["friends_list_payloads"] += 1
                    if info is not None:
                        meta["has_next_page"] = info["has_next_page"]
                        meta["end_cursor_seen"] = bool(info["end_cursor"])
                for record in records:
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

        try:
            snapshot = page.evaluate(COUNT_CARDS)
            meta["displayed_total"] = parse_friend_total(snapshot.get("text", ""))
        except Exception:
            meta["displayed_total"] = None
        try:
            page_text = page.inner_text("body")[:40000]
        except Exception:
            page_text = ""
        meta["friends_hidden"] = (not target_override
                                  and friends_list_hidden(page_text, meta["displayed_total"]))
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

        if meta["friends_hidden"]:
            # Tab Bạn bè chỉ có Người theo dõi / Đang theo dõi: Facebook không cho
            # phiên này xem danh sách bạn bè. Hồ sơ bắt được lúc tải trang thuộc
            # danh sách theo dõi/bạn chung, không phải bạn bè -> không đưa vào.
            meta["discarded_records"] = len(found)
            found.clear()
            meta["stop_reason"] = "friends_hidden"
            status("Danh sách bạn bè của profile này bị ẩn với tài khoản đang đăng nhập "
                   "(tab Bạn bè chỉ có Người theo dõi / Đang theo dõi). Cần đăng nhập bằng "
                   "tài khoản xem được danh sách, ví dụ chính chủ profile.")

        page.mouse.move(760, 540)
        page.wait_for_timeout(800)

        idle = 0
        round_index = 0
        crashed = False
        # Trần an toàn tuyệt đối: dù logic dừng có thay đổi, vòng cuộn không bao
        # giờ chạy quá mức này. Chỉ áp dụng khi caller không tự đặt max_rounds.
        absolute_cap = max(idle_rounds * 6, (target or 0) * 4, 600)
        while True:
            if meta["friends_hidden"]:
                break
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
            if not max_rounds and round_index >= absolute_cap:
                meta["stopped_early"] = True
                meta["stop_reason"] = "safety_cap"
                status(f"Chạm trần an toàn {absolute_cap} vòng — kết thúc để tránh lặp vô hạn")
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
            idle = 0 if added else idle + 1

            if on_progress and (added or round_index % 5 == 0):
                suffix = f"/{target}" if target else ""
                on_progress(len(found), f"Vòng {round_index} — {len(found)}{suffix} hồ sơ")

            # Dừng thật sự: đã qua `idle_rounds` vòng liên tiếp KHÔNG có hồ sơ
            # bạn bè MỚI. Trước đây điều kiện thoát dựa vào tổng
            # `graphql_responses`, nhưng mỗi lần cuộn Facebook bắn nhiều request
            # /api/graphql không liên quan (telemetry, prefetch, UI) nên bộ đếm
            # luôn tăng -> `graphql_responses <= last_responses` gần như không
            # bao giờ đúng -> idle bị reset về 0 -> cuộn vô hạn khi tổng hiển
            # thị lớn hơn số bạn bè thực sự liệt kê được (vd trang ghi 62 nhưng
            # chỉ liệt kê 59). Nay chốt theo số hồ sơ mới (hữu hạn) nên luôn dừng.
            # Thêm tín hiệu `has_next_page` từ payload bạn bè: hết danh sách thật
            # thì dừng nhanh; Facebook báo còn trang thì cuộn thêm (có giới hạn).
            reason = idle_stop_reason(idle, idle_rounds, meta["has_next_page"],
                                      found=len(found), target=target)
            if reason:
                progress = f"{len(found)}" + (f"/{target}" if target else "") + " hồ sơ"
                messages = {
                    "end_of_list": f"Facebook báo hết danh sách (has_next_page=false) — {progress}",
                    "exhausted": f"Không còn hồ sơ mới sau {idle} vòng — {progress}",
                    "stalled": (f"Facebook báo còn trang nhưng không tải thêm sau {idle} vòng"
                                f" — {progress}"),
                }
                status(messages[reason] + f", {meta['friend_payloads']} payload bạn bè — kết thúc")
                meta["stop_reason"] = reason
                meta["plateau"] = True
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
