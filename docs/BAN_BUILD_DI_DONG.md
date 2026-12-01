# Bản build di động (exe) — cơ chế, giới hạn, cách dùng

Tài liệu này giải thích **cách đóng gói FFI thành một thư mục chạy được trên
máy khác không cần Python**, cái gì được nhúng, cái gì không, và vì sao.

---

## 1. Một lệnh build

```bat
build_portable.bat
```

Kết quả:

```text
dist\FFI-Portable\
├── KIEM-TRA.bat          ← chạy để kiểm tra máy đích
├── HUONG-DAN.txt         ← hướng dẫn cho người nhận
└── app\
    ├── FacebookFriendIntelligence.exe
    ├── .auth\facebook.json   ← phiên Facebook (bí mật)
    ├── vilao.key             ← API key AI (bí mật)
    ├── docs\                 ← tài liệu
    ├── _internal\            ← Python, Qt, Playwright, thư viện
    └── exports\              ← nơi ghi báo cáo
```

Kích thước ~241 MB (Qt + Playwright + cryptography). Chép nguyên thư mục
`FFI-Portable` sang máy khác là chạy.

## 2. Máy đích cần gì

| Yêu cầu | Bắt buộc | Ghi chú |
|---|---|---|
| Windows 10/11 64-bit | Có | Bản build tạo trên Windows |
| Google Chrome | Có | Tool điều khiển Chrome thật để tránh checkpoint |
| Python / pip | Không | Đã nhúng trong `_internal` |
| Kết nối Internet | Có | Facebook + API AI |
| Quyền ghi thư mục | Có | `exports\`, `logs\` ghi cạnh exe |

## 3. Ba lệnh kiểm chứng

```bat
app\FacebookFriendIntelligence.exe --self-check
app\FacebookFriendIntelligence.exe --ai-test
app\FacebookFriendIntelligence.exe --collect-test "https://www.facebook.com/<profile>/friends_all" --limit 20
```

| Lệnh | Kiểm tra | Kết quả mong đợi |
|---|---|---|
| `--self-check` | Chrome, phiên, API key | `KẾT LUẬN: SẴN SÀNG` |
| `--ai-test` | Gọi thật API AI | `AI OK` (hoặc lỗi số dư tài khoản) |
| `--collect-test` | Thu thập headless thật | In `profiles`, `displayed_total` |

`--self-check` đọc `app_dir` của chính exe, nên chạy ở đâu cũng phản ánh
đúng thư mục đó.

## 4. Vì sao KHÔNG nhúng `Local State` + `Cookies`

Đây là điểm kỹ thuật quan trọng nhất.

Chrome mã hoá cookie bằng **DPAPI**. Khoá giải mã nằm trong `Local State`
dưới dạng `encrypted_key`, và DPAPI gắn khoá đó với:

- **SID tài khoản Windows** đã đăng nhập
- **máy** đã tạo khoá

Chép `Local State` + `Cookies` sang máy khác:

```text
CryptUnprotectData → ERROR  (không giải mã được)
→ không đọc được c_user/xs
→ không có phiên Facebook
```

Vì vậy bản build **không** kèm hai tệp đó. Thay vào đó:

```text
Chrome (máy A) → giải mã cookies → .auth\facebook.json (JSON thuần)
                                  → chép sang máy B → Playwright nạp cookies
```

`storage_state` của Playwright là JSON, không phụ thuộc DPAPI, nên di động
được — chừng nào phiên Facebook còn hiệu lực.

## 5. Cách tạo phiên di động

Trên máy có Chrome đã đăng nhập Facebook, chạy một trong hai cách:

```bat
login.bat --from-chrome
```

hoặc mở Chrome riêng của công cụ rồi đăng nhập (dùng cho máy mới):

```bat
login.bat
```

Cả hai đều ghi `.auth\facebook.json`. Tệp sinh ra chứa cookies `c_user`, `xs`,
`datr`. Đây là **chìa khoá tài khoản** — đối xử như mật khẩu.

Đường cũ (bản sao Chrome qua VSS) vẫn dùng được khi có shadow copy:

```powershell
.venv\Scripts\python.exe -m ffi.copy_chrome
.venv\Scripts\python.exe -m ffi.export_auth --chrome-copy "%LOCALAPPDATA%\Temp\opencode\ffi-chrome"
```

## 6. Thứ tự tìm cấu hình khi chạy

`services/ai_summary.load_provider()`:

1. `vilao.key` **cạnh exe** (bản di động) ← ưu tiên
2. `~/.config/opencode/opencode.json` provider `vilao`
3. biến môi trường `VILAO_API_KEY`

`app_paths.auth_file()` → `.auth\facebook.json` cạnh exe.
Khi chạy từ mã nguồn, cả hai trỏ về gốc dự án.

## 7. Rủi ro và cách xử lý

| Rủi ro | Dấu hiệu | Xử lý |
|---|---|---|
| Phiên hết hạn | `--self-check` báo phiên không hợp lệ | Chạy `login.bat` (hoặc `DANG-NHAP.bat` trong bản di động) |
| Máy đích không có Chrome | `chrome_found: false` | Cài Google Chrome |
| Tài khoản AI hết số dư | HTTP 402 `INSUFFICIENT_BALANCE` | Nạp tiền / đổi key |
| Thiếu quyền ghi | Lỗi khi lưu báo cáo | Chạy ở thư mục người dùng ghi được |
| Diệt virus chặn PyInstaller | exe không mở | Thêm ngoại lệ, hoặc ký số |
| Phát tán nhầm thư mục | Mất tài khoản Facebook | Chỉ chuyển qua kênh mã hoá |

## 8. Bảo mật

Thư mục `FFI-Portable` chứa:

- phiên đăng nhập Facebook (`.auth\facebook.json`)
- API key AI (`vilao.key`)

**Không** đưa lên GitHub, Drive công khai, email, chat. `.gitignore` đã chặn
`.auth/`, `vilao.key`, `dist/`, `build/`, `*.spec`.

Bản thân exe **không** chứa bí mật; bí mật nằm ở tệp cạnh exe, nên có thể
xoá/thay mà không cần build lại.

## 9. Cập nhật bản build

```bat
build_portable.bat
```

Script tự build lại exe, xuất phiên mới từ Chrome nếu chưa có, chép key.
Nếu muốn giữ phiên cũ, chép đè `.auth\facebook.json` vào `dist\FFI-Portable\app\.auth\`
sau khi build.
