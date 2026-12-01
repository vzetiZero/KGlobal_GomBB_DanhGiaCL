# Cơ chế: Tool gom bạn bè từ một profile và đánh giá chất lượng bạn bè

Tài liệu kỹ thuật của dự án `facebook_friend_intelligence`. Ghi lại phương pháp đã
dùng, những gì đã làm được, phần sẽ triển khai tiếp, cơ chế phát sinh lỗi và chi
phí vận hành (P&L).

Ngày cập nhật: 01/12/2026 · Windows · Python 3.12 · Chrome 158

---

## 1. Tổng quan cơ chế

```text
┌─────────────────────────────────────────────────────────────────────┐
│  1. LẤY PHIÊN        Bản sao Chrome (VSS) → giải mã cookies DPAPI    │
│                      → mở Chrome thật, không đăng nhập lại          │
└──────────────────────────────┬──────────────────────────────────────┘
                               ▼
┌─────────────────────────────────────────────────────────────────────┐
│  2. GOM DANH SÁCH    Mở /profile?sk=friends → bắt mọi response      │
│                      /api/graphql → trích hồ sơ → cuộn theo chu kỳ   │
│                      → dừng khi đủ tổng hiển thị hoặc cạn dữ liệu   │
└──────────────────────────────┬──────────────────────────────────────┘
                               ▼
┌─────────────────────────────────────────────────────────────────────┐
│  3. LÀM GIÀU         Mở từng profile (N hồ sơ đầu) → đọc số bạn,    │
│                      follower, headline, nghề nghiệp, khóa trang    │
└──────────────────────────────┬──────────────────────────────────────┘
                               ▼
┌─────────────────────────────────────────────────────────────────────┐
│  4. CHẤM ĐIỂM        DQ (chất lượng dữ liệu) + BF (phù hợp nghiệp vụ)│
│                      + tầng ảnh hưởng + mức quan sát → phân loại    │
└──────────────────────────────┬──────────────────────────────────────┘
                               ▼
┌─────────────────────────────────────────────────────────────────────┐
│  5. XUẤT             JSON + CSV + Excel 6 sheet + tổng hợp AI       │
└─────────────────────────────────────────────────────────────────────┘
```

Nguyên tắc xuyên suốt: **chỉ đọc phần giao diện thực sự hiển thị với phiên đang
đăng nhập**, không vượt quyền riêng tư, không giả lập tương tác.

---

## 2. Các method đã sử dụng

### 2.1. Lấy phiên Chrome thật

| Thành phần | File | Cơ chế |
|---|---|---|
| Đăng nhập chủ động | `ffi/login.py` | Mở Chrome thật (profile riêng), chờ cookies `c_user`/`xs`, lưu `.auth/facebook.json` |
| Nhập từ Chrome sẵn có | `ffi/login.py` | Đọc cookies của profile Chrome đang đăng nhập trên máy (Chrome phải đóng) |
| Sao chép profile (dự phòng) | `ffi/copy_chrome.py` | Volume Shadow Copy của ổ C, đọc được cả khi Chrome đang mở |
| Giải mã khoá chính | `collectors/chrome_profile.py` | `DPAPI` giải mã `os_crypt.encrypted_key` trong `Local State` |
| Giải mã cookie | `collectors/chrome_profile.py` | `AES-256-GCM`, tách nonce 12B + cipher + tag 16B |
| Chrome 130+ | `collectors/chrome_profile.py` | Bỏ tiền tố 32 byte `SHA256(host_key)` trước khi decode |
| Mở trình duyệt | `collectors/*.py` | Playwright `channel="chrome"`, `storage_state`, `headless` tuỳ chọn |

Vì sao không dùng Chromium mặc định: Chromium không mang fingerprint và lịch sử
của Chrome, dễ bị checkpoint khi đăng nhập tài khoản thật. Chrome kênh thật với
cookie gốc giữ nguyên dấu vết phiên.

### 2.2. Gom danh sách bạn bè

| Kỹ thuật | Chi tiết |
|---|---|
| Bắt mạng | `page.on("response")`, lọc URL chứa `/api/graphql` |
| Giải payload | `_json_documents()` đọc nhiều object JSON nối tiếp, bỏ tiền tố `for (;;);` |
| Trích hồ sơ | `friend_records()` duyệt đệ quy 3 dạng node: `User`, `TimelineAppCollection`, `profile_owner` |
| Chống trùng | Dict theo `id`; giữ link đẹp (`/bichtram.dang.39`) thay vì `profile.php?id=` |
| Xác minh | `parse_friend_total()` đọc `606 người bạn` / `5,2K friends` làm mục tiêu |
| Cuộn | Luân phiên `PageDown`, `mouse.wheel`, ép `scrollTop` mọi container, chờ 1.5s |
| Ngưỡng dừng | `idle_rounds=45` vòng không tăng **và** chiều cao trang không đổi |
| Giới hạn | Mặc định 5000 hồ sơ |

### 2.3. Làm giàu hồ sơ

| Trường | Cách đọc |
|---|---|
| Số bạn bè | Regex `(\d[\d.,]*[KMB]?)\s*(người bạn\|friends)` trên `inner_text("body")` |
| Người theo dõi | Tương tự với `người theo dõi` / `followers` |
| Headline | Dòng mô tả đầu tiên sau tên, bỏ nhãn UI và dòng trùng tên |
| Nghề nghiệp | Tách mục `Công việc` / `Giáo dục`, bỏ dòng ngày tháng |
| Thành phố | `Sống ở …` / `Lives in …` |
| Khóa trang | Dấu hiệu `đã khóa trang cá nhân`, `profile is locked`, `nội dung không khả dụng` |
| Chờ ổn định | `_wait_for_profile()` chờ có số đếm **và** mục nội dung, ổn định 2 nhịp |

### 2.4. Chấm điểm

**DQ — chất lượng dữ liệu**

```text
DQ = 0.35×Completeness + 0.30×Validity + 0.20×Reliability + 0.15×Structure
```

Chỉ tính trường áp dụng được. Trường thiếu ghi `unknown`, **không** quy về 0.

**BF — mức phù hợp nghiệp vụ**

```text
BF = Σ(wᵢ×sᵢ) / Σwᵢ
```

| Tiêu chí | Trọng số | Nguồn bằng chứng |
|---|---|---|
| Liên quan ngành | 35% | Headline + công việc so với từ khoá chiến dịch |
| Hợp tác | 30% | Từ khoá `hợp tác`, `bán buôn`, `sỉ` |
| Nhu cầu thể hiện | 20% | `cần tìm`, `tìm đối tác` |
| Bằng chứng | 15% | Độ phủ tín hiệu quan sát |

Không có mô tả nghề nghiệp → `BF = null` → `Insufficient Data`. Follow cao
**không** tự tạo BF.

**Ba trục độc lập**

| Trục | Ý nghĩa | Nguồn |
|---|---|---|
| DQ | Dữ liệu có đủ để tin dùng? | Trường bắt buộc + hợp lệ + nguồn |
| BF | Có phù hợp tiêu chí chiến dịch? | Mô tả nghề nghiệp công khai |
| Tầm ảnh hưởng | Lượng follow/bạn bè | Ngưỡng 1000/10.000/100.000 |
| Mức quan sát | Mở / hạn chế / khóa | Số trường đọc được + trạng thái trang |

### 2.5. Điều khiển tác vụ dài

`collectors/run_control.py` — `RunControl` với ba trạng thái, khoá thread:

| Lệnh | Hành vi |
|---|---|
| `pause()` | Collector chặn tại `checkpoint()` đầu mỗi vòng, không tốn CPU |
| `resume()` | Đánh thức `Event`, tiếp tục đúng vòng đang dở |
| `stop()` | Đánh thức cả khi đang tạm dừng, collector thoát vòng, tạo báo cáo từ dữ liệu đã thu |

Dữ liệu đã thu **không mất** khi dừng: pipeline vẫn chấm điểm và xuất báo cáo.

Ba nút trên GUI: **Tạm dừng** (bật khi đang chạy) · **Tiếp tục** (chỉ bật khi đã
tạm dừng) · **Dừng** (bật trong suốt phiên). Sau khi dừng, nút **Bắt đầu** bật
lại và toàn bộ dữ liệu đã thu vẫn nằm trong báo cáo.

Bốn điểm chặn trong pipeline: vòng cuộn danh sách bạn bè, trước mỗi hồ sơ khi làm
giàu, và trước khi xuất báo cáo. Nhờ vậy tạm dừng có hiệu lực trong vòng ≤ 1,5 giây.

### 2.6. Tổng hợp AI

`services/ai_summary.py` đọc provider từ `~/.config/opencode/opencode.json`:

| Bước | Chi tiết |
|---|---|
| Đọc config | `providers.vilao.settings.baseURL`, `apiKey: {file:...}` |
| Gọi API | `POST /v1/chat/completions`, JSON mode |
| Model | `gpt-6.2-astra` (hoặc model khác trong config) |
| Ràng buộc prompt | Không thêm sự kiện ngoài JSON, không suy đoán thuộc tính nhạy cảm |
| Kiểm tra | Bắt buộc đủ 5 trường; sai schema thì báo lỗi, không hiển thị nửa vời |

---

## 3. Đã làm được (có bằng chứng)

### 3.1. Kết quả chạy thật

| Kịch bản | Kết quả |
|---|---|
| Profile `61594641522088` | 59–63 hồ sơ, 12–13 tầng ảnh hưởng cao |
| Profile `ds.phong.837723` (606 bạn) | **483/606** với cuộn chậm; 461 ở chiến lược luân phiên; 465 trần tuyệt đối |
| Headless | Đọc đúng tổng 606, link thật, không checkpoint |
| 3 phiên Chrome mới | 459 + 0 + 0 → xác nhận giới hạn phía Facebook |
| Điều khiển | Tạm dừng giữ nguyên 7 hồ sơ; tiếp tục lên 67; dừng vẫn tạo báo cáo |

### 3.2. Kiểm thử tự động

| File | Số test | Nội dung |
|---|---|---|
| `test_scoring.py` | 12 | Parse số VN, DQ/BF, khóa trang, thiếu dữ liệu |
| `test_signals.py` | 6 | Headline, phân loại |
| `test_cleanup.py` | 5 | Làm sạch work/education/ngày |
| `test_excel.py` | 2 | 6 sheet, formula injection |
| `test_ai_summary.py` | 13 | Config, validate JSON, payload |
| `test_importer.py` | 12 | CSV/XLSX/JSON, mapping, dedupe |
| `test_pagination.py` | 14 | STT, phân trang, link, sidebar |
| `test_collector.py` | 10 | Tổng số, payload, URL |
| `test_collect_range.py` | 5 | Giới hạn enrich |
| `test_collect_events.py` | 4 | Sự kiện total/percent |
| `test_coverage.py` | 3 | Độ đầy đủ trên Dashboard |
| `test_target_override.py` | 4 | Tổng kỳ vọng |
| `test_run_control.py` | 10 | Pause/resume/stop, khoá thread |
| **Tổng** | **100** | Tất cả đạt |

GUI smoke test: 10 màn hình, 206 hồ sơ, toast, phân trang, STT, link.

### 3.3. Giao diện

10 màn hình: Tổng quan · Thu thập Chrome · Nhập dữ liệu · Cơ sở dữ liệu ·
Phân tích chất lượng · Tiêu chí nghiệp vụ · Phân tích AI · Phân nhóm ·
Duyệt kết quả · Báo cáo & Xuất.

Có: log trực tiếp từng hồ sơ, thanh tiến trình theo tổng hiển thị, toast nổi,
STT toàn cục, phân trang 50/100/200/500, link bấm được, sidebar thu gọn.

---

## 4. Sẽ triển khai tiếp

### 4.1. Ưu tiên cao — giải quyết giới hạn dữ liệu

| Việc | Cách làm | Rủi ro nếu không làm |
|---|---|---|
| Gọi lại phân trang bằng `end_cursor` | Tái dùng request `ProfileCometAppCollectionNonSelfFriendsListRendererPaginationQuery` với `cursor` từ payload trước | Kẹt ở ~76–80% danh sách |
| Đo profile 5000 bạn | Chạy 3 profile lớn, ghi tỷ lệ đầy đủ thực tế | Không biết giới hạn thật |
| Thử `m.facebook.com` fallback | Giao diện mobile phân trang khác | Mất 20–25% hồ sơ cuối |
| Ghi lại `end_cursor` vào báo cáo | Để lần sau resume đúng chỗ | Phải cuộn lại từ đầu |
| **Đã sửa: ngưỡng dừng sai** | Trước dùng chiều cao trang (luôn cao) nên chạy 2595 vòng; nay dùng số phản hồi GraphQL | Tốn 75 phút/lần chạy vô ích |

### 4.2. Ưu tiên trung bình — độ bền

| Việc | Chi tiết |
|---|---|
| Lưu checkpoint ra đĩa | Resume sau khi tắt máy, không chỉ pause trong phiên |
| Retry có backoff | Khi GraphQL trả lỗi tạm thời |
| Phát hiện checkpoint sớm | Dừng ngay, không cuộn tiếp vô ích |
| Kiểm thử 50.000 dòng | Import + chấm điểm + Excel |
| Đóng gói PyInstaller | Chạy trên Windows sạch, không cần Python |

### 4.3. Ưu tiên thấp — mở rộng

| Việc | Ghi chú |
|---|---|
| SQLite + Alembic | Hiện chỉ JSON, chưa có lịch sử theo thời gian |
| Meta Graph API connector | Chỉ khi có App Review, `/me/friends` vẫn giới hạn |
| Lịch chạy định kỳ | So sánh bạn bè mới/mất giữa hai lần |
| Thêm nguồn dữ liệu | TikTok, Instagram nếu cùng nhu cầu |
| Theme pass 7–9 theo `docs/THEME.md` | StatusChip sang chấm tròn, mono cho số |

---

## 5. Cơ chế phát sinh lỗi (rủi ro)

### 5.1. Lỗi phía Facebook

| Rủi ro | Triệu chứng | Xác suất | Tác động | Giảm thiểu |
|---|---|---|---|---|
| Cắt phân trang | Dừng ở 76–80% dù còn tổng | **Cao** (đã xảy ra) | Thiếu 20–25% hồ sơ | Hiển thị `missing`, không báo "đủ" |
| Ngưỡng dừng sai | Chạy hàng nghìn vòng dù không có dữ liệu mới | **Đã xảy ra** (2595 vòng) | Tốn ~75 phút/lần | Dừng theo số phản hồi GraphQL, không theo chiều cao trang |
| Đổi cấu trúc GraphQL | 0 hồ sơ, log không tăng | Trung bình | Mất toàn bộ | Test payload thật định kỳ |
| Checkpoint | Chuyển trang xác minh | Trung bình | Dừng tác vụ | Dùng Chrome thật, không Chromium |
| Rate limit | HTTP 429, trang trống | Thấp | Dừng tạm | Chờ 1.5s/vòng, nghỉ mỗi 5 vòng |
| Đổi tên miền endpoint | Không bắt được `/api/graphql` | Thấp | 0 hồ sơ | Theo dõi log `graphql_responses` |
| Đổi ngôn ngữ giao diện | Regex không khớp | Trung bình | Số liệu sai | Hỗ trợ cả VI và EN |

### 5.2. Lỗi phía máy

| Rủi ro | Triệu chứng | Giảm thiểu |
|---|---|---|
| Chrome đang khóa file Cookies | `PermissionError` | VSS; nếu lỗi thì đóng Chrome |
| Windows khác user | `CryptUnprotectData failed` | DPAPI gắn tài khoản; phải cùng user |
| Chrome đổi định dạng mã hoá | Cookie rỗng, `has_login=false` | Cảnh báo rõ, không chạy tiếp |
| Hết dung lượng ổ | Ghi báo cáo thất bại | Báo lỗi trước khi chạy |
| Máy ngủ giữa chừng | Target closed | Giữ dữ liệu đã thu, báo trạng thái |
| Mạng chập chờn | Payload thiếu | Timeout 90s, thử lại vòng sau |

### 5.3. Lỗi phía dữ liệu

| Rủi ro | Triệu chứng | Giảm thiểu |
|---|---|---|
| Nhầm "thiếu" thành "kém" | BF thấp vì không có mô tả | `BF = null` → `Insufficient Data` |
| Trùng lặp | Cùng người 2 ID | Chống trùng theo ID, giữ URL chuẩn |
| Link giả | `profile.php?id=` thay link đẹp | Ưu tiên link thật từ payload |
| Số kiểu VN | `4,5K` đọc thành 45.000 | `parse_friend_total` xử lý dấu phẩy |
| Headline rác | Tên lặp, nhãn UI | Bộ lọc `UI_NOISE`, `DATE_LINE` |
| Hồ sơ khóa bị chấm điểm | Xếp nhầm Low Match | Nhãn riêng `Locked Profile` |

### 5.4. Lỗi AI

| Rủi ro | Triệu chứng | Giảm thiểu |
|---|---|---|
| Model bịa dữ liệu | Nhắc người không có trong JSON | Prompt cấm; kiểm tra schema |
| API key hết hạn | HTTP 401 | Báo lỗi rõ, không chặn phần khác |
| JSON sai định dạng | Không parse được | `_parse_json` chịu fence, bắt buộc 5 trường |
| Dữ liệu nhạy cảm lọt ra ngoài | Gửi cả profile URL | Payload đã lọc, chỉ gửi trường cần |
| Chi phí vượt dự kiến | Token tăng | Giới hạn 150 hồ sơ/lần gọi |

### 5.5. Rủi ro pháp lý và đạo đức

| Rủi ro | Mức | Xử lý |
|---|---|---|
| Thu thập ngoài phạm vi được phép | Cao | Chỉ chạy với phiên và dữ liệu người dùng có quyền |
| Tự động thu thập vi phạm điều khoản Meta | Cao | Không bán, không phân phối; dùng nội bộ có kiểm soát |
| Suy đoán thuộc tính nhạy cảm | Cao | Cấm trong scoring và prompt AI |
| Kết luận "tài khoản giả" | Cao | Không có chức năng này; khóa trang chỉ là hạn chế quan sát |
| Lưu cookies sai chỗ | Cao | Không đưa vào báo cáo, không commit |

---

## 6. Chi phí — P&L

Giả định: 1 người vận hành, 1 máy Windows, đo trên profile 606 bạn bè.

### 6.1. Chi phí phát triển (đã phát sinh)

| Hạng mục | Số lượng | Đơn giá | Thành tiền |
|---|---|---|---|
| Thiết kế + chẩn đoán cơ chế | 1 lượt | — | 0 ₫ (nội bộ) |
| Code lõi | ~6.050 dòng Python | — | — |
| Kiểm thử | ~1.040 dòng, 100 test | — | — |
| **Tổng công phát triển** | ~13–19 ngày người | — | — |

### 6.2. Chi phí vận hành mỗi lần chạy

| Hạng mục | Đơn vị | Định mức | Chi phí |
|---|---|---|---|
| Điện máy trạm | kWh | Chạy 100% CPU ~4 phút ≈ 0,03 kWh | ~100 ₫ |
| Băng thông | MB | ~40 MB (GraphQL + trang) | ~0 ₫ (gói cố định) |
| API AI | token | ~8.000 in + 3.000 out | ~0 ₫ (model nội bộ) |
| Nhân công giám sát | phút | 5 phút × lương giờ | — |
| **Tổng biến phí** | | | **< 1.000 ₫/lần** |

### 6.3. Chi phí cố định

| Hạng mục | Chi phí/tháng |
|---|---|
| Chrome + Playwright | 0 ₫ |
| Python + PySide6 | 0 ₫ |
| Lưu trữ báo cáo (JSON ~200 KB/lần) | ~0 ₫ |
| **Tổng** | **0 ₫** |

### 6.4. Chi phí cơ hội của việc thiếu dữ liệu

Đây là khoản lớn nhất, không nằm trong hoá đơn:

| Kịch bản | Hồ sơ thiếu | Giá trị mỗi hồ sơ | Thiệt hại ước tính |
|---|---|---|---|
| 606 bạn, lấy 483 | 123 (20%) | 1 giờ khảo sát thủ công/hồ sơ | ~123 giờ |
| 5000 bạn, giả định lấy 75% | 1250 | như trên | ~1250 giờ |
| Phải cuộn lại vì mất checkpoint | Toàn bộ | 4 phút/lần | 4 phút × số lần |

**Kết luận P&L:** chi phí chạy gần như bằng 0; rủi ro thật nằm ở **thời gian
bù dữ liệu thiếu** và **rủi ro checkpoint**. Đầu tư đúng chỗ là phần 4.1
(xử lý phân trang), không phải tối ưu hạ tầng.

### 6.5. Bảng P&L tóm tắt

| Dòng | Giá trị |
|---|---|
| Doanh thu trực tiếp | 0 ₫ (công cụ nội bộ) |
| Chi phí phát triển | 13–19 ngày người (đã đầu tư) |
| Chi phí hạ tầng | 0 ₫ |
| Chi phí biến đổi/lần chạy | < 1.000 ₫ |
| Chi phí ẩn lớn nhất | Thời gian bù 20–25% dữ liệu thiếu |
| Điểm hoà vốn | Không áp dụng (không bán); hoàn vốn qua giảm giờ khảo sát thủ công |

Nếu chuyển sang mô hình dịch vụ, mỗi lần chạy cho một profile 600 bạn tiết kiệm
khoảng **8–10 giờ** khảo sát tay, tương đương giá trị lớn hơn nhiều lần chi phí
vận hành.

---

## 7. Phụ lục: bảng tra lỗi nhanh

| Log / hiện tượng | Nguyên nhân | Xử lý |
|---|---|---|
| `displayed_total` có, `profiles` thấp hơn | Facebook cắt phân trang | Ghi nhận `missing`, không báo đủ |
| `graphql_responses = 0` | Không bắt được mạng | Kiểm tra endpoint, đổi phiên |
| `has_login: false` | Cookie hỏng | Tạo lại bản sao Chrome |
| `browser_error: TargetClosedError` | Chrome bị đóng | Dữ liệu đã thu vẫn giữ |
| `CryptUnprotectData failed` | Khác user Windows | Chạy đúng tài khoản |
| BF toàn `null` | Thiếu mô tả nghề nghiệp | Bổ sung tiêu chí hoặc chấp nhận `Insufficient` |
| AI trả `Lỗi AI: HTTP 401` | Key hết hạn | Cập nhật `vilao.key` |
| Toast không hiện | Đang ở cửa sổ khác | Bình thường, toast trong cửa sổ chính |
