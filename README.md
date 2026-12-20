<div align="center">

# 💊 Smart MedBox – Hộp nhắc uống thuốc thông minh

**Hộp thuốc IoT cho người lớn tuổi: nhắc uống thuốc bằng giọng nói, theo dõi nhiệt độ bảo quản, báo động cho người nhà khi bỏ liều.**

</div>

---

## Mục lục

- [Giới thiệu](#giới-thiệu)
- [Kiến trúc hệ thống](#kiến-trúc-hệ-thống)
- [Tính năng và tiêu chí đáp ứng](#tính-năng-và-tiêu-chí-đáp-ứng)
- [Phần cứng](#phần-cứng)
- [Cấu trúc thư mục](#cấu-trúc-thư-mục)
- [Bắt đầu nhanh](#bắt-đầu-nhanh)
- [Tài liệu](#tài-liệu)
- [Nhóm thực hiện](#nhóm-thực-hiện)

## Giới thiệu

Người lớn tuổi thường quên uống thuốc hoặc uống sai giờ, còn con cháu ở xa không biết ông bà đã uống chưa. **Smart MedBox** giải quyết bằng cách:

- **Nhắc đúng giờ** bằng file ghi âm giọng nói.
- **Biết ông bà đã uống chưa** nhờ công tắc hành trình nhận biết nắp hộp được mở.
- **Báo động cho người nhà** qua email và app CoreIOT nếu quá thời gian cho phép (mặc định 30 phút) chưa mở hộp.
- **Giám sát điều kiện bảo quản** thuốc (nhiệt độ, độ ẩm) và cảnh báo khi vượt ngưỡng.
- **Cập nhật từ xa (OTA)** firmware và lịch uống thuốc, không cần cắm cáp.
- **Vẫn nhắc khi mất mạng**: Gateway nhắc thay khi mất CoreIOT, hộp tự nhắc khi tắt cả PC.

## Kiến trúc hệ thống

```mermaid
flowchart TB
    subgraph Cloud["☁️ CoreIOT"]
        GWD[Gateway device<br/>HomeGateway-01]
        RC[RuleChain<br/>nhắc · chờ windowMin · báo động]
        DB[Dashboard<br/>lịch sử uống thuốc]
        OTA[OTA package]
    end
    subgraph Home["🏠 PC Gateway tại nhà"]
        APP[Gateway app<br/>Python + SQLite]
        MQ[Mosquitto :1883]
        UI[Web UI local :5000]
        FW[OTA server :8000]
    end
    subgraph Box["💊 Hộp thuốc · YoloUNO + Tasmota"]
        S[DHT20 · I2C]
        SW[Công tắc nắp KW12]
        SPK[DFPlayer + loa]
        LED[LED D13]
    end
    Phone["📱 Điện thoại người nhà"]
    Tablet["📟 Tablet tại nhà"]

    GWD <-- "MQTT v1/gateway/*" --> APP
    APP <--> MQ
    MQ <-- "MQTT local (Wi-Fi)" --> Box
    FW -- "tải .bin, schedule.be" --> Box
    RC -- "email / push" --> Phone
    UI --> Tablet
```

Hộp thuốc không bao giờ kết nối thẳng Internet: mọi dữ liệu và lệnh đi qua broker trên PC Gateway, rồi qua **một kết nối MQTT duy nhất** lên CoreIOT.

## Tính năng và tiêu chí đáp ứng

| Mã | Tiêu chí | Hiện thực | Thư mục |
| --- | --- | --- | --- |
| T01 | Cảm biến I2C trên Tasmota | DHT20 qua cổng Grove I2C | [`firmware/`](firmware/) |
| T08 | IoT Gateway trên PC | Gom dữ liệu, đẩy lên CoreIOT, phân phối RPC | [`gateway/`](gateway/) |
| T10 | Giao diện local trên Gateway | Flask + Server-Sent Events, dùng được khi mất Internet | [`gateway/`](gateway/) |
| T11 | Dashboard từ template | Lịch sử uống thuốc, nhiệt độ, điều khiển | [`coreiot/`](coreiot/) |
| T12 | RuleChain | Tick mỗi phút, nhắc, chờ, báo bỏ liều | [`coreiot/`](coreiot/) |
| T13 | Notification khi vượt ngưỡng | Email + notification CoreIOT | [`coreiot/`](coreiot/) |
| T14 | OTA firmware | Gói OTA CoreIOT → Gateway tải, phục vụ cho Tasmota; nạp lại `schedule.be` khi đổi lịch | [`gateway/`](gateway/), [`firmware/`](firmware/) |
| T15 | Gateway CoreIOT ↔ Gateway local | Gateway MQTT API 2 chiều, tự tạo thiết bị, gửi bù khi mất mạng | [`gateway/`](gateway/) |
| N02 | Giọng nói – âm thanh | DFPlayer Mini phát file ghi âm | [`audio/`](audio/) |

## Phần cứng

| Linh kiện | Vai trò |
| --- | --- |
| YoloUNO (ESP32-S3, OhStem) | Vi điều khiển chạy Tasmota32-S3 |
| DHT20 (I2C, Grove) | Nhiệt độ, độ ẩm trong hộp (driver Berry `dht20.be`) |
| Công tắc hành trình KW12 | Nhận biết mở/đóng nắp |
| DFPlayer Mini + thẻ microSD + loa 3 W | Phát giọng nói nhắc nhở |
| LED D13 (có sẵn trên mạch) | Báo hiệu khi đến giờ uống thuốc |

Sơ đồ chân chi tiết: [`docs/hardware.md`](docs/hardware.md).

## Cấu trúc thư mục

```
smart-medbox/
├── firmware/        # Tasmota: cấu hình, Rules, script Berry lịch dự phòng
├── gateway/         # PC Gateway (Python): MQTT local ↔ CoreIOT, UI local, OTA
├── coreiot/         # File JSON xuất từ CoreIOT: device profile, alarm rules, RuleChain, Dashboard
├── audio/           # File ghi âm 0001.mp3 … 0006.mp3 cho DFPlayer
├── docs/            # Tài liệu kỹ thuật, giao thức, kế hoạch kiểm thử
└── .github/         # CI, mẫu issue, mẫu pull request
```

## Bắt đầu nhanh

**1. Hộp thuốc** – xem [`firmware/README.md`](firmware/README.md): build Tasmota32-S3 có I2C + MP3 Player + Berry, nạp lần đầu qua USB, dán lệnh cấu hình và Rules, tải các script Berry.

**2. Gateway**

```bat
cd gateway
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
copy config.example.yaml config.yaml   :: điền mật khẩu MQTT, token HomeGateway-01
python -m medbox_gateway --config config.yaml
```

Cài Mosquitto và bật Mobile hotspot trước: xem [`gateway/README.md`](gateway/README.md).

**3. CoreIOT** – xem [`coreiot/README.md`](coreiot/README.md): import device profile, alarm rules, RuleChain, Dashboard.

## Tài liệu

| Tài liệu | Nội dung |
| --- | --- |
| [`docs/architecture.md`](docs/architecture.md) | Kiến trúc và luồng dữ liệu |
| [`docs/mqtt-topics.md`](docs/mqtt-topics.md) | Topic, payload, RPC, khoá dữ liệu CoreIOT |
| [`docs/hardware.md`](docs/hardware.md) | Linh kiện, sơ đồ chân |
| [`docs/test-plan.md`](docs/test-plan.md) | Kịch bản kiểm thử TC01–TC19 |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | Quy trình làm việc nhóm trên Git |

## Nhóm thực hiện

| Vai trò | Thành viên | Phụ trách |
| --- | --- | --- |
| TV1 – Phần cứng, Tasmota, OTA thiết bị | Dương Lê Ngọc Khang | `firmware/`, `audio/` |
| TV2 – PC Gateway | Nguyễn Gia Hưng | `gateway/` |
| TV3 – CoreIOT, kiểm thử, báo cáo | Đặng Bá Khôi | `coreiot/`, `docs/` |