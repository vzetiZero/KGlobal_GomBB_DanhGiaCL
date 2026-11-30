"""Điều khiển tác vụ thu thập: chạy, tạm dừng, tiếp tục, dừng.

Collector gọi ``checkpoint()`` ở đầu mỗi vòng cuộn. Khi người dùng bấm tạm
dừng, ``checkpoint()`` chặn lại (không tiêu tốn CPU) cho tới khi tiếp tục hoặc
dừng. Trạng thái chỉ đổi qua khoá, an toàn giữa GUI thread và worker thread.
"""
from __future__ import annotations

import threading


class RunControl:
    """Cờ điều khiển an toàn luồng cho một tác vụ dài."""

    RUNNING = "running"
    PAUSED = "paused"
    STOPPED = "stopped"

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._resume_event = threading.Event()
        self._resume_event.set()          # mặc định: chạy
        self._state = self.RUNNING
        self._stop_requested = False
        self.pause_count = 0

    # ---- lệnh từ GUI ------------------------------------------------
    def pause(self) -> bool:
        with self._lock:
            if self._state != self.RUNNING:
                return False
            self._state = self.PAUSED
            self._resume_event.clear()
            self.pause_count += 1
            return True

    def resume(self) -> bool:
        with self._lock:
            if self._state != self.PAUSED:
                return False
            self._state = self.RUNNING
            self._resume_event.set()
            return True

    def stop(self) -> bool:
        with self._lock:
            if self._state == self.STOPPED:
                return False
            self._state = self.STOPPED
            self._stop_requested = True
            self._resume_event.set()      # đánh thức nếu đang tạm dừng
            return True

    # ---- truy vấn ---------------------------------------------------
    @property
    def state(self) -> str:
        with self._lock:
            return self._state

    @property
    def is_paused(self) -> bool:
        return self.state == self.PAUSED

    @property
    def is_stopped(self) -> bool:
        return self.state == self.STOPPED

    def should_stop(self) -> bool:
        with self._lock:
            return self._stop_requested

    # ---- dùng trong worker -----------------------------------------
    def checkpoint(self, on_pause=None) -> bool:
        """Chặn khi đang tạm dừng. Trả ``False`` nếu đã yêu cầu dừng hẳn."""
        if self.is_stopped:
            return False
        if self.is_paused:
            if on_pause:
                on_pause()
            # Chờ tới khi được tiếp tục hoặc dừng; event được set trong cả hai.
            while not self._resume_event.wait(timeout=0.25):
                pass
        return not self.is_stopped
