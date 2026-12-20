# Firmware hộp thuốc (Tasmota32-S3 + Berry)

Người phụ trách: Dương Lê Ngọc Khang. Hộp dùng **YoloUNO (ESP32-S3)** chạy **Tasmota32-S3** và script **Berry**: đo nhiệt độ/độ ẩm, báo mở/đóng nắp, phát giọng nói, tự nhắc theo lịch dự phòng khi không có Gateway, cập nhật firmware qua OTA.

## 1. Nối dây (YoloUNO – ESP32-S3)

| Module | Chân module | Chân YoloUNO | GPIO | Cấu hình Tasmota | Ghi chú |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **DHT20** | `VDD` / `SDA` / `GND` / `SCL` | `3V3` / `SDA` / `GND` / `SCL` | `GPIO11` (SDA), `GPIO12` (SCL) | `I2C SDA (1)`, `I2C SCL (1)` | Địa chỉ `0x38`, đọc bằng `dht20.be` |
| **Công tắc KW12** | `C` (COM) / `NO` | `GND` / `D11` | `GPIO38` | `Switch (1)` | `SwitchMode1 1`: mở nắp = `1`, đóng nắp = `0` |
| **DFPlayer Mini** | `VCC` / `GND` / `RX` | `5V` / `GND` / `D12` | `GPIO47` | `MP3 Player (1)` | `RX` nối qua trở 1 kΩ; tụ 470 µF sát `VCC–GND` |
| **Loa 3 W 4 Ω** | `+` / `-` | `SPK_1` / `SPK_2` của DFPlayer | — | — | |
| **LED báo** | LED trên mạch | `D13` | `GPIO48` | `Relay (1)` | `Power1 3` nháy, `Power1 0` tắt |

Thẻ microSD (≤ 32 GB, FAT32): chép `0001.mp3` … `0006.mp3` theo đúng thứ tự, xem [`audio/README.md`](../audio/README.md).

## 2. Nạp firmware lần đầu (USB-C)

1. Build Tasmota32-S3 bằng TasmoCompiler với [`tasmota/user_config_override.h`](tasmota/user_config_override.h) (I2C, MP3 Player, Berry; **không** bật AHT2x). Hoặc dùng bản chính thức `tasmota32s3` nếu có đủ driver.
2. Mở [Tasmota Web Installer](https://tasmota.github.io/install/) trên Chrome/Edge, chọn file `*.factory.bin` vừa build, nạp qua USB.
3. Bắt Wi-Fi `tasmota-xxxx` do mạch phát, vào `http://192.168.4.1`, nhập Wi-Fi **hotspot `medbox` của PC Gateway** (2.4 GHz).

## 3. Cấu hình

1. **Template GPIO:** Configuration → Configure Module, đặt chân như bảng mục 1.
2. **Lệnh cấu hình và Rules:** dán **từng dòng** trong [`tasmota/setup-commands.txt`](tasmota/setup-commands.txt) vào Console (MQTT `192.168.137.1`, tài khoản `medbox`, `Topic medbox01`, Rule1–3). Thay `<MAT_KHAU_USER_MEDBOX>` bằng mật khẩu thật, không ghi mật khẩu vào file.
3. **Script Berry:** Consoles → Manage File system, tải lên 4 file trong [`berry/`](berry/): `dht20.be`, `schedule.be`, `schedule.json`, `autoexec.be`. Khởi động lại.

> Không commit file backup cấu hình (`*.dmp`): file này chứa mật khẩu Wi-Fi và MQTT.

## 4. Giao tiếp MQTT với Gateway

Chi tiết ở [`docs/mqtt-topics.md`](../docs/mqtt-topics.md). Tóm tắt:

| Chiều | Topic | Payload mẫu |
| :--- | :--- | :--- |
| Hộp → Gateway | `tele/medbox01/SENSOR` (mỗi 10 s) | `{"Switch1":"OFF","DHT20":{"Temperature":29.3,"Humidity":34.9}}` |
| Hộp → Gateway | `medbox/medbox01/lid` | `{"lid":1}` / `{"lid":0}` |
| Hộp → Gateway | `medbox/medbox01/event` | `{"type":"local_remind","slot":"morning","track":1}`, `{"type":"taken"}`, `{"type":"missed","slot":"noon"}`, `{"type":"alert","alert":"HIGH_TEMP","temp":36.1}` |
| Hộp → Gateway | `medbox/medbox01/attr` | `{"scheduleVer":"0700-1200-1900-1feb"}` |
| Gateway → Hộp | `cmnd/medbox01/Event` | `remind=1` (1–3 sáng/trưa/tối, 4 nhắc lại), `say=5`, `stop` |
| Gateway → Hộp | `cmnd/medbox01/Backlog` | `Br tasmota.urlfetch("http://192.168.137.1:8000/schedule-medbox01.be","/schedule.be"); Br load("/schedule.be")` |

## 5. Lịch dự phòng (`schedule.be`)

- CoreIOT nhắc lúc **T**; nếu mất CoreIOT, Gateway nhắc lúc **T+2**; hộp chỉ **tự nhắc lúc T+3** nếu từ T chưa nhận `Event remind` nào và nắp chưa mở (ví dụ tắt cả PC). Như vậy không bị nhắc hai lần.
- Khi hộp tự nhắc: nhắc lại mỗi 10 phút (`snooze_sec` 600), tối đa 3 lần, sau đó gửi `{"type":"missed"}`.
- Gateway tạo `schedule.be` từ [`berry/schedule.be.tpl`](berry/schedule.be.tpl) mỗi khi lịch đổi; **không sửa** `{{VER}}`, `{{ROWS}}` trong file mẫu.

## 6. Kiểm tra nhanh

- `I2CScan` → thấy `0x38`; trang chủ có nhiệt độ, độ ẩm.
- `MedSched` → in phiên bản lịch, `GraceSec`, `SnoozeSec`, các giờ.
- `MedSched TEST` → loa phát track 1, LED nháy; mở nắp → LED tắt, phát track 5.
- `Status 2` → phiên bản firmware.

## 7. Cập nhật OTA

Bình thường làm từ CoreIOT (gói **Use external URL**, xem [`gateway/README.md`](../gateway/README.md)): Gateway tải file và ra lệnh `OtaUrl …; Upgrade 1`. Dùng file `.bin` thường, **không** dùng `.factory.bin`. Nạp tay: Web UI → Firmware Upgrade → Upgrade by file upload.