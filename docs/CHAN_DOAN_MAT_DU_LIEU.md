# Chẩn đoán: mất dữ liệu khi thu thập danh sách bạn bè

Ngày: 01/12/2026 · Profile thử nghiệm: `facebook.com/ds.phong.837723` (trang hiển thị **606 bạn bè**)

## 1. Triệu chứng ban đầu

Tool chỉ lấy được **~290/606** hồ sơ, dừng rất nhanh sau vài chục giây.

## 2. Quy trình chẩn đoán và kết quả đo

| Bước | Thay đổi | Bản ghi lấy được |
|---|---|---|
| Code ban đầu | `mouse.wheel`, dừng sau 16 vòng không tăng | 290 / 606 |
| Thêm `mouse.move` vào vùng danh sách | wheel có tác dụng | 404–458 (không ổn định) |
| Tăng `idle_rounds` 16 → 60, đọc tổng số hiển thị | cuộn lâu hơn | **461** / 606 |
| Cuộn chậm `PageDown` 1.6s/vòng | tải kịp hơn | **483** / 606 |
| 3 phiên Chrome mới, mỗi phiên cuộn hết | kiểm tra giới hạn phiên | 459 + 0 + 0 |

## 3. Nguyên nhân thật sự đã xác định

### 3.1. Lỗi trong code (đã sửa)

1. **`mouse.wheel` không tác dụng** khi con trỏ chưa nằm trong vùng danh sách. Đo được: trước khi `mouse.move` chỉ có 7 hồ sơ sau khi tải; sau khi `mouse.move` + cuộn thu được 405.
2. **Dừng quá sớm.** Facebook trả ~7–8 hồ sơ mỗi phản hồi GraphQL. Với 606 bạn bè cần ~80 phản hồi; ngưỡng "16 vòng không tăng" cắt ngang giữa chừng.
3. **Bỏ payload lớn.** Giới hạn cũ 6 MB có thể bỏ sót phản hồi; đã nâng lên 20 MB.
4. **Chỉ cuộn window.** Danh sách nằm trong layout nhiều lớp; đã thêm cuộn mọi container + `PageDown` + ép cuối trang.
5. **Không xác minh độ đầy đủ.** Trước đây không đọc tổng số bạn bè hiển thị nên không biết thiếu bao nhiêu.
6. **URL `/friends_all` bị nối thành `/friends_all?sk=friends`.** `normalize_profile_url` chưa bỏ hậu tố tab.
7. **Link bị thay bằng `profile.php?id=`** dù payload có URL đẹp hơn (`bichtram.dang.39`). Đã ưu tiên link thật.
8. **`TargetClosedError` làm mất toàn bộ dữ liệu** khi Chrome đóng giữa chừng. Đã bọc try/except, giữ phần đã thu.

### 3.2. Chiến lược cuộn: bằng chứng định lượng

| Cách cuộn | Thời gian/vòng | Hồ sơ lấy được |
|---|---|---|
| `mouse.wheel` 0.7s | nhanh | 290–461 |
| Chỉ `PageDown` 1.6s, nghỉ mỗi 5 vòng | chậm | **483** |
| Luân phiên `PageDown` + wheel + ép cuối, 1.5s | trung bình | đang đo |

### 3.3. Giới hạn phía Facebook (chưa vượt được)

Đây là phần **không thể sửa bằng code phía client**:

- Cùng một URL, cùng phiên đăng nhập, **3 phiên Chrome mới hoàn toàn** đều dừng ở **459** hồ sơ, mỗi phiên thêm **0** bản ghi mới.
- Cuộn chậm hơn (`PageDown`, 1.6 giây/vòng, nghỉ 1.2 giây mỗi 5 vòng) lên được **483**, nhưng vẫn dừng hẳn và 45 vòng liên tiếp không có bản ghi mới.
- GraphQL trả `has_next_page: false` sau khi cạn; không còn `end_cursor` để gọi tiếp.
- Request phân trang thật là `ProfileCometAppCollectionNonSelfFriendsListRendererPaginationQuery`, gửi kèm `fb_dtsg`, `lsd`, `__dyn` — các token gắn với phiên và fingerprint. Gọi thủ công lặp lại không vượt được giới hạn và dễ bị checkpoint.

**Kết luận:** khoảng 120–150 hồ sơ cuối danh sách không được Facebook trả qua giao diện web trong một phiên. Đây là hành vi phía Facebook, không phải lỗi collector.

## 4. Những gì đã sửa trong code

| Sửa | Chi tiết |
|---|---|
| `normalize_profile_url` | Bỏ hậu tố `/friends_all`, `/friends` để tránh URL lồng sai |
| `parse_friend_total` | Đọc `606 người bạn`, `5,2K friends` → mục tiêu xác minh |
| `friend_records` | Hỗ trợ thêm dạng `TimelineAppCollection` (title + url + profile_owner), giữ link thật thay vì `profile.php?id=` |
| Cuộn | Luân phiên `PageDown` / `mouse.wheel` / ép cuối container, chờ 1.5s, nghỉ mỗi 5 vòng |
| Dừng | Hết dữ liệu **và** chiều cao trang không tăng; `max_rounds=0` = không giới hạn |
| Giới hạn | Mặc định 5000 hồ sơ (đủ cho profile tối đa) |
| Độ đầy đủ | Ghi `displayed_total`, `complete`, `missing` vào báo cáo và Dashboard |
| Log | Ghi rõ khi thiếu: "Facebook không trả thêm sau N vòng — đã lấy X/Y" |
| Lỗi trình duyệt | `TargetClosedError` không còn làm mất dữ liệu đã thu |
| Tổng kỳ vọng | Ô nhập tay + `--target` khi trang không hiển thị tổng số |

## 5. Cách đọc kết quả từ nay

Báo cáo có thêm:

```json
"summary": {
  "profiles": 483,
  "displayed_total": 606,
  "complete": false,
  "missing": 123
}
```

Dashboard hiển thị: `độ đầy đủ 483/606 (80%) — Facebook không trả thêm`.

**Không** báo "đã lấy đủ" khi `complete = false`. Đây là thông tin bắt buộc để tránh hiểu sai dữ liệu.

## 6. Việc chưa làm được

- Không có cách hợp lệ nào để lấy 100% danh sách 606 bạn bè qua giao diện web khi Facebook chủ động cắt phân trang.
- Không dùng cookie/session thủ công để gọi lại endpoint — rủi ro checkpoint và không ổn định.
- Với profile 5000 bạn bè, dự kiến thời gian thu thập 15–30 phút và tỷ lệ đầy đủ có thể thấp hơn; cần đo thêm.
