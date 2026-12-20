# Giao thức dữ liệu

> Đây là **hợp đồng chung giữa 3 mảng**. Mọi thay đổi ở đây phải nằm trong PR và được cả nhóm biết.

## 1. MQTT local (Tasmota ↔ Gateway)

Broker: Mosquitto trên PC Gateway, `192.168.137.1:1883` (hotspot của PC), bắt buộc user/password (`medbox` cho hộp, `gateway` cho Gateway). Topic Tasmota: `medbox01`.

| Topic | Chiều | Payload mẫu | Ý nghĩa |
| --- | --- | --- | --- |
| `tele/medbox01/SENSOR` | Hộp → GW | `{"Time":"...","Switch1":"OFF","DHT20":{"Temperature":27.4,"Humidity":61.2}}` | Nhiệt độ, độ ẩm mỗi 10 s (`TelePeriod 10`) |
| `tele/medbox01/LWT` | Hộp → GW | `Online` / `Offline` | Trạng thái kết nối (retained) |
| `tele/medbox01/STATE` | Hộp → GW | `{"Wifi":{"RSSI":78},"IPAddress":"192.168.137.135"}` | Sức khoẻ thiết bị |
| `stat/medbox01/STATUS2` | Hộp → GW | `{"StatusFWR":{"Version":"16.1.0(release-tasmota32)","BuildDateTime":"..."}}` | Phiên bản firmware |
| `stat/medbox01/RESULT` | Hộp → GW | `{"MP3Volume":70}` / `{"Mem1":"70"}` | Phản hồi lệnh; Gateway đọc âm lượng từ đây |
| `medbox/medbox01/lid` | Hộp → GW | `{"lid":1}` | 1 = nắp mở, 0 = đóng |
| `medbox/medbox01/event` | Hộp → GW | `{"type":"local_remind","slot":"morning","track":1}` | Sự kiện của hộp: `local_remind`, `taken`, `missed`, `alert` |
| `medbox/medbox01/attr` | Hộp → GW | `{"scheduleVer":"0700-1200-1900-1feb"}` | Phiên bản lịch hộp đang chạy |
| `cmnd/medbox01/Event` | GW → Hộp | `remind=1` / `say=5` / `stop` | Nhắc, phát câu, dừng |
| `cmnd/medbox01/Backlog` | GW → Hộp | `OtaUrl http://192.168.137.1:8000/medbox01-<version>.bin; Upgrade 1` | OTA firmware |
| `cmnd/medbox01/Backlog` | GW → Hộp | `Br tasmota.urlfetch("http://192.168.137.1:8000/schedule-medbox01.be", "/schedule.be"); Br load("/schedule.be")` | Nạp lịch mới |
| `cmnd/medbox01/Status`, `Mem1` | GW → Hộp | `2` / (rỗng) | Hỏi phiên bản firmware / âm lượng đã lưu |

## 2. MQTT CoreIOT (Gateway MQTT API)

Host `app.coreiot.io:1883`, username = access token của device `HomeGateway-01` (bật **Is gateway**). Bản tin lên cloud dùng QoS 1; mất mạng thì xếp hàng trong SQLite và gửi bù kèm mốc thời gian gốc.

| Topic | Chiều | Payload mẫu |
| --- | --- | --- |
| `v1/gateway/connect` | GW → Cloud | `{"device":"MedBox-01","type":"medbox"}` |
| `v1/gateway/disconnect` | GW → Cloud | `{"device":"MedBox-01"}` |
| `v1/gateway/telemetry` | GW → Cloud | `{"MedBox-01":[{"ts":1794441605000,"values":{"temperature":27.4}}]}` |
| `v1/gateway/attributes` | 2 chiều | `{"MedBox-01":{"fwVersion":"..."}}` / `{"device":"MedBox-01","data":{"schedule":[...]}}` |
| `v1/gateway/attributes/request` | GW → Cloud | `{"id":1,"device":"MedBox-01","client":false,"keys":["schedule","windowMin","remindEveryMin","tempMax","humMax"]}` |
| `v1/gateway/rpc` | 2 chiều | `{"device":"MedBox-01","data":{"id":7,"method":"remind","params":{"track":1}}}` |

## 3. RPC (cloud → hộp)

| Method | Params | Lệnh Tasmota |
| --- | --- | --- |
| `remind` | `{"track":n}` | `Event remind=n` |
| `say` | `{"track":n}` | `Event say=n` |
| `stop` | `{}` | `Event stop` |
| `setVolume` | `{"value":80}` | `Backlog MP3Volume 80; Mem1 80` |
| `testSpeaker` | `{"track":1}` | `Event say=1` |
| `fwUpdate` | `{"url","version","sha256"}` | Quy trình OTA, có kiểm tra SHA-256 |
| `reloadSchedule` | `{}` | Tải lại `schedule.be` |
| `getStatus` | `{}` | `Status 2` |

Method lạ → `{"success":false,"error":"unknown method"}`. Hộp offline → `{"success":false,"error":"device offline"}`.

## 4. Khoá dữ liệu trên CoreIOT (device `MedBox-01`)

| Khoá | Loại | Giá trị |
| --- | --- | --- |
| `temperature`, `humidity`, `lid`, `rssi`, `online`, `volume` | Telemetry | số / 0-1 / bool / 0–100 |
| `doseEvent` | Telemetry | `{"slot":"morning","result":"taken","delayMin":6}` – result ∈ taken, late, missed |
| `boxEvent` | Telemetry | Sự kiện từ hộp: `{"type":"local_remind",...}`, `taken`, `missed`, `alert` |
| `fw_state`, `fw_error`, `current_fw_title`, `current_fw_version` | Telemetry | Tiến trình OTA: DOWNLOADING → DOWNLOADED → VERIFIED → UPDATING → UPDATED / FAILED |
| `schedule` | Shared | `[{"slot":"morning","time":"07:00","track":1}, ...]` |
| `windowMin`, `remindEveryMin` | Shared | mặc định 30, 10 (khi demo: 6, 2) |
| `tempMax`, `humMax` | Shared | 30, 75 |
| `familyEmails` | Shared | `"a@gmail.com,b@gmail.com"` |
| `fw_title`, `fw_version`, `fw_url` | Shared (CoreIOT tự đặt khi gán gói OTA) | Gói tạo bằng *Use external URL* không có checksum |
| `doseState` | Server | `{"day":20769,"slot":"morning","status":"pending","start":...,"reminds":1}` |
| `fwVersion`, `scheduleVer` | Client | chuỗi; `scheduleVer` dạng `0700-1200-1900-1feb` (suy ra từ nội dung lịch) |
| `scheduleRequest` | Client | Lịch sửa trên Web UI; RuleChain chép sang `schedule` |

## 5. Track âm thanh

| Track | Nội dung |
| --- | --- |
| 1 / 2 / 3 | Nhắc sáng / trưa / tối |
| 4 | Nhắc lại |
| 5 | Cảm ơn đã uống thuốc |
| 6 | Cảnh báo hộp nóng / ẩm |