# Chrome DevTools MCP — chẩn đoán phiên thu thập bằng AI

Tích hợp [chrome-devtools-mcp](https://github.com/ChromeDevTools/chrome-devtools-mcp)
để Claude Code (hoặc agent MCP khác) **nhìn trực tiếp vào Chrome đang thu thập**:
network (GraphQL), console, DOM snapshot, screenshot, hiệu năng.

Dùng khi cần chẩn đoán (thiếu dữ liệu, checkpoint, Facebook đổi giao diện) thay
cho các script trong `tools/diagnostics/`.

## Thành phần

| File | Vai trò |
|---|---|
| `.mcp.json` | Khai báo 2 MCP server cho Claude Code (phạm vi dự án) |
| `collectors/devtools.py` | Bật cổng CDP cho Chrome do Playwright mở (mặc định **tắt**) |
| `ffi/pipeline.py --devtools-port` | Bật cổng từ dòng lệnh |
| `tests/test_devtools.py` | Kiểm thử: tắt mặc định, chỉ 127.0.0.1, chặn cổng bận |

Hai server trong `.mcp.json`:

- **`chrome-devtools`** — gắn vào Chrome của bộ thu thập qua
  `--browserUrl http://127.0.0.1:9333`, bật `--redactNetworkHeaders` để không
  trả cookie/token phiên Facebook về cho AI.
- **`chrome-devtools-isolated`** — tự mở Chrome headless, profile tạm, tự xoá.
  Dùng để thử selector / trang công khai, không đụng phiên đăng nhập.

Cả hai tắt thống kê sử dụng (`--no-usage-statistics`) và không gửi URL lên
CrUX (`--no-performance-crux`).

## Yêu cầu

- Node.js 20+ (`node --version`), Google Chrome.
- Lần đầu `npx` tự tải `chrome-devtools-mcp@latest`.

## Cách dùng

1. Chạy thu thập với cổng DevTools (nên bỏ `--headless` để thấy cửa sổ):

   ```powershell
   .venv\Scripts\python.exe -m ffi.pipeline --chrome-copy .auth\facebook.json --url "<URL profile>" --limit 200 --enrich 0 --devtools-port 9333
   ```

   Hoặc cho giao diện / `collect.bat`:

   ```powershell
   $env:FFI_DEVTOOLS_PORT = "9333"; .venv\Scripts\python.exe main.py
   ```

2. Mở Claude Code trong thư mục dự án, chấp nhận server `chrome-devtools`
   (lần đầu được hỏi), kiểm tra bằng `/mcp`.

3. Hỏi ví dụ:
   - "Liệt kê các request GraphQL tới /api/graphql trong trang hiện tại, cái nào trả ít bạn bè?"
   - "Chụp snapshot trang, danh sách bạn bè đang nằm trong vùng cuộn nào?"
   - "Console có lỗi gì khi cuộn?"

Chrome chỉ mở trong lúc pipeline chạy; MCP gắn được khi cửa sổ còn mở
(giai đoạn thu thập rồi giai đoạn đọc chỉ số, mỗi giai đoạn một Chrome).

## An toàn

- Cổng CDP cho phép **mọi tiến trình trên máy** điều khiển phiên Facebook
  đang đăng nhập. Chỉ bật khi chẩn đoán; luôn gắn `127.0.0.1`.
- Nếu cổng đã bị chiếm (ví dụ Chrome cá nhân bật remote debugging ở 9222),
  bộ thu thập **dừng với lỗi rõ ràng** thay vì để MCP gắn nhầm vào Chrome cá
  nhân. Đổi cổng: đặt `FFI_DEVTOOLS_PORT` và sửa `--browserUrl` trong `.mcp.json`.
- Không bật cổng này trong bản build phát cho người khác.

## Kiểm chứng đã chạy (2026-12-01)

Chrome 158 mở qua đúng đường khởi chạy của bộ thu thập (cổng 9333, trang trống,
không vào Facebook) → `chrome-devtools-mcp` 1.14.0 `initialize` OK, 33 tool,
`list_pages` thấy đúng trang thử.
