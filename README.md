# Facebook Friend Intelligence (FFI)

Công cụ desktop thu thập danh sách bạn bè từ một profile Facebook (trong phạm vi
phiên được phép), đánh giá chất lượng dữ liệu và mức phù hợp nghiệp vụ, phân nhóm
và xuất báo cáo.

PySide6 · Playwright · Chrome thật · Python 3.12 · Excel/CSV/JSON · AI tổng hợp

> **Phạm vi sử dụng:** chỉ chạy với phiên đăng nhập và dữ liệu mà bạn có quyền sử
> dụng. Công cụ không vượt quyền riêng tư, không tự động nhắn tin, không kết luận
> một người là tài khoản giả.

---

## Tính năng

| Nhóm | Chức năng |
|---|---|
| Thu thập | Qua Chrome thật, có/không headless, bắt GraphQL, cuộn tới khi đủ |
| Điều khiển | Bắt đầu · Tạm dừng · Tiếp tục · Dừng (giữ dữ liệu đã thu) |
| Nhập liệu | CSV/XLSX/JSON, ánh xạ cột, preview, loại trùng, validate |
| Đánh giá | DQ (chất lượng dữ liệu) + BF (phù hợp nghiệp vụ) + tầm ảnh hưởng |
| Phân nhóm | 7 nhãn có ngưỡng cấu hình được |
| Duyệt | Ghi đè nhãn kèm lý do, lưu lịch sử |
| AI | Tổng hợp bằng model trong cấu hình OpenCode |
| Xuất | Excel 6 sheet · CSV · JSON |

## Cài đặt

```bat
install.bat
```

Tạo/ sửa `.venv`, cài phụ thuộc, cài Chromium, rồi thử tạo bản sao profile
Chrome qua VSS. Bước sao chép profile là **tùy chọn**: nếu Chrome đang mở hoặc
máy không bật VSS, installer vẫn hoàn tất và chỉ cảnh báo. Làm lại sau bằng:

```bat
:: đóng hoàn toàn Chrome trước
.venv\Scripts\python.exe -m ffi.copy_chrome
```

## Chạy

```bat
run.bat        :: mở giao diện
collect.bat    :: thu thập headless + AI + mở giao diện
```

Thủ công:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m playwright install chromium
.venv\Scripts\python.exe -m ffi.copy_chrome
.venv\Scripts\python.exe main.py
```

## Build bản di động (.exe)

```bat
build_portable.bat
```

Tạo `dist\FFI-Portable\` tự chứa: exe, giao diện, engine, `vilao.key`,
`.auth\facebook.json`, tài liệu. Chép cả thư mục sang máy khác chạy được,
không cần Python. Máy đích chỉ cần **Google Chrome**.

Kiểm tra trước khi dùng: nháy đúp `KIEM-TRA.bat` (hoặc `--self-check`).

Vì sao không kèm `Local State` + `Cookies` của Chrome: cookie mã hoá bằng
DPAPI gắn với (tài khoản Windows + máy), chép sang máy khác không giải mã
được. Bản build dùng `.auth\facebook.json` (JSON thuần) nên di động được.
Chi tiết: `docs/BAN_BUILD_DI_DONG.md`.

## Mười màn hình

Tổng quan · Thu thập Chrome · Nhập dữ liệu · Cơ sở dữ liệu · Phân tích chất lượng ·
Tiêu chí nghiệp vụ · Phân tích AI · Phân nhóm · Duyệt kết quả · Báo cáo & Xuất.

## Điểm số

Ba trục **độc lập**, không gộp thành một điểm về giá trị con người:

| Trục | Câu hỏi | Ghi chú |
|---|---|---|
| **DQ** | Dữ liệu có đủ để tin dùng? | `0.35C + 0.30V + 0.20R + 0.15S` |
| **BF** | Có phù hợp tiêu chí chiến dịch? | `Σ(wᵢsᵢ)/Σwᵢ`, chỉ tính tiêu chí có bằng chứng |
| **Tầm ảnh hưởng** | Follow/bạn bè quan sát được | Ngưỡng 1K / 10K / 100K |
| **Mức quan sát** | Mở / hạn chế / khóa | Khóa trang là hạn chế, không phải "kém" |

Thiếu mô tả nghề nghiệp → `BF = null` → **Insufficient Data**. Follow cao **không**
tự tạo BF. Trang khóa → nhãn riêng **Locked Profile**, không xếp `Low Match`.

## Độ đầy đủ danh sách

Báo cáo ghi rõ tổng số hiển thị và phần thiếu:

```json
"summary": { "profiles": 483, "displayed_total": 606, "complete": false, "missing": 123 }
```

Dashboard hiện `độ đầy đủ 483/606 (80%) — Facebook không trả thêm`. Không báo "đã
lấy đủ" khi `complete = false`.

Chi tiết chẩn đoán: [`docs/CHAN_DOAN_MAT_DU_LIEU.md`](docs/CHAN_DOAN_MAT_DU_LIEU.md).

## Tài liệu

| File | Nội dung |
|---|---|
| [`docs/CO_CHE_VA_PNL.md`](docs/CO_CHE_VA_PNL.md) | Cơ chế, method, đã làm, sẽ làm, rủi ro, P&L |
| [`docs/CHAN_DOAN_MAT_DU_LIEU.md`](docs/CHAN_DOAN_MAT_DU_LIEU.md) | Chẩn đoán mất 20–25% dữ liệu |
| [`docs/THEME.md`](docs/THEME.md) | Hướng dẫn sửa giao diện theo unslop |
| [`docs/BAO_CAO_TONG_HOP.md`](docs/BAO_CAO_TONG_HOP.md) | Tổng hợp dự án |
| [`docs/KIEM_THU_THUC_TE.md`](docs/KIEM_THU_THUC_TE.md) | Kết quả kiểm thử thật |
| [`docs/CHROME_DEVTOOLS_MCP.md`](docs/CHROME_DEVTOOLS_MCP.md) | Tích hợp chrome-devtools-mcp để agent soi trang bạn bè |

## Phiên đăng nhập và danh sách bị ẩn

```bat
.venv\Scripts\python.exe main.py --login      :: mở Chrome, đăng nhập, lưu .auth\facebook.json
```

Tool chỉ lấy được danh sách bạn bè mà **tài khoản đang đăng nhập được Facebook cho
xem**. Nếu tab Bạn bè chỉ có "Đang theo dõi"/"Người theo dõi" (không có "Tất cả bạn
bè"), báo cáo ghi `stop_reason: friends_hidden` và 0 hồ sơ — kể cả khi đầu trang vẫn
ghi "N người bạn". Khi đó cần đăng nhập bằng tài khoản xem được danh sách.

## Gỡ lỗi bằng chrome-devtools-mcp

```bat
tools\devtools_chrome.bat     :: Chrome + phiên Facebook + cổng 9222
```

Cấu hình MCP có sẵn cho OpenCode (`opencode.json`); mẫu cho Claude Code và VS Code
nằm trong `tools/mcp_templates/`. Cần Node.js LTS. Chi tiết:
[`docs/CHROME_DEVTOOLS_MCP.md`](docs/CHROME_DEVTOOLS_MCP.md).

## Kiểm thử

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v
.venv\Scripts\python.exe tests\smoke_gui.py
.venv\Scripts\python.exe tests\live_control.py
```

**100 unittest** + GUI smoke test 10 màn hình + kiểm thử Dừng/Tạm dừng trên
dữ liệu thật.

## Cấu trúc

```text
facebook_friend_intelligence/
├── main.py                 Điểm khởi động
├── ui/                     10 màn hình, theme, widget, toast
├── services/               scoring, importer, ai_summary, excel_export
├── collectors/             chrome_profile, friends_collector, profile_signals, run_control
├── ffi/                    pipeline, copy_chrome
├── tests/                  100 test + smoke + live
├── tools/diagnostics/      Script chẩn đoán (không chạy trong CI)
├── legacy_demo/            Bản demo Tkinter cũ, giữ tham chiếu
└── docs/                   Tài liệu
```

## Giấy phép và ghi công

- Giao diện tham khảo phương pháp **unslop** của Damir Sokolovsky
  ([@heydamir](https://x.com/heydamir)), CC BY 4.0.
- Tham khảo hướng Selenium + đăng nhập: [n0kovo/fb_friend_list_scraper](https://github.com/n0kovo/fb_friend_list_scraper).

## Giới hạn đã biết

- Facebook giới hạn phân trang mỗi phiên: thực đo 483/606 trên profile 606 bạn bè.
- Ba phiên Chrome mới đều dừng ở cùng mốc → giới hạn phía Facebook, không phải lỗi code.
- Headless giảm khác biệt fingerprint nhưng không đảm bảo tuyệt đối tránh checkpoint.
- Chưa đóng gói PyInstaller, chưa kiểm thử 50.000 dòng.
https://drive.google.com/drive/folders/1gW-hnk47WmWZPpavji_OyIKGaNtxEx2b
