# Báo cáo tổng hợp dự án

Ngày: 01/12/2026 · Windows · Python 3.12 · Chrome 158.0.8127.88

## 1. Hai dự án đã được gộp

| Trước | Xử lý |
|---|---|
| `facebook-friends-demo` (Tkinter, demo ngoại tuyến) | Chuyển `legacy_demo/` vào dự án chính, giữ 13 test làm tham chiếu; thư mục gốc đã xoá |
| `facebook_friend_intelligence` (PySide6 + Chrome thật) | Giữ làm dự án chính, bổ sung GUI 10 màn hình, import engine, AI, headless |

Kết quả: **một** dự án tại `C:\Users\Administrator\Desktop\TOOL\facebook_friend_intelligence`, có `.venv` riêng.

## 2. Giao diện theo mockup

Đã dựng 10 màn hình bằng `QMainWindow` + `QListWidget` sidebar + `QStackedWidget`:

Dashboard · Import Center · Thu thập Chrome · Friend Database · Quality Analyzer ·
Business Evaluator · AI Analyzer · Classification · Review Center · Reports & Export.

**Profile Analysis** dùng thanh điểm đúng mockup: nhãn trái, `xx/100` phải, thanh màu
(xanh lá = DQ, xanh dương = BF, cam = Coverage), chip trạng thái bên dưới.
KPI dạng thẻ lớn 30px giống ảnh tham chiếu.

Ảnh chụp thực tế: `docs/screens/` (dashboard, database, classification, evaluator, ai).

## 3. AI dùng model trong config OpenCode

Nguồn cấu hình: `~/.config/opencode/opencode.json`

```json
"providers": {"vilao": {"settings": {"baseURL": "https://api.vilao.ai/v1",
  "apiKey": "{file:~/.config/opencode/vilao.key}"}}}
```

Đã xác nhận đọc được key qua placeholder `{file:...}` và gọi thành công:

| Hạng mục | Kết quả |
|---|---|
| Model dùng | `gpt-6.2-astra` (có trong danh sách: deepseek-v4.1-flash, claude-haiku-5-5, gpt-6.2-astra, gpt-5.6-luna) |
| Endpoint | `POST /v1/chat/completions`, JSON mode |
| Kết quả | `summary`, 4 nhóm, `observations`, `cautions`, `next_actions` |
| Lưu | `metadata.ai_summary`, sheet `AI_Summary` trong Excel |
| Lỗi xử lý | HTTPError, thiếu key, JSON sai schema đều có thông báo riêng |

Prompt hệ thống bắt buộc: không thêm sự kiện ngoài JSON, không suy đoán thuộc tính nhạy cảm,
không kết luận tài khoản giả, follow cao ≠ phù hợp nghiệp vụ.

## 4. Thu thập thật, có headless

```powershell
python -m ffi.pipeline --headless --ai --chrome-copy <copy> --url <profile> --limit 2000 --enrich 40
```

| Hạng mục | Kết quả |
|---|---|
| Bản ghi | 59 |
| Đã enrich | 40 |
| Tầng ảnh hưởng cao | 12 |
| Quan sát tốt | 28 |
| Hạn chế thông tin | 31 |
| Bị khóa | 0 |
| Phản hồi GraphQL | 22 |
| HTTP | 200, không login form, không checkpoint |

Headless dùng cùng Chrome binary và cookies nên giảm khác biệt fingerprint so với
Chromium mặc định; đã kiểm chứng đọc đúng số bạn bè (5.262) và follow (5.2K).

## 5. Import Engine

Hỗ trợ CSV (UTF-8 BOM, cp1258), XLSX, JSON. Gợi ý ánh xạ theo alias tiếng Việt/Anh,
người dùng sửa được trong GUI. Loại trùng theo ID → URL chuẩn hóa; **không** gộp theo tên.
Validate phân biệt `error` (không dùng được) và `warning` (thiếu mô tả → BF null).

Kiểm thử thật: 3 dòng CSV → 2 hồ sơ, 1 trùng, 2 cảnh báo, BF 49.5 và 17.7.

## 6. Kiểm thử

```text
Ran 50 tests ... OK
GUI_SMOKE_OK screens=10 profiles=59 high_reach=12
GUI_SMOKE (legacy) 13 tests ... OK
AI_GUI_OK (gọi model thật, 2669 ký tự)
```

| Bộ test | Số lượng | Nội dung |
|---|---|---|
| `test_scoring.py` | 12 | parse số VN, tín hiệu, DQ/BF, khóa, thiếu dữ liệu |
| `test_signals.py` | 6 | headline, phân loại, locked |
| `test_cleanup.py` | 5 | làm sạch work/education/ngày |
| `test_excel.py` | 2 | 5 sheet, formula injection, rỗng |
| `test_ai_summary.py` | 13 | đọc config, placeholder, validate JSON, payload |
| `test_importer.py` | 12 | CSV/XLSX/JSON, mapping, dedupe, validate |
| `legacy_demo/tests` | 13 | demo ngoại tuyến cũ |

## 7. Lỗi thật đã sửa trong đợt này

| Lỗi | Biểu hiện | Sửa |
|---|---|---|
| `selectionModel()` None | GUI crash khi khởi tạo bảng | Nối signal sau khi set model |
| Cột bảng bị cắt | Không thấy cột Phân loại | Giảm độ rộng, stretch cột cuối |
| Nhãn biểu đồ lệch dòng | Chữ xuống 2 dòng lệch trục | Cố định chiều cao hàng, label 200px |
| Menu có viền focus | Khung nét đứt quanh item | `outline: none` + border none |
| Classification hiện literal `.get('...')` | Chuỗi template lỗi | Bảng `THRESHOLD_HINT` |
| Lọc error bị xoá | Không biết dòng nào bị loại | Giữ toàn bộ issue kèm lý do |
| API key label bị cắt | "API: đã cấu hìn" | Tăng minimumWidth |

## 9. Dọn dẹp

| Hạng mục | Xử lý |
|---|---|
| `facebook-friends-demo/` | Đã xoá khỏi `TOOL/`; phần hữu ích chuyển vào `legacy_demo/` |
| `gui.py` cũ (14 KB) | Đã xoá — trùng chức năng với `ui/main_window.py` |
| `create-shadow.bat` | Đã xoá — `ffi.copy_chrome` chỉ đọc shadow copy có sẵn, không tự tạo |
| Phiên đăng nhập trên máy mới | `login.bat` mở Chrome đăng nhập, lưu `.auth/facebook.json`; `install.bat` tự kiểm tra |
| Ảnh chụp tạm trong `%TEMP%` | Đã dọn; chỉ giữ bản trong `docs/screens/` |
| Báo cáo cũ trong `exports/` | Chỉ giữ bộ mới nhất `ffi-report-20261201-012126.*` |
| `__pycache__` | Đã xoá, có trong `.gitignore` |
| Bản sao Chrome `ffi-chrome4` | Đã xoá; `install.bat` tạo lại khi cần |
| 18 script chẩn đoán | Chuyển vào `tools/diagnostics/` |
| JSON chẩn đoán tạm | Xoá; kết luận giữ trong `docs/CHAN_DOAN_MAT_DU_LIEU.md` |

Còn lại trong `TOOL/`: dự án `facebook_friend_intelligence` và ứng dụng Facebook Intelligence gốc (không bị sửa).

## 10. Cài skill `unslop` và tài liệu theme

| Hạng mục | Vị trí |
|---|---|
| Skill | `~/.config/opencode/skills/unslop/SKILL.md` |
| Tài liệu sửa theme | `docs/THEME.md` |

Skill `unslop` của Damir Sokolovsky (@heydamir), giấy phép CC BY 4.0. Đã cài theo
đúng đường dẫn OpenCode tự quét (`~/.config/opencode/skills/`). Nạp bằng
`skill("unslop")`.

`docs/THEME.md` gồm: direction của sản phẩm, bảng token hiện có, 9 pass bắt buộc,
bảng ánh xạ "vấn đề → sửa ở file nào", audit hiện trạng và checklist trước khi commit.

Đã áp một phần audit vào `ui/theme.py`:

| Trước | Sau |
|---|---|
| Tiêu đề 22px weight 700 | 20px weight 600 |
| KPI 30px weight 700 | 28px weight 600 |
| Bo góc 6/7/8/10 lẫn nhau | Control 8, card/bảng 12 |
| `white` hard-code | `TEXT` token `#1f2328` |
| 4 mã màu rải rác | Thêm `TEXT`, `FAINT` làm token |
| Emoji điều hướng | Ký tự hình học đơn sắc |
| Toast che thẻ KPI | Neo góc phải dưới |

Kiểm thử sau khi đổi theme: **90 unittest đạt**, GUI smoke test 10 màn hình đạt.

## 11. Chưa kiểm chứng

- Danh sách bạn bè đầy đủ (Facebook phân trang theo phiên).
- Hồ sơ bị khóa thật (logic đã có test, chưa gặp ca thật).
- XLSX 50.000 dòng, PyInstaller, máy Windows sạch.
- Headless trên tài khoản khác hoặc sau thời gian dài.
