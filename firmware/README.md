# Firmware hộp thuốc (Tasmota32-S3)

Người phụ trách: **TV1**. Hộp không cần firmware C/C++ riêng: hành vi gồm **lệnh cấu hình**, **Rules** và **1 script Berry**.

| File | Dùng để |
| --- | --- |
| [`tasmota/user_config_override.h`](tasmota/user_config_override.h) | Các driver cần bật khi build bằng TasmoCompiler |
| [`tasmota/setup-commands.txt`](tasmota/setup-commands.txt) | Lệnh cấu hình gõ 1 lần trong Console |
| [`tasmota/rules.txt`](tasmota/rules.txt) | Rule1 (nắp), Rule2 (âm thanh, LED, nút) |
| [`berry/schedule.be.tpl`](berry/schedule.be.tpl) | Mẫu script lịch dự phòng; Gateway điền dữ liệu và đẩy xuống hộp |
| [`berry/autoexec.be`](berry/autoexec.be) | Nạp `schedule.be` mỗi lần khởi động |
| `backups/` | Backup cấu hình Tasmota (`.dmp`) sau mỗi thay đổi lớn |

## 1. Build firmware

DHT20 cần driver `AHT2x`, không có trong bản dựng sẵn, nên phải tự build:

1. Mở TasmoCompiler, chọn chip **ESP32-S3**.
2. Bật các tính năng trong `user_config_override.h` (dán vào ô *Custom parameters*).
3. Tải về file `factory` (nạp lần đầu) và `tasmota32s3.bin` (dùng cho OTA).

## 2. Nạp lần đầu

1. Cắm YoloUNO qua USB-C. Máy không nhận thì giữ **BOOT**, bấm **Reset**, thả BOOT.
2. Nạp file `factory` bằng `esptool` (xoá flash trước).
3. Kết nối Wi-Fi `tasmota-xxxx`, khai báo Wi-Fi nhà (2.4 GHz).
4. `Status 4` → xác nhận có AHT2x, MP3 Player, Berry.

## 3. Cấu hình

1. Configuration → Module: gán GPIO theo [`docs/hardware.md`](../docs/hardware.md).
2. Dán nội dung `setup-commands.txt` vào Console (sửa IP, mật khẩu trước).
3. Dán `rules.txt` vào Console.
4. Upload `autoexec.be` qua *Tools → Manage File system*.

## 4. Kiểm tra

- [ ] `I2CScan` thấy `0x38`
- [ ] Mở nắp → MQTT Explorer thấy `medbox/medbox01/lid` = `{"lid":1}`
- [ ] Publish `cmnd/medbox01/Event` = `remind=1` → hộp nói + LED nháy
- [ ] Mở nắp trong lúc đang nhắc → tắt tiếng ngay
