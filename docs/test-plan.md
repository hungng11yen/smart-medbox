# Kế hoạch kiểm thử

Khi test, đặt `schedule` cách giờ hiện tại 2 phút, `windowMin=6`, `remindEveryMin=2`.

Cột **Kết quả**: ✅ đạt · ❌ chưa đạt (mở issue, ghi số issue) · ⏳ chưa chạy. Ảnh minh chứng lưu ở `docs/images/TCxx-*.png`.

| Mã | Tiêu chí | Thao tác | Kết quả mong đợi | Kết quả | Người chạy | Ngày |
| --- | --- | --- | --- | --- | --- | --- |
| TC01 | T01 | `I2CScan`, hà hơi vào cảm biến | Thấy `0x38`; độ ẩm tăng | ⏳ | | |
| TC02 | T08 | Mở/đóng nắp | `lid` đổi 1/0, hiện trên CoreIOT < 2 s | ⏳ | | |
| TC03 | T15 | Xoá `MedBox-01` trên CoreIOT, rút điện hộp rồi cắm lại | Device tự tạo lại, profile `medbox`, có quan hệ với Gateway | ⏳ | | |
| TC04 | T15 | Tắt dữ liệu di động của điện thoại phát mạng cho PC (giữ hotspot) 3–10 phút, mở/đóng nắp, rồi bật lại | Gateway gửi bù; dữ liệu lúc mất mạng lên CoreIOT đúng mốc giờ | ⏳ | | |
| TC05 | T10 | Mở UI local, mở nắp, bấm "Thử loa" | UI cập nhật realtime; loa phát track 1 | ⏳ | | |
| TC06 | T12, N02 | Đến giờ, không mở nắp | T: track 1 + LED; T+2, T+4: track 4; hộp không tự nhắc thêm | ⏳ | | |
| TC07 | T12 | Đến giờ, mở nắp ở T+1 | LED tắt, track 5, `doseEvent=taken` | ⏳ | | |
| TC08 | T13 | Không mở nắp quá `windowMin` | Alarm `MissedDose`; email + notification trong 1–2 phút | ⏳ | | |
| TC09 | T13 | Sau TC08, mở nắp | `doseEvent=late`, alarm cleared | ⏳ | | |
| TC10 | T13 | Đặt `tempMax=20` | Alarm `HighTemp` + email; đặt lại 30 thì alarm tự xoá | ⏳ | | |
| TC11 | T11 | Mở Dashboard | Bảng lịch sử có TC07–TC09, biểu đồ, alarm, âm lượng | ⏳ | | |
| TC12 | T14 | Gán gói firmware mới (Use external URL, bản khác bản đang chạy) | `fw_state` tới `UPDATED`, `Status 2` đúng bản mới | ⏳ | | |
| TC13 | T14 | Sửa `schedule` trên Dashboard | `scheduleVer` mới; nhắc theo giờ mới | ⏳ | | |
| TC14 | Dự phòng | Tắt PC Gateway, chờ đến giờ, không mở nắp | Hộp tự nhắc ở T+3 (track theo buổi + LED), nhắc lại mỗi 10 phút | ⏳ | | |
| TC15 | T14 | RPC `fwUpdate` với `sha256` sai | `fw_state=FAILED` (`checksum mismatch`), hộp không bị nạp | ⏳ | | |
| TC16 | Dự phòng | Mất Internet (như TC04), đặt giờ cách 2 phút trên Web UI, không mở nắp | Gateway nhắc ở T+2 (`gateway_remind`); mở nắp trước T+2 thì không nhắc | ⏳ | | |
| TC17 | T08 | Chỉnh âm lượng trên Web UI rồi trên Dashboard | Hai nơi luôn hiện cùng giá trị (`volume`) | ⏳ | | |
| TC18 | T10, T15 | Sửa lịch trên Web UI | Hộp nhận lịch mới ngay; CoreIOT nhận `scheduleRequest`, RuleChain chép sang `schedule` | ⏳ | | |
| TC19 | T15 | Đặt `schedule=[]` trên CoreIOT; nhập giờ `25:00` trên Web UI | Gateway bỏ qua lịch sai, Web UI báo lỗi; hộp giữ lịch cũ | ⏳ | | |