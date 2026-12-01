"""Mở cổng Chrome DevTools (CDP) cho chrome-devtools-mcp gắn vào khi chẩn đoán.

Mặc định TẮT. Bật bằng biến môi trường ``FFI_DEVTOOLS_PORT`` (ví dụ 9333) hoặc
``python -m ffi.pipeline --devtools-port 9333``. Khi bật, Chrome do Playwright
khởi chạy sẽ lắng nghe ở ``http://127.0.0.1:<port>`` để MCP server
``chrome-devtools`` (xem ``.mcp.json``) xem network/console/DOM trực tiếp.

Cảnh báo: cổng gỡ lỗi cho phép mọi tiến trình trên máy điều khiển phiên
Facebook đang đăng nhập. Chỉ bật khi đang chẩn đoán, luôn gắn vào 127.0.0.1.
"""
from __future__ import annotations

import os
import socket

ENV_VAR = "FFI_DEVTOOLS_PORT"
#: 9222 hay bị Chrome cá nhân chiếm (chrome://inspect) nên dùng 9333.
DEFAULT_PORT = 9333


def port() -> int | None:
    """Cổng đang bật, hoặc ``None`` nếu tắt. Giá trị sai → ValueError rõ ràng."""
    raw = os.environ.get(ENV_VAR, "").strip()
    if not raw or raw == "0":
        return None
    if not raw.isdigit() or not 1024 <= int(raw) <= 65535:
        raise ValueError(f"{ENV_VAR}={raw!r} không hợp lệ; dùng số cổng 1024-65535.")
    return int(raw)


def launch_args() -> list[str]:
    """Đối số Chrome thêm vào ``chromium.launch(args=...)``; rỗng khi tắt."""
    value = port()
    if value is None:
        return []
    if port_in_use(value):
        # Nếu cổng đã bị chiếm, Chrome mới không mở được cổng và MCP sẽ gắn nhầm
        # vào trình duyệt khác (thường là Chrome cá nhân) → dừng hẳn, báo rõ.
        raise RuntimeError(
            f"Cổng DevTools {value} đang bị tiến trình khác dùng. "
            f"Đặt {ENV_VAR} sang cổng khác và sửa --browserUrl trong .mcp.json.")
    return [
        f"--remote-debugging-port={value}",
        "--remote-debugging-address=127.0.0.1",
    ]


def port_in_use(value: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", value)) == 0


def enable(value: int | None) -> None:
    """Bật/tắt cho tiến trình hiện tại (dùng bởi tham số dòng lệnh)."""
    if value:
        os.environ[ENV_VAR] = str(value)
        port()  # kiểm tra hợp lệ ngay
    else:
        os.environ.pop(ENV_VAR, None)


def browser_url() -> str | None:
    value = port()
    return f"http://127.0.0.1:{value}" if value else None
