# Giao thức dữ liệu

> Đây là **hợp đồng chung giữa 3 mảng**. Mọi thay đổi ở đây phải nằm trong PR và được cả nhóm biết.

## 1. MQTT local (Tasmota ↔ Gateway)

Broker: Mosquitto trên PC Gateway, port `1883`, bắt buộc user/password. Topic Tasmota: `medbox01`.

| Topic | Chiều | Payload mẫu | Ý nghĩa |
| --- | --- | --- | --- |
| `tele/medbox01/SENSOR` | Hộp → GW | `{"Time":"...","AHT2X":{"Temperature":27.4,"Humidity":61.2}}` | Nhiệt độ, độ ẩm mỗi 60 s |
| `tele/medbox01/LWT` | Hộp → GW | `Online` / `Offline` | Trạng thái kết nối (retained) |
| `tele/medbox01/STATE` | Hộp → GW | `{"Wifi":{"RSSI":78}}` | Sức khoẻ thiết bị |
| `medbox/medbox01/lid` | Hộp → GW | `{"lid":1}` | 1 = nắp mở, 0 = đóng |
| `medbox/medbox01/event` | Hộp → GW | `{"type":"local_remind","track":1}` | Hộp tự nhắc bằng lịch dự phòng |
| `medbox/medbox01/attr` | Hộp → GW | `{"scheduleVer":"2026-11-12-01"}` | Phiên bản lịch đang chạy |
| `stat/medbox01/STATUS2` | Hộp → GW | `{"StatusFWR":{"Version":"..."}}` | Phiên bản firmware |
| `cmnd/medbox01/Event` | GW → Hộp | `remind=1` / `say=5` / `stop` | Nhắc, phát câu, dừng |
| `cmnd/medbox01/Backlog` | GW → Hộp | `OtaUrl http://<gw>:8000/fw/...; Upgrade 1` | OTA |

## 2. MQTT CoreIOT (Gateway MQTT API)

Host `app.coreiot.io:1883`, username = access token của device `HomeGateway-01`.

| Topic | Chiều | Payload mẫu |
| --- | --- | --- |
| `v1/gateway/connect` | GW → Cloud | `{"device":"MedBox-01","type":"medbox"}` |
| `v1/gateway/disconnect` | GW → Cloud | `{"device":"MedBox-01"}` |
| `v1/gateway/telemetry` | GW → Cloud | `{"MedBox-01":[{"ts":1794441605000,"values":{"temperature":27.4}}]}` |
| `v1/gateway/attributes` | 2 chiều | `{"MedBox-01":{"fwVersion":"..."}}` / `{"device":"MedBox-01","data":{"schedule":[...]}}` |
| `v1/gateway/attributes/request` | GW → Cloud | `{"id":1,"device":"MedBox-01","client":false,"keys":["schedule"]}` |
| `v1/gateway/rpc` | 2 chiều | `{"device":"MedBox-01","data":{"id":7,"method":"remind","params":{"track":1}}}` |

## 3. RPC (cloud → hộp)

| Method | Params | Lệnh Tasmota |
| --- | --- | --- |
| `remind` | `{"track":n}` | `Event remind=n` |
| `say` | `{"track":n}` | `Event say=n` |
| `stop` | `{}` | `Event stop` |
| `setVolume` | `{"value":80}` | `Backlog MP3Volume 80; Mem1 80` |
| `testSpeaker` | `{"track":1}` | `Event say=1` |
| `fwUpdate` | `{"url","version","sha256"}` | `OtaUrl ...; Upgrade 1` |
| `reloadSchedule` | `{}` | Tải lại `schedule.be` |
| `getStatus` | `{}` | `Status 2` |

Method lạ → `{"success":false,"error":"unknown method"}`. Hộp offline → `{"success":false,"error":"device offline"}`.

## 4. Khoá dữ liệu trên CoreIOT (device `MedBox-01`)

| Khoá | Loại | Giá trị |
| --- | --- | --- |
| `temperature`, `humidity`, `lid`, `rssi`, `online` | Telemetry | số / 0-1 / bool |
| `doseEvent` | Telemetry | `{"slot":"morning","result":"taken","delayMin":6}` – result ∈ taken, late, missed |
| `schedule` | Shared | `[{"slot":"morning","time":"07:00","track":1}, ...]` |
| `windowMin`, `remindEveryMin` | Shared | 30, 10 |
| `tempMax`, `humMax` | Shared | 30, 75 |
| `familyEmails` | Shared | `"a@gmail.com,b@gmail.com"` |
| `doseState` | Server | `{"day":20769,"slot":"morning","status":"pending","start":...,"reminds":1}` |
| `fwVersion`, `scheduleVer`, `fw_state` | Client | chuỗi |

## 5. Track âm thanh

| Track | Nội dung |
| --- | --- |
| 1 / 2 / 3 | Nhắc sáng / trưa / tối |
| 4 | Nhắc lại lần 2 |
| 5 | Cảm ơn đã uống thuốc |
| 6 | Cảnh báo hộp nóng |
