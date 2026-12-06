# PC Gateway

Người phụ trách: **TV2**. Chương trình Python chạy trên PC (Windows) cùng máy với Mosquitto. Nó là cầu nối giữa hộp thuốc (Tasmota, MQTT local) và CoreIOT (Gateway MQTT API), đồng thời chạy giao diện web cho người nhà và vẫn nhắc uống thuốc khi mất Internet.

```
Hộp (Tasmota) ⇄ Mosquitto :1883 ⇄ Gateway ⇄ app.coreiot.io:1883 (token HomeGateway-01)
                                    │
                                    ├─ Web UI  http://<IP-PC>:5000   (SSE, chạy cả khi mất mạng)
                                    ├─ HTTP OTA http://<IP-PC>:8000   (firmware .bin + schedule.be)
                                    └─ SQLite  data/gateway.db        (lịch sử + hàng đợi gửi bù)
```

## Cài đặt nhanh (Windows)

Mosquitto: cài bản Windows vào thư mục mặc định, rồi trong `deploy\windows`:
chuột phải `disable_mosquitto_service.bat` → Run as administrator (tắt dịch vụ mặc định),
nháy đúp `setup_mosquitto.bat` (tạo thư mục `medbox-mosquitto` cạnh `smart-medbox` + 2 tài khoản),
nháy đúp `run_mosquitto.bat` (giữ cửa sổ mở), chuột phải `open_firewall.bat` → Run as administrator.
Cấu hình và mật khẩu Mosquitto nằm ở thư mục `medbox-mosquitto` cạnh repo (ngoài repo, không lên Git), không nằm trong `Program Files` (Windows hay chặn quyền ghi ở đó). Muốn đặt chỗ khác: `setup_mosquitto.bat "D:\duong\dan"` và `run_mosquitto.bat "D:\duong\dan"`.

Gateway:

```bat
cd gateway
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
copy config.example.yaml config.yaml
notepad config.yaml          :: điền mật khẩu MQTT, token CoreIOT, IP của PC
python -m medbox_gateway --config config.yaml
```

Lần sau chỉ cần nháy đúp `deploy\windows\run_gateway.bat`.

> `config.yaml` chứa token và mật khẩu, đã nằm trong `.gitignore`. **Không bao giờ commit file này.**

## Thử khi chưa có hộp thật

```bat
python tools\fake_tasmota.py --user medbox --password <mat-khau-medbox>
```

Hộp giả gửi nhiệt độ/độ ẩm, nhận lệnh nhắc/loa/OTA giống Tasmota. Gõ `m` (mở nắp), `d` (đóng nắp), `n` (nóng), `b` (bình thường), `x` (mất kết nối), `o` (kết nối lại), `q` (thoát) rồi Enter.

## Công cụ kiểm tra

| Lệnh | Khi nào chạy | Kiểm tra gì |
| --- | --- | --- |
| `pytest -q` | Sau mỗi lần sửa code | 24 test tự động cho từng module, không cần mạng |
| `python tools/selfcheck.py` | Gateway **đang tắt** | Python, thư viện, múi giờ, config, IP, Mosquitto, token CoreIOT, cổng, file mẫu lịch |
| `python tools/e2e_local.py` | Gateway + hộp đang chạy | Luồng trong nhà: nắp, cảm biến, Web UI, SSE, lệnh xuống hộp, phát hiện mất kết nối |
| `python tools/cloud_check.py --user <email>` | Gateway nối CoreIOT, hộp online | Luồng qua CoreIOT: telemetry, attribute, RPC, đổi lịch tới hộp |

`deploy\windows\check_all.bat` chạy liền `pytest` và `selfcheck`. Mỗi công cụ in ĐẠT/LỖI kèm cách sửa và lưu báo cáo Markdown vào `test-results/` để đưa vào báo cáo nhóm. Với hộp thật, chạy `e2e_local.py --real-box` (mở/đóng nắp bằng tay khi được nhắc).

## Module

| Module | Vai trò |
| --- | --- |
| `main.py` | Khởi tạo, nối các module, hàm trung tâm `on_device_data`, xử lý shared attribute |
| `local_bus.py` | MQTT local với Tasmota (paho-mqtt 2.x, tự kết nối lại) |
| `tasmota_adapter.py` | Đọc payload Tasmota thành dữ liệu chung; tạo lệnh `cmnd/...` |
| `coreiot_link.py` | Gateway MQTT API: connect/telemetry/attributes/RPC, gửi bù khi có mạng lại |
| `rpc_router.py` | RPC từ dashboard → lệnh Tasmota (`remind`, `say`, `stop`, `setVolume`, `testSpeaker`, `fwUpdate`, `reloadSchedule`, `getStatus`) |
| `state.py` | Trạng thái hộp + trạng thái từng liều trong ngày (đã uống / trễ / bỏ lỡ) |
| `store.py` | SQLite: telemetry, sự kiện, hàng đợi outbox |
| `fallback.py` | Lịch nhắc dự phòng khi mất CoreIOT ≥ 2 phút |
| `ota.py` | Máy chủ HTTP cho firmware, tải + kiểm SHA256, báo `fw_state`; đẩy `schedule.be` |
| `webui.py` + `templates/index.html` | Flask + Server-Sent Events, giao diện chữ to cho người già |

## Topic & API

- Từ hộp: `tele/<topic>/SENSOR|STATE|LWT`, `stat/<topic>/STATUS2|RESULT`, `medbox/<topic>/lid|event|attr`
- Xuống hộp: `cmnd/<topic>/Event` (`remind=n`, `say=n`, `stop`), `cmnd/<topic>/Backlog`, `cmnd/<topic>/Status 2`
- CoreIOT: `v1/gateway/connect`, `v1/gateway/telemetry`, `v1/gateway/attributes`, `v1/gateway/attributes/request`, `v1/gateway/rpc`
- Web UI: `GET /api/status`, `GET /api/history`, `POST /api/cmd/stop|test|volume`, `GET /api/stream` (SSE)

## Kiểm tra

```bat
ruff check .
pytest -q
```

## Chạy như service (tuỳ chọn)

Dùng NSSM: `nssm install MedBoxGateway "<đường-dẫn>\.venv\Scripts\python.exe" "-m medbox_gateway --config <đường-dẫn>\config.yaml"`, đặt *Startup directory* là thư mục `gateway`.
