# Kế hoạch kiểm thử

Khi test, đặt `schedule` cách giờ hiện tại 2 phút, `windowMin=6`, `remindEveryMin=2`.

Cột **Kết quả**: ✅ đạt · ❌ chưa đạt (mở issue, ghi số issue) · ⏳ chưa chạy. Ảnh minh chứng lưu ở `docs/images/TCxx-*.png`.

| Mã | Tiêu chí | Thao tác | Kết quả mong đợi | Kết quả | Người chạy | Ngày |
| --- | --- | --- | --- | --- | --- | --- |
| TC01 | T01 | `I2CScan`, hà hơi vào cảm biến | Thấy `0x38`; độ ẩm tăng | ⏳ | | |
| TC02 | T08 | Mở/đóng nắp | `lid` đổi 1/0, hiện trên CoreIOT < 2 s | ⏳ | | |
| TC03 | T15 | Xoá `MedBox-01` trên CoreIOT, khởi động lại Gateway | Device tự tạo lại, có quan hệ với Gateway | ⏳ | | |
| TC04 | T15 | Ngắt Internet Gateway 10 phút rồi nối lại | Dữ liệu 10 phút đó lên CoreIOT đúng mốc giờ | ⏳ | | |
| TC05 | T10 | Mở UI local, mở nắp, bấm "Thử loa" | UI cập nhật realtime; loa phát track 1 | ⏳ | | |
| TC06 | T12, N02 | Đến giờ, không mở nắp | T: track 1 + LED; T+2, T+4: track 4 | ⏳ | | |
| TC07 | T12 | Đến giờ, mở nắp ở T+1 | LED tắt, track 5, `doseEvent=taken` | ⏳ | | |
| TC08 | T13 | Không mở nắp quá `windowMin` | Alarm `MissedDose`; email + notification trong 1–2 phút | ⏳ | | |
| TC09 | T13 | Sau TC08, mở nắp | `doseEvent=late`, alarm cleared | ⏳ | | |
| TC10 | T13 | Đặt `tempMax=20` | Alarm `HighTemp` + email | ⏳ | | |
| TC11 | T11 | Mở Dashboard | Bảng lịch sử có TC07–TC09, biểu đồ, alarm | ⏳ | | |
| TC12 | T14 | Gán package firmware mới | `fw_state` tới `UPDATED`, `Status 2` đúng version | ⏳ | | |
| TC13 | T14 | Sửa `schedule` trên Dashboard | `scheduleVer` mới; nhắc theo giờ mới | ⏳ | | |
| TC14 | Dự phòng | Tắt PC Gateway, chờ đến giờ | Hộp tự nhắc ở T+2 | ⏳ | | |
| TC15 | T14 | Upload file sai checksum | `fw_state=FAILED`, hộp không bị nạp | ⏳ | | |
