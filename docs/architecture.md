# Kiến trúc hệ thống

Hệ thống gồm 3 lớp. **CoreIOT ra quyết định** (lịch, cửa sổ thời gian, cảnh báo), **Gateway chuyển tiếp**, lưu dự phòng và có giao diện tại nhà, **hộp thuốc thực thi** (đo, phát tiếng, báo nắp).

| Lớp | Thành phần | Vai trò |
| --- | --- | --- |
| Hộp thuốc | YoloUNO + Tasmota32-S3, DHT20, KW12, DFPlayer | Đo nhiệt độ/độ ẩm, báo trạng thái nắp, phát giọng nói, lịch dự phòng |
| PC Gateway | Mosquitto, Gateway app (Python), SQLite, Web UI, máy chủ HTTP OTA | Gom dữ liệu, đồng bộ 2 chiều với CoreIOT, gửi bù khi mất mạng, nhắc dự phòng, OTA, giao diện tại nhà |
| CoreIOT | Gateway device, RuleChain, alarm rules, Dashboard, OTA, Notification | Lịch uống thuốc, phát hiện bỏ liều, cảnh báo, lịch sử |

## Nguyên tắc thiết kế

1. **Lịch uống thuốc là dữ liệu**, lưu ở shared attribute `schedule` trên CoreIOT, không cứng trong firmware.
2. **Một nguồn sự thật**: lịch chính thức là `schedule` trên CoreIOT. Lịch sửa trên Web UI được gửi lên dạng `scheduleRequest` và RuleChain chép sang `schedule`; OTA chỉ làm từ CoreIOT.
3. **Không mất dữ liệu khi rớt mạng**: Gateway ghi SQLite và gửi bù kèm thời điểm gốc.
4. **Ba lớp nhắc, không nhắc trùng**: CoreIOT nhắc lúc T; nếu mất CoreIOT quá 2 phút, Gateway nhắc lúc T+2; nếu tắt cả PC, `schedule.be` trong hộp tự nhắc lúc T+3 khi chưa nhận `Event remind` nào và nắp chưa mở.

## Luồng 1 – Đến giờ uống thuốc

```mermaid
sequenceDiagram
    participant RC as RuleChain (CoreIOT)
    participant GW as Gateway
    participant BOX as Hộp thuốc
    participant FAM as Người nhà
    RC->>RC: Tick mỗi phút, đến giờ T → doseState = pending
    RC->>GW: RPC remind {track}
    GW->>BOX: cmnd/medbox01/Event remind=n
    BOX-->>BOX: Phát giọng nói + nháy LED
    alt Mở nắp trước T + windowMin
        BOX->>GW: medbox/medbox01/lid {"lid":1}
        GW->>RC: telemetry lid=1
        RC->>RC: doseEvent = taken / late
        RC->>GW: RPC say {track: 5}
        GW->>BOX: Event say=5 (câu cảm ơn)
    else Quá T + windowMin chưa mở
        RC->>RC: doseEvent = missed, alarm MissedDose
        RC->>FAM: Email + notification
    end
```

`windowMin` mặc định 30 phút; nhắc lại mỗi `remindEveryMin` (mặc định 10 phút).

## Luồng 2 – Cập nhật lịch mới

```mermaid
sequenceDiagram
    participant DASH as Dashboard / Web UI
    participant GW as Gateway
    participant BOX as Hộp thuốc
    DASH->>GW: shared attribute schedule (hoặc POST /api/schedule tại nhà)
    GW->>GW: Kiểm tra lịch, sinh schedule.be (phiên bản theo nội dung), đặt vào máy chủ :8000
    GW->>BOX: Br tasmota.urlfetch(...) + load(...)
    BOX->>GW: medbox/medbox01/attr {"scheduleVer": "..."}
    GW->>DASH: client attribute scheduleVer (và scheduleRequest nếu sửa tại nhà)
```

## Luồng 3 – OTA firmware

Gói OTA tạo bằng **Use external URL** (CoreIOT gửi `fw_title`, `fw_version`, `fw_url`, không có checksum) hoặc RPC `fwUpdate` (có SHA-256) → Gateway từ chối nếu đang có liều chờ uống → tải file, kiểm SHA-256 nếu có (nếu không thì ghi SHA-256 vào log) → phục vụ qua HTTP `:8000` → gửi `OtaUrl` + `Upgrade 1` → hộp khởi động lại → Gateway hỏi `Status 2` tới khi phiên bản hoặc thời điểm build đổi → telemetry `fw_state` = `UPDATED`, quá 5 phút = `FAILED`.