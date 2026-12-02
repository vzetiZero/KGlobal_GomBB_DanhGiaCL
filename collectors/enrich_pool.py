"""Hàng đợi đọc chỉ số chạy song song với bước quét danh sách bạn bè.

Trước đây pipeline quét xong toàn bộ danh sách rồi mới mở từng hồ sơ đọc chỉ số
trong một Chrome, nên tổng thời gian = quét + đọc. Ở đây mỗi bạn bè vừa tìm thấy
được đưa ngay vào hàng đợi; N luồng nền, mỗi luồng một Chrome riêng (Playwright
sync chỉ dùng được trong luồng tạo ra nó), lấy việc từ hàng đợi và đọc chỉ số
trong lúc bộ quét vẫn đang cuộn. Khi quét xong chỉ còn phần đuôi hàng đợi.

Tôn trọng ``RunControl``: tạm dừng chặn mọi luồng, dừng thì bỏ phần còn lại.
"""
from __future__ import annotations

import queue
import threading
import time
from contextlib import contextmanager
from typing import Callable, Iterator

#: Giới hạn số luồng: mỗi luồng là một Chrome (~300 MB RAM) và thêm lượt mở trang
#: Facebook đồng thời; nhiều hơn dễ bị giới hạn tốc độ hoặc checkpoint.
MAX_WORKERS = 4
_STOP = object()


@contextmanager
def chrome_page(state: dict, headless: bool) -> Iterator[object]:
    """Một Chrome riêng cho một luồng (không dùng cổng DevTools: bộ quét giữ cổng đó)."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=headless)
        context = browser.new_context(storage_state=state, viewport={"width": 1400, "height": 900})
        try:
            yield context.new_page()
        finally:
            try:
                context.close()
            finally:
                browser.close()


class EnrichPool:
    """Nhận hồ sơ qua ``submit`` trong lúc quét, đọc chỉ số song song bằng N luồng.

    ``on_found(row, done, info)`` được gọi từ luồng nền sau mỗi hồ sơ; ``info`` có
    ``worker`` (1..N), ``submitted``, ``pending``, ``closed`` (đã quét xong chưa).
    """

    def __init__(self, state: dict, workers: int = 2, headless: bool = True,
                 max_items: int | None = None, delay_ms: int = 1200,
                 on_found: Callable[[dict, int, dict], None] | None = None,
                 on_status: Callable[[str], None] | None = None,
                 control=None,
                 opener: Callable[[dict, bool], object] | None = None,
                 reader: Callable[[object, str, str, int], dict] | None = None):
        self.state = state
        self.workers = max(1, min(int(workers), MAX_WORKERS))
        self.headless = headless
        self.max_items = max_items
        self.delay_ms = delay_ms
        self.on_found = on_found
        self.on_status = on_status
        self.control = control
        self.opener = opener or chrome_page
        if reader is None:
            from collectors.profile_signals import read_profile

            reader = read_profile
        self.reader = reader
        self._queue: queue.Queue = queue.Queue()
        self._lock = threading.Lock()
        self._threads: list[threading.Thread] = []
        self._cancel = threading.Event()
        self._closed = False
        self._seen: set[str] = set()
        self.submitted = 0
        self.done = 0
        self.results: dict[str, dict] = {}
        self.errors: list[str] = []
        self.started_at: float | None = None

    # ------------------------------------------------------------ vòng đời
    def start(self) -> "EnrichPool":
        self.started_at = time.monotonic()
        for slot in range(1, self.workers + 1):
            thread = threading.Thread(target=self._run, args=(slot,), daemon=True,
                                      name=f"enrich-{slot}")
            thread.start()
            self._threads.append(thread)
        self._status(f"Mở {self.workers} luồng đọc chỉ số song song với bước quét")
        return self

    def submit(self, user_id: str, url: str = "") -> bool:
        """Đưa một hồ sơ vào hàng đợi. Trả False nếu trùng, đã đủ giới hạn hoặc đã đóng."""
        with self._lock:
            if self._closed or self._cancel.is_set() or not user_id or user_id in self._seen:
                return False
            if self.max_items is not None and self.submitted >= self.max_items:
                return False
            self._seen.add(user_id)
            self.submitted += 1
        self._queue.put((user_id, url))
        return True

    def close(self) -> None:
        """Báo đã quét xong: không nhận thêm, các luồng làm nốt hàng đợi rồi thoát."""
        with self._lock:
            if self._closed:
                return
            self._closed = True
        for _ in self._threads:
            self._queue.put(_STOP)

    def cancel(self) -> None:
        """Dừng ngay: bỏ phần còn trong hàng đợi (dùng khi lỗi hoặc người dùng dừng)."""
        self._cancel.set()
        self.close()

    def join(self, timeout: float | None = None) -> bool:
        """Chờ các luồng xong. Trả True khi tất cả đã kết thúc."""
        deadline = None if timeout is None else time.monotonic() + timeout
        for thread in self._threads:
            remaining = None if deadline is None else max(0.0, deadline - time.monotonic())
            thread.join(remaining)
        return not any(t.is_alive() for t in self._threads)

    @property
    def pending(self) -> int:
        with self._lock:
            return max(0, self.submitted - self.done)

    def ordered(self, ids: list[str]) -> list[dict]:
        with self._lock:
            return [self.results[i] for i in ids if i in self.results]

    # ------------------------------------------------------------ luồng nền
    def _status(self, message: str) -> None:
        if self.on_status:
            try:
                self.on_status(message)
            except Exception:
                pass

    def _stopped(self) -> bool:
        if self._cancel.is_set():
            return True
        if self.control is not None and not self.control.checkpoint():
            self._cancel.set()
            return True
        return False

    def _run(self, slot: int) -> None:
        try:
            with self.opener(self.state, self.headless) as page:
                while True:
                    item = self._queue.get()
                    if item is _STOP:
                        return
                    if self._stopped():
                        continue  # bỏ qua phần còn lại, vẫn chờ _STOP để thoát gọn
                    user_id, url = item
                    row = self.reader(page, user_id, url, self.delay_ms)
                    with self._lock:
                        self.results[user_id] = row
                        self.done += 1
                        done = self.done
                        info = {"worker": slot, "submitted": self.submitted,
                                "pending": max(0, self.submitted - self.done),
                                "closed": self._closed}
                    if self.on_found:
                        try:
                            self.on_found(row, done, info)
                        except Exception:
                            pass
        except Exception as exc:  # Chrome không mở được, mất kết nối…
            with self._lock:
                self.errors.append(f"luồng {slot}: {type(exc).__name__}: {exc}")
            self._status(f"Luồng đọc chỉ số {slot} dừng do lỗi: {type(exc).__name__}")
            # Nhường việc cho luồng khác: luồng lỗi không lấy thêm từ hàng đợi.
