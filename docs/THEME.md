# Hướng dẫn sửa theme FFI (theo unslop)

Tài liệu này dùng để chỉnh giao diện `facebook_friend_intelligence` khi cần.
Skill `unslop` (Damir Sokolovsky, CC BY 4.0 — https://github.com/heydamir/unslop)
đã được cài ở `~/.config/opencode/skills/unslop/`. Tải nó bằng `skill("unslop")`
trước khi sửa để lấy đầy đủ 9 pass và checklist gốc.

**Ghi công:** unslop by [@heydamir](https://x.com/heydamir), CC BY 4.0.
Giữ dòng này nếu sao chép hoặc chuyển thể hướng dẫn.

## 1. Direction (chốt trước khi sửa)

Sản phẩm: công cụ nội bộ thu thập và đánh giá hồ sơ bạn bè Facebook, cho người làm
nghiên cứu thị trường và đối tác bán lẻ.

| Mục | Giá trị |
|---|---|
| **Product** | Nhập danh sách bạn bè từ nguồn được phép, chấm chất lượng dữ liệu và mức phù hợp nghiệp vụ, xuất báo cáo. |
| **Character** | điềm tĩnh, chính xác, hơi khô (calm, exact, a little dry) |
| **World** | bàn làm việc phân tích: giấy, bút chì, bảng số, ánh sáng ban ngày. Không phải "AI dashboard". |
| **Moments** | (1) Thanh điểm Profile Analysis với số lớn và căn cứ; (2) bảng hồ sơ có STT, link và nhãn trạng thái. |
| **Signature** | Chấm tròn nhỏ trước nhãn mức quan sát (mở / hạn chế / khóa) — một chi tiết duy nhất, dùng nhất quán. |

Không dùng: gradient tím-xanh, glow, chữ gradient, emoji làm icon, nhãn `NEW ✨`,
pill phát sáng, chữ IN HOA giãn cách.

## 2. Token hiện có

Nguồn duy nhất: `ui/theme.py`.

```python
ACCENT  = "#0b63ce"   # xanh dương trầm, dùng cho 1 hành động chính
SUCCESS = "#1a7f37"   # chỉ mang nghĩa "tốt"
WARNING = "#9a6700"   # chỉ mang nghĩa "cần chú ý"
DANGER  = "#a40e26"   # chỉ mang nghĩa "lỗi / khóa"
MUTED   = "#57606a"   # văn bản phụ
BORDER  = "#d8dee4"   # hairline
CARD    = "#ffffff"
BG      = "#f6f8fa"
```

Neutral ramp (đã có, giữ nguyên tinh thần graphite ấm nhẹ):

| Vai trò | Mã | Dùng ở |
|---|---|---|
| Nền trang | `#f6f8fa` | `QMainWindow`, `QWidget#Page` |
| Surface | `#ffffff` | card, bảng, input |
| Viền | `#d8dee4` | hairline mọi nơi |
| Chữ chính | `#1f2328` | tiêu đề, số, nội dung |
| Chữ phụ | `#57606a` | nhãn, mô tả |
| Chữ mờ | `#8c959f` | metadata, trạng thái chưa xác định |

Ba vai trò chữ, không thêm màu thứ tư. Một accent duy nhất trong chrome.

## 3. Quy tắc bắt buộc khi sửa

### 3.1. Khoảng cách — lưới 4px

- Mọi `padding`, `margin`, `spacing`, chiều cao cố định là bội số của 4.
- Cùng loại phần tử cùng kích thước: mọi hàng bảng cao bằng nhau, mọi card cùng padding.
- Sidebar 240–280, hàng nav 32–36, cách nhau 2–4.
- Card padding 20–24, lề trang 24–32, panel hẹp 16.
- Bỏ giá trị lẻ như `mt-[13px]`, `py-[11px]`.

### 3.2. Màu

- Nền, surface, viền, chữ **luôn trung tính**. Không nền xanh/cam/nâu.
- Accent chỉ cho: nút chính, mục đang chọn, một con số quan trọng.
- Accent trên nền trắng phải đạt tương phản ≥ 4.5:1. `#0b63ce` trên `#ffffff` đạt.
- Success/Warning/Danger **chỉ mang nghĩa**, không dùng trang trí.
- Cấm: gradient màu trên surface, chữ gradient, glow, shadow màu, blob màu sau nội dung, viền neon.
- Viền là hairline 1px `#d8dee4`.

### 3.3. Icon

- Không emoji trong giao diện. Dùng một bộ line icon, 16–18px, stroke 1.5.
- Icon lấy màu của vai trò chữ, không tự có màu riêng.
- Cột icon cùng bề rộng, khoảng cách tới nhãn cố định 8–10.
- Danh mục cần phân biệt thì dùng chấm tròn nhỏ (signature của dự án).

### 3.4. Chữ

- Một family: `Segoe UI` (đã đặt ở `apply_theme`). Thêm tối đa một mono cho số/meta.
- Hai weight: 400 và 500. 600 chỉ cho nhấn hiếm. Không 700–900 cho tiêu đề.
- Phân cấp bằng **cỡ và màu**, không bằng weight.
- Sentence case. Không nhãn IN HOA giãn cách.
- Số dùng một định dạng thống nhất, căn phải, `tabular-nums` nếu đổi sang Qt font feature.
- Không italic để nhấn mạnh.

### 3.5. Bố cục

- Giữ nguyên thứ tự màn hình và chức năng. Chỉ đổi canh lề và tỉ lệ trong từng khối.
- App chiếm toàn viewport, sidebar 250 (đã đúng), nội dung co giãn.
- Một hành động chính, tối đa một phụ cạnh nó.
- Không có dải trống chết ở màn hình đầu.

### 3.6. Chi tiết

- Nested radius: `inner = outer - padding`, tối thiểu 4.
  - Control 8–10, card 12–16, panel 14–20. Không phải mọi thứ là pill.
- Số đếm/meta là chữ mono nhạt, không phải pill phát sáng.
- Chart: lưới nhạt, nhãn mono nhạt, một accent cho điểm chính, còn lại neutral.
- Stat card: nhãn + số lớn + thay đổi kèm mốc so sánh. Không sparkline, không icon lấp chỗ.
- Trạng thái active là một bước surface nhỏ + hairline, không gradient.
- Có hover, focus ring rõ cho bàn phím.
- Logo là tên sản phẩm bằng chữ chính, không gradient wordmark.

### 3.7. Chuyển động

- Giữ chuyển động giải thích được: hover đổi màu nhanh, nhấn nhún nhẹ.
- Bỏ loop vô nghĩa, shimmer, glow thở, parallax, `hover:scale` trên card.
- Chỉ transition màu, nền, viền, opacity, transform. Không animate width/height/top/left.

## 4. Bảng ánh xạ: vấn đề → sửa ở đâu

| Hiện tượng | File | Cách sửa |
|---|---|---|
| Bo góc không nhất quán | `ui/theme.py` `STYLESHEET` | Control 8, card 12, panel 16 |
| Nút chính quá nổi | `QPushButton#Primary` | Giữ accent, weight 500 thay 600 |
| Bảng thiếu khoảng thở | `ui/widgets.py` `COLUMNS`, `setColumnWidth` | Bội số 4, cột STT 48 |
| Số không thẳng cột | `ReportModel.data` | `Qt.AlignRight`, một định dạng |
| Emoji trong nav | `ui/main_window.py` `ICONS` | Đổi sang ký tự hình học đơn sắc hoặc bỏ |
| Tiêu đề quá đậm | `QLabel#PageTitle` | weight 600, size 20–22 |
| Nhãn trạng thái nhiều màu | `LABEL_COLOR`, `OBS_COLOR` | Giữ 3 màu nghĩa, còn lại `MUTED` |
| Toast chói | `ui/feedback.py` `TOAST_COLORS` | Nền `#ffffff`, viền trái 3px màu nghĩa |
| Thanh tiến trình dày | `QProgressBar` | cao 8, bo 4, nền `#eaeef2` |

## 5. Chín pass, làm đúng thứ tự

1. **Spacing** — lưới 4px toàn bộ, cùng loại cùng cỡ.
2. **Color** — một ramp neutral, ba vai trò chữ, một accent, bỏ glow/gradient.
3. **Icons** — bỏ emoji, một bộ icon, một cỡ, một stroke.
4. **Copy** — nhãn ngắn, không chấm cuối câu ngắn, không từ hype.
5. **Type** — scale cỡ, weight 400/500/600 hiếm, sentence case.
6. **Layout** — giữ thứ tự, canh lề, tỉ lệ, không dải trống.
7. **Details** — nested radius, chart tiết chế, stat card chỉ có số.
8. **Visuals** — bỏ filler; khoảnh khắc đến từ dữ liệu thật (thanh điểm, bảng).
9. **Motion** — chỉ giữ chuyển động giải thích.

Sau mỗi pass: chụp ảnh bằng `tests/shoot.py`, so với danh sách lỗi ban đầu.

## 6. Audit hiện trạng (01/12/2026)

| Dấu hiệu slop | Vị trí | Mức |
|---|---|---|
| Emoji làm icon điều hướng (`📊 🌐 📥 🗂 📈 ⚙ ✨ 🏷 ✅ 📤`) | `ui/main_window.py` `ICONS` | Nặng |
| Weight 700 cho tiêu đề và KPI | `QLabel#PageTitle`, `QLabel#KpiValue` | Nhẹ |
| Bo góc lẫn 6/7/8/10/16 | `STYLESHEET` | Nhẹ |
| Pill trạng thái nhiều màu | `StatusChip.set_color` | Nhẹ |
| Toast nền màu nhạt + viền màu | `ui/feedback.py` | Nhẹ |
| Bảng chưa có mono cho số | `ui/widgets.py` | Nhẹ |

Không có gradient, glow hay blob — phần lõi đã sạch.

## 7. Checklist trước khi commit giao diện

- [ ] Đã viết direction và mọi pass bám theo nó
- [ ] Mọi khoảng cách là bội số 4, cùng loại cùng cỡ
- [ ] Icon, nhãn, số mỗi thứ nằm một cột thẳng
- [ ] Một ramp neutral, ba vai trò chữ, một accent đủ tương phản
- [ ] Không gradient màu, chữ gradient, glow, shadow màu, blob màu
- [ ] Không còn emoji trong giao diện
- [ ] Một bộ icon, một cỡ, một stroke
- [ ] Weight 400–600, không nhãn IN HOA giãn cách
- [ ] Không dấu chấm cuối chuỗi ngắn, không tiêu đề chào hỏi
- [ ] Số một định dạng, căn phải
- [ ] Nested radius cộng đúng
- [ ] Trạng thái bảng đọc tách được: header, đang chọn, focus bàn phím
- [ ] Không chuyển động loop, một easing
- [ ] Template check: đổi tên sản phẩm sang sản phẩm khác, giao diện còn khớp không?

## 8. Cách dùng skill khi cần sửa

```text
skill("unslop")
→ đọc 9 pass + checklist gốc
→ chạy 3 bước đầu: audit, direction, quyết định mức sửa
→ sửa ui/theme.py và widget liên quan
→ chụp ảnh bằng tests/shoot.py, so với audit
```

Nếu giao diện đã đạt, unslop yêu cầu **nói rõ là đã đạt** và chỉ đề xuất 2–3 chỉnh nhỏ
kèm giá trị cụ thể, không thiết kế lại. Với FFI hiện tại: phần lõi sạch, chỉ còn
emoji điều hướng và vài giá trị bo góc/weight là đáng sửa.
