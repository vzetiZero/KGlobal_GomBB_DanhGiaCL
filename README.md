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

Tạo `.venv`, cài phụ thuộc, cài Chromium engine. Bước cuối kiểm tra phiên đăng
nhập theo thứ tự: `.auth\facebook.json` có sẵn → Chrome đang đăng nhập trên máy
→ hỏi bạn có muốn mở Chrome để đăng nhập ngay.

## Đăng nhập Facebook

Máy mới (hoặc bản mã nguồn mới) **cần một lần đăng nhập**. Hai cách:

```bat
login.bat               :: mở Chrome, đăng nhập, tự lưu .auth\facebook.json
login.bat --from-chrome :: nhập phiên từ Chrome đang dùng (đóng Chrome trước)
login.bat --check       :: kiểm tra phiên hiện có
login.bat --force       :: đăng nhập lại
```

Hoặc chép `.auth\facebook.json` từ máy đã đăng nhập sang cùng thư mục. Tệp là
`storage_state` JSON thuần, không phụ thuộc DPAPI, nên dùng được trên máy khác
khi phiên còn hiệu lực. Trong giao diện, màn hình **Thu thập Chrome** có nút
**Đăng nhập Facebook…**.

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
.venv\Scripts\python.exe main.py --login
.venv\Scripts\python.exe main.py
```

## Build bản di động (.exe)

```bat
build_portable.bat
```

Tạo `dist\FFI-Portable\` tự chứa: exe, giao diện, engine, `vilao.key`,
`.auth\facebook.json`, tài liệu. Chép cả thư mục sang máy khác chạy được,
không cần Python. Máy đích chỉ cần **Google Chrome**.

Phiên hết hạn trên máy đích: nháy đúp `DANG-NHAP.bat` (exe `--login`) để mở
Chrome đăng nhập lại, hoặc chép đè `.auth\facebook.json` mới.

Kiểm tra trước khi dùng: nháy đúp `KIEM-TRA.bat` (hoặc `--self-check`).

Vì sao không kèm `Local State` + `Cookies` của Chrome: cookie mã hoá bằng
DPAPI gắn với (tài khoản Windows + máy), chép sang máy khác không giải mã
được. Bản build dùng `.auth\facebook.json` (JSON thuần) nên di động được.
Chi tiết: `docs/BAN_BUILD_DI_DONG.md`.

## Chẩn đoán bằng Chrome DevTools MCP

`.mcp.json` khai báo [chrome-devtools-mcp](https://github.com/ChromeDevTools/chrome-devtools-mcp)
cho Claude Code. Chạy thu thập với `--devtools-port 9333` (hoặc
`FFI_DEVTOOLS_PORT=9333`), AI gắn vào đúng Chrome đang thu thập để xem
GraphQL, console, DOM. Mặc định tắt. Chi tiết: `docs/CHROME_DEVTOOLS_MCP.md`.

## Mười một màn hình

Tổng quan · Thu thập Chrome · Nhập dữ liệu · Cơ sở dữ liệu · Phân tích chất lượng ·
Tiêu chí nghiệp vụ · Phân tích AI · Phân nhóm · Duyệt kết quả · Báo cáo & Xuất · Cấu hình.

**Cấu hình** cho xem thư mục dữ liệu và **Xoá toàn bộ dữ liệu**: xoá vĩnh viễn báo cáo
JSON/CSV/Excel trong `exports` (phải tích xác nhận và bấm Xoá vĩnh viễn). Phiên `.auth`
và tệp đã xuất ra nơi khác được giữ nguyên.

## Dữ liệu theo UID nguồn

Mỗi lần thu thập là danh sách bạn bè của một người. Báo cáo mới lưu riêng theo
UID của profile đầu vào: `exports/uid-<UID>/ffi-<UID>-<giờ>.json` (+ `.csv`),
kèm `metadata.source_uid`. Báo cáo cũ nằm phẳng trong `exports` vẫn được nhận
theo `profile_url`, không cần di chuyển.

Màn hình **Báo cáo & Xuất** có thẻ **Xuất theo UID nguồn**: chọn UID để mở hoặc
xuất Excel/CSV/JSON của riêng người đó, hoặc **Xuất tất cả theo UID** (mỗi UID
một thư mục con). Tuỳ chọn gộp mọi phiên của cùng UID, loại trùng theo ID bạn bè.

Màn hình **Cơ sở dữ liệu** dùng toàn khung cho bảng (thêm cột BF, Công việc,
Thành phố; sắp xếp số đúng). Bấm tên hồ sơ, nháy đúp hoặc Enter để mở popup chi
tiết, có nút hồ sơ trước/sau và mở trên Facebook.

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
| [`docs/CHROME_DEVTOOLS_MCP.md`](docs/CHROME_DEVTOOLS_MCP.md) | Chẩn đoán bằng chrome-devtools-mcp (AI xem network/console/DOM) |

## Kiểm thử

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v
.venv\Scripts\python.exe tests\smoke_gui.py
.venv\Scripts\python.exe tests\live_control.py
```

**151 unittest** + GUI smoke test 11 màn hình + kiểm thử Dừng/Tạm dừng trên
dữ liệu thật.

## Cấu trúc

```text
facebook_friend_intelligence/
├── main.py                 Điểm khởi động (+ --login)
├── install.bat             Cài đặt + kiểm tra phiên
├── login.bat               Đăng nhập Facebook, lưu .auth\facebook.json
├── ui/                     11 màn hình, theme, widget, toast
├── services/               scoring, importer, ai_summary, excel_export, data_store
├── collectors/             chrome_profile, friends_collector, profile_signals, run_control
├── ffi/                    pipeline, login, copy_chrome, export_auth
├── tests/                  125 test + smoke + live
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
