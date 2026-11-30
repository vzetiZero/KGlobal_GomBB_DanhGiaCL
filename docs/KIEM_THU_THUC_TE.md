# Báo cáo kiểm thử và bằng chứng thực tế

Ngày: 01/12/2026 · Windows · Python 3.12 · Chrome 158.0.8127.88

## 1. Kết quả chạy thật

| Trường | Giá trị |
|---|---|
| Profile đầu vào | `https://www.facebook.com/profile.php?id=61594641522088` |
| Tiêu đề trang thu được | `Cột Sống Mưu Sinh \| Facebook` |
| URL cuối cùng | `https://www.facebook.com/profile.php?id=61594641522088&sk=friends` |
| Phản hồi `/api/graphql` | 22 |
| Số lần cuộn | 16 |
| Bản ghi duy nhất | 63 |
| Có ID số hợp lệ | 63 |
| Mở trực tiếp đọc chỉ số | 40 |
| Có số người theo dõi | 15 |
| Tầng ảnh hưởng cao | 13 |
| Tầng ảnh hưởng trung bình | 2 |
| Quan sát tốt | 28 |
| Hạn chế thông tin | 35 |
| Bị khóa | 0 |
| Có điểm BF | 27 |

## 2. Kiểm chứng phiên Chrome thật

Lần đầu thử bằng Chromium sạch: HTTP 200 nhưng hiện form đăng nhập, 0 bản ghi.

Sau khi chuyển sang Chrome thật với cookies từ bản sao VSS:

| Chỉ số | Kết quả |
|---|---|
| HTTP | 200 |
| Form đăng nhập | Không |
| Checkpoint | Không |
| URL cuối | đúng profile yêu cầu |
| GraphQL | 22 phản hồi, nhiều batch 12/18/8/9/8/5 bản ghi |

## 3. Lỗi thực tế đã phát hiện và sửa

| Lỗi | Biểu hiện | Sửa |
|---|---|---|
| Số kiểu Việt Nam | `4,5K` bị đọc thành 45.000 | `parse_count` xử lý dấu phẩy thập phân |
| Payload nhiều JSON nối tiếp | `JSONDecodeError` làm dừng collector | `_json_documents` đọc từng object |
| Điểm BF từ học vấn | BF tính cả trường đại học | Tách `business_description` khỏi education |
| Headline lặp tên | `Ngôn Đan` xuất hiện làm nghề nghiệp | Bỏ dòng trùng tên |
| Nhãn "Giáo dục" lọt vào công việc | `work = ["Sliners", "Giáo dục"]` | Lọc `SECTION_LABELS` |
| Dòng ngày tháng thành công việc | `27 tháng 4, 2022 - Hiện tại` | Regex `DATE_LINE` |
| Đọc trang khi chưa tải xong | Số bạn bè `null` dù trang có 5.262 | `_wait_for_profile` chờ ổn định nội dung |
| Headless | Cần chạy ẩn thay vì mở cửa sổ Chrome | Thêm `--headless` cho collector và enrich |

## 4.1. Kiểm chứng headless

| Hạng mục | Kết quả |
|---|---|
| Thu thập ẩn | 18 phản hồi GraphQL, 59 hồ sơ |
| Tiêu đề trang | Cột Sống Mưu Sinh |
| Đọc hồ sơ ẩn | `Sang Điểm Túi Xach`: 5.262 bạn, 5.2K follow |
| Đọc hồ sơ ẩn | `Ngân Hải`: 214 bạn, công việc SPX Express |
| Pipeline đầy đủ ẩn | 59 hồ sơ, 40 làm giàu, 12 tầng cao |
| BF khi thiếu dữ liệu | Trả 0 hoặc điểm thấp | Trả `null` → `Insufficient Data` |
| Lọc GUI không kết hợp | Chọn combo bị reset | `FfiFilterProxy.filterAcceptsRow` |
| `pathlib` phá `\\?\GLOBALROOT` | Không đọc được VSS | Ghép chuỗi đường dẫn |

## 4. Kiểm thử tự động

```text
Ran 25 tests in 0.055s
OK
GUI_SMOKE_OK profiles=59 filtered_high=9
```

| File | Nội dung |
|---|---|
| `test_scoring.py` | 12 test: parse số, tín hiệu, DQ/BF, khóa trang, thiếu dữ liệu |
| `test_signals.py` | 6 test: headline, phân loại, locked |
| `test_cleanup.py` | 5 test: làm sạch work/education/ngày tháng |
| `test_excel.py` | 2 test: 5 sheet, chặn formula injection, rỗng |
| `smoke_gui.py` | Mở GUI thật, nạp báo cáo, lọc HIGH, hiển thị chi tiết |

## 5. Chưa kiểm chứng

- Chưa gặp hồ sơ bị khóa thật trong 63 hồ sơ này; logic khóa chỉ được kiểm bằng test.
- Chưa xác nhận 63 là toàn bộ danh sách; Facebook phân trang theo phiên và quyền xem.
- 40/63 hồ sơ được mở trực tiếp; 23 hồ sơ còn lại chỉ có tên và ID từ GraphQL.
- Chưa kiểm thử với profile có hàng nghìn bạn bè hoặc danh sách cuộn vô hạn.
- Chưa kiểm thử Meta Graph API vì chưa có App Review và `user_friends` bị giới hạn.
- Chưa đóng gói PyInstaller.

## 6. Bằng chứng đính kèm

- `exports/ffi-report-20261201-011433.json` — dữ liệu đầy đủ.
- `exports/ffi-report-20261201-011433.csv` — bảng phẳng.
- `exports/ffi-report-20261201-011433.xlsx` — 5 sheet.

**Không đính kèm** bản sao profile Chrome hoặc file cookies; chúng chứa thông tin đăng nhập.
