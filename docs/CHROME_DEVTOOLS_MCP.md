# Tích hợp chrome-devtools-mcp

[chrome-devtools-mcp](https://github.com/ChromeDevTools/chrome-devtools-mcp) là MCP
server cho agent (OpenCode, Claude Code, VS Code Copilot…) điều khiển và soi một
Chrome đang chạy: request mạng, DOM, console, ảnh chụp, hiệu năng. Trong dự án này
nó dùng để **gỡ lỗi collector**: xem trực tiếp request GraphQL của trang bạn bè,
cấu trúc DOM và lý do danh sách không tải thêm.

## Cách hoạt động

```text
tools/devtools_chrome.bat ──► Chrome thật + phiên .auth/facebook.json
                               + --remote-debugging-port=9222
                                        ▲
agent (OpenCode/Claude Code/VS Code) ──► chrome-devtools-mcp --browser-url=http://127.0.0.1:9222
```

MCP server **gắn vào** Chrome do dự án mở (đã có phiên Facebook), không tự mở
Chrome trống. Hồ sơ Chrome là thư mục tạm, xoá khi đóng; Chrome chính của bạn
không bị đụng tới.

## Yêu cầu

| Thành phần | Ghi chú |
|---|---|
| Node.js LTS + npx | `npx` tải `chrome-devtools-mcp@latest` khi agent khởi động |
| Google Chrome | Bản stable |
| Phiên Facebook | `.auth/facebook.json` (tạo bằng `main.py --login`) |

## Cấu hình đã có sẵn trong repo

| Client | File | Ghi chú |
|---|---|---|
| OpenCode | `opencode.json` | khối `mcp.chrome-devtools`, `type: local` — dùng được ngay |
| Claude Code | `tools/mcp_templates/claude-code.mcp.json` | chép thành `.mcp.json` ở gốc dự án |
| VS Code (Copilot) | `tools/mcp_templates/vscode.mcp.json` | chép thành `.vscode/mcp.json` |

Chép hai mẫu vào đúng chỗ (chạy một lần ở gốc dự án):

```bat
copy tools\mcp_templates\claude-code.mcp.json .mcp.json
mkdir .vscode 2>nul & copy tools\mcp_templates\vscode.mcp.json .vscode\mcp.json
```

Cả ba đều chạy:

```text
cmd /c npx -y chrome-devtools-mcp@latest --browser-url=http://127.0.0.1:9222
    --no-usage-statistics --no-performance-crux
```

`cmd /c` để `npx.cmd` chạy được trên Windows. `--no-usage-statistics` và
`--no-performance-crux` tắt gửi thống kê và URL trace ra ngoài, vì trang đang xem
chứa dữ liệu cá nhân.

## Dùng

**Cách 1 — trình duyệt gỡ lỗi riêng**

```bat
tools\devtools_chrome.bat
:: hoặc
.venv\Scripts\python.exe tools\devtools_chrome.py --url "https://www.facebook.com/profile.php?id=..." --port 9222
```

Mở agent trong thư mục dự án và yêu cầu, ví dụ: *"liệt kê request GraphQL có
x-fb-friendly-name chứa FriendsList trên tab hiện tại"*, *"chụp màn hình tab bạn bè"*,
*"đếm thẻ bạn bè trong DOM"*. Đóng cửa sổ Chrome để kết thúc.

**Cách 2 — soi đúng phiên thu thập**

```bat
.venv\Scripts\python.exe -m ffi.pipeline --chrome-copy .auth\facebook.json --url <profile> --enrich 0 --devtools-port 9222
```

hoặc đặt biến môi trường `FFI_DEVTOOLS_PORT=9222` trước khi chạy GUI. Nên tắt
headless để thấy cửa sổ. Log ghi `Cổng DevTools mở tại http://127.0.0.1:9222`.

## Bảo mật

- MCP server đưa nội dung trình duyệt cho agent (và nhà cung cấp model mà agent
  dùng). Chỉ dùng với phiên và dữ liệu bạn được phép.
- Cổng 9222 chỉ nghe trên máy (127.0.0.1); không mở ra mạng ngoài.
- Không commit `.auth/`, `vilao.key` (đã chặn trong `.gitignore`).
