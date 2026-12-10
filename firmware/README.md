# Smart MedBox — Phần cứng & Firmware Node

Phân hệ phần cứng hộp thuốc thông minh sử dụng vi điều khiển **YoloUNO (ESP32-S3)** chạy firmware **Tasmota32-S3** kết hợp **Berry Script**, hỗ trợ nhắc uống thuốc theo lịch (cả khi online lẫn offline), giám sát nhiệt độ/độ ẩm bảo quản thuốc, phát hiện đóng/mở nắp theo thời gian thực và cập nhật firmware không dây (OTA).

---

## 1. Sơ đồ nối dây phần cứng (YoloUNO — ESP32-S3)

| Module ngoại vi | Chân trên Module | Chân YoloUNO | GPIO | Cấu hình Tasmota | Ghi chú kỹ thuật |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Cảm biến DHT20** | `VDD` / `SDA` / `GND` / `SCL` | `3V3` / `SDA` / `GND` / `SCL` | `GPIO11` (SDA)<br>`GPIO12` (SCL) | `I2C SDA (1)`<br>`I2C SCL (1)` | Địa chỉ I2C `0x38`, đọc qua driver Berry `dht20.be`. |
| **Công tắc KW12** | `C` (COM) / `NO` | `GND` / `D11` | `GPIO38` | `Switch (1)` | Dùng kéo lên nội (`SwitchMode1 1`), mở nắp = `1`, đóng nắp = `0`. |
| **DFPlayer Mini** | `VCC` / `GND` / `RX` | `5V` / `GND` / `D12` | `GPIO47` | `MP3 Player (1)` | Nối `RX` qua trở $1\text{ k}\Omega$; gắn tụ $470\ \mu\text{F}$ sát `VCC–GND`. |
| **Loa 3W 4Ω 40mm** | Cực `+` / Cực `-` | `SPK_1` / `SPK_2` *(DFPlayer)* | — | — | Đấu trực tiếp vào 2 chân loa trên DFPlayer Mini. |
| **Đèn LED báo hiệu** | LED tích hợp sẵn | `D13` | `GPIO48` | `Relay (1)` | Điều khiển nháy báo nhắc thuốc qua `Power1 3` / `Power1 0`. |

### Chuẩn bị thẻ nhớ MicroSD (DFPlayer Mini)
1. Format thẻ nhớ MicroSD (≤ 32GB) theo định dạng **FAT32**.
2. Chép lần lượt **từng file một** vào thư mục gốc theo đúng thứ tự vật lý để khớp chỉ mục `MP3Track`:
   * `0001.mp3`: Nhắc uống thuốc buổi **Sáng**
   * `0002.mp3`: Nhắc uống thuốc buổi **Trưa**
   * `0003.mp3`: Nhắc uống thuốc buổi **Tối**
   * `0004.mp3`: **Nhắc lại** khi quá giờ chưa mở nắp
   * `0005.mp3`: **Xác nhận / Cảm ơn** khi người dùng mở nắp lấy thuốc
   * `0006.mp3`: **Cảnh báo** nhiệt độ hoặc độ ẩm vượt ngưỡng an toàn

---

## 4. Hướng dẫn nạp Firmware & Khôi phục cấu hình

### Bước 1: Nạp Firmware gốc qua USB-C
1. Kết nối YoloUNO với máy tính qua cáp USB-C, mở [Tasmota Web Installer](https://tasmota.github.io/install/) trên trình duyệt Chrome/Edge.
2. Kéo xuống cuối trang chọn **Upload factory.bin**, trỏ tới file `hardware/firmware/tasmota32s3.factory.bin` và tiến hành nạp.
3. Kết nối vào mạng Wi-Fi `tasmota-xxxxxx-xxxx` do mạch phát ra, truy cập `http://192.168.4.1` để cấu hình Wi-Fi 2.4 GHz.

### Bước 2: Khôi phục cấu hình & Berry Scripts
1. **Nạp cấu hình hệ thống:** Truy cập Web UI của mạch → **Configuration → Restore Configuration**, chọn file `hardware/config/Config_smart_medbox.dmp` và nhấn **Start restore**.
2. **Nạp Berry Scripts:** Vào **Consoles → Manage File system**, upload lần lượt 4 file trong thư mục `hardware/scripts/` (`dht20.be`, `schedule.be`, `autoexec.be`, `schedule.json`).
3. **Cập nhật IP MQTT Broker & Khởi động lại:** Vào **Consoles → Console**, chạy lệnh:
   ```text
   Backlog MqttHost <IP_BROKER>; Restart 1
   ```

---

## 3. Giao diện MQTT giao tiếp với Gateway

| Hướng | MQTT Topic | Payload mẫu | Mô tả |
| :--- | :--- | :--- | :--- |
| **Hộp → Gateway** | `tele/smart_medbox/SENSOR` | `{"Time":"...","Switch1":"OFF","DHT20":{"Temperature":30.5,"Humidity":68.0}}` | Dữ liệu nhiệt độ, độ ẩm và trạng thái nắp định kỳ. |
| **Hộp → Gateway** | `stat/smart_medbox/LID` | `{"lid":"OPEN"}` / `{"lid":"CLOSED"}` | Sự kiện đóng/mở nắp theo thời gian thực. |
| **Hộp → Gateway** | `stat/smart_medbox/MED` | `{"status":"TAKEN"}` / `{"status":"MISSED"}` | Xác nhận đã uống thuốc hoặc bỏ lỡ sau 3 lần nhắc. |
| **Hộp → Gateway** | `stat/smart_medbox/ALERT` | `{"type":"HIGH_TEMP","temp":36.1}` | Cảnh báo nhiệt độ > 35°C hoặc độ ẩm > 80%. |
| **Gateway → Hộp** | `cmnd/smart_medbox/Event` | `REMIND=1` *(1: Sáng, 2: Trưa, 3: Tối, 4: Nhắc lại)* | Kích hoạt phát loa nhắc nhở, nháy đèn và chờ mở nắp. |
| **Gateway → Hộp** | `cmnd/smart_medbox/MedSched` | `08:00,12:00,20:00` | Cập nhật lịch uống thuốc lưu trực tiếp vào bộ nhớ Flash. |

---

## 4. Kiểm thử nhanh & Nâng cấp OTA
* **Test lập lịch tức thì:** Gõ `MedSched TEST` trong Console (khi đang đè công tắc KW12) → loa phát `0001.mp3`, LED `D13` nháy; nhả công tắc KW12 → LED tắt và loa phát `0005.mp3`.
* **Nâng cấp OTA:** Vào Web UI → **Firmware Upgrade → Upgrade by file upload**, chọn file `hardware/firmware/tasmota32s3.bin` và bấm **Start upgrade**.