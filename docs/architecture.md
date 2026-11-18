# Kiến trúc hệ thống

Hệ thống gồm 3 lớp. **CoreIOT ra quyết định** (lịch, cửa sổ thời gian, cảnh báo), **Gateway chuyển tiếp** và lưu dự phòng, **hộp thuốc thực thi** (đo, phát tiếng, báo nắp).

| Lớp | Thành phần | Vai trò |
| --- | --- | --- |
| Hộp thuốc | YoloUNO + Tasmota32-S3, DHT20, KW12, DFPlayer | Đo nhiệt độ/độ ẩm, báo trạng thái nắp, phát giọng nói, lịch dự phòng |
| PC Gateway | Mosquitto, Gateway app (Python), SQLite, Web UI | Gom dữ liệu, đồng bộ 2 chiều với CoreIOT, gửi bù khi mất mạng, OTA, giao diện tại nhà |
| CoreIOT | Gateway device, RuleChain, Dashboard, OTA, Notification | Lịch uống thuốc, phát hiện bỏ liều, cảnh báo, lịch sử |

## Nguyên tắc thiết kế

1. **Lịch uống thuốc là dữ liệu**, lưu ở shared attribute `schedule` trên CoreIOT, không cứng trong firmware.
2. **Không mất dữ liệu khi rớt mạng**: Gateway ghi SQLite và gửi bù kèm thời điểm gốc.
3. **Hộp vẫn nhắc khi Gateway tắt**: script `schedule.be` tự nhắc nếu 2 phút sau giờ hẹn chưa nhận lệnh từ cloud.
4. **Một nguồn sự thật**: sửa lịch và OTA chỉ làm từ Dashboard CoreIOT.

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
    alt Mở nắp trước T+30
        BOX->>GW: medbox/medbox01/lid {"lid":1}
        GW->>RC: telemetry lid=1
        RC->>RC: doseEvent = taken / late
        RC->>GW: RPC say {track: 5}
        GW->>BOX: Event say=5 (câu cảm ơn)
    else Quá T+30 chưa mở
        RC->>RC: doseEvent = missed, alarm MissedDose
        RC->>FAM: Email + notification
    end
```

## Luồng 2 – Cập nhật lịch mới

```mermaid
sequenceDiagram
    participant DASH as Dashboard
    participant GW as Gateway
    participant BOX as Hộp thuốc
    DASH->>GW: shared attribute schedule (v1/gateway/attributes)
    GW->>GW: Sinh schedule.be, đặt vào fw/
    GW->>BOX: Br tasmota.urlfetch(...) + load(...)
    BOX->>GW: {"scheduleVer": "..."}
    GW->>DASH: client attribute scheduleVer
```

## Luồng 3 – OTA firmware

Gateway nhận `fw_*` (OTA package) hoặc RPC `fwUpdate` → tải file → kiểm tra SHA-256 → phục vụ qua HTTP `:8000` → gửi `OtaUrl` + `Upgrade 1` → chờ hộp khởi động lại → báo `fw_state` = `UPDATED` / `FAILED`.
