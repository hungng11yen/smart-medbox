# PC Gateway

Người phụ trách: Nguyễn Gia Hưng. Chương trình Python chạy trên PC (Windows) cùng máy với Mosquitto. Nó là cầu nối giữa hộp thuốc (Tasmota, MQTT local) và CoreIOT (Gateway MQTT API), đồng thời chạy giao diện web cho người nhà và vẫn nhắc uống thuốc khi mất Internet.

```
Hộp (Tasmota) ⇄ Mosquitto :1883 ⇄ Gateway ⇄ app.coreiot.io:1883 (token HomeGateway-01)
                                    │
                                    ├─ Web UI  http://<IP-PC>:5000   (SSE, chạy cả khi mất mạng)
                                    ├─ HTTP OTA http://<IP-PC>:8000   (firmware .bin + schedule.be)
                                    └─ SQLite  gateway.db             (lịch sử, hàng đợi gửi bù, lịch đã nhận)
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
| `pytest -q` | Sau mỗi lần sửa code | 48 test tự động cho từng module và luồng chính, không cần mạng |
| `python tools/selfcheck.py` | Gateway **đang tắt** | Python, thư viện, múi giờ, config, IP, Mosquitto, token CoreIOT, cổng, file mẫu lịch |
| `python tools/e2e_local.py` | Gateway + hộp đang chạy | Luồng trong nhà: nắp, cảm biến, Web UI, SSE, lệnh xuống hộp, phát hiện mất kết nối |
| `python tools/cloud_check.py --user <email>` | Gateway nối CoreIOT, hộp online | Luồng qua CoreIOT: telemetry, attribute, RPC, đổi lịch tới hộp (cần tài khoản CoreIOT chủ thiết bị) |

`deploy\windows\check_all.bat` chạy liền `pytest` và `selfcheck`. Mỗi công cụ in ĐẠT/LỖI kèm cách sửa và lưu báo cáo Markdown vào `test-results/` (đã nằm trong `.gitignore`, chỉ chép bản cần làm minh chứng vào báo cáo). Với hộp thật, chạy `e2e_local.py --real-box` (mở/đóng nắp bằng tay khi được nhắc).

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
| `fallback.py` | Nhắc dự phòng khi mất CoreIOT ≥ 2 phút: nhắc lúc T+2, bỏ qua nếu đã mở nắp; lịch sai không xoá lịch cũ |
| `ota.py` | Máy chủ HTTP cổng 8000; OTA firmware (báo telemetry `fw_state`); sinh và đẩy `schedule.be` |
| `webui.py` + `templates/index.html` | Flask + Server-Sent Events, giao diện chữ to cho người già |

## Topic & API

- Từ hộp: `tele/<topic>/SENSOR|STATE|LWT`, `stat/<topic>/STATUS2|RESULT`, `medbox/<topic>/lid|event|attr`
- Xuống hộp: `cmnd/<topic>/Event` (`remind=n`, `say=n`, `stop`), `cmnd/<topic>/Backlog`, `cmnd/<topic>/Status 2`
- CoreIOT: `v1/gateway/connect`, `v1/gateway/telemetry`, `v1/gateway/attributes`, `v1/gateway/attributes/request`, `v1/gateway/rpc`
- Web UI: `GET /api/status`, `GET /api/history`, `POST /api/cmd/stop|test|volume`, `POST /api/schedule`, `GET /api/stream` (SSE)

## Lịch uống thuốc

- Lịch chính thức là shared attribute `schedule` trên CoreIOT. Gateway kiểm tra trước khi dùng: lịch rỗng hoặc sai dạng bị bỏ qua, hộp giữ lịch đang chạy.
- Phiên bản lịch suy ra từ nội dung, ví dụ `0700-1200-1900-1feb`. Hộp nạp xong báo `scheduleVer`; khác phiên bản Gateway giữ thì Gateway đẩy lại.
- Sửa lịch trên Web UI: áp dụng ngay cho hộp, gửi client attribute `scheduleRequest` lên CoreIOT (RuleChain cần chép sang `schedule`).

## OTA firmware

- Tạo gói trên CoreIOT bằng **Use external URL** rồi gán cho `MedBox-01`. Gói loại này không có checksum: Gateway ghi SHA-256 của file tải về vào log.
- RPC `fwUpdate {"url","version","sha256"}` thì Gateway kiểm tra SHA-256, sai thì báo `FAILED`.
- Gateway từ chối khi đang có liều chờ uống; báo `UPDATED` khi hộp lên phiên bản **hoặc** thời điểm build mới, quá 5 phút báo `FAILED`. Nạp lại đúng bản đang chạy sẽ ra `FAILED (timeout)`.

## Âm lượng

Gateway đọc âm lượng từ phản hồi của hộp (`stat/<topic>/RESULT = {"MP3Volume":70}`, `Mem1`) và gửi telemetry `volume`, nên Web UI và Dashboard luôn hiện cùng giá trị.

## Kiểm tra

```bat
ruff check .
pytest -q
```

## Chạy như service (tuỳ chọn)

Dùng NSSM: `nssm install MedBoxGateway "<đường-dẫn>\.venv\Scripts\python.exe" "-m medbox_gateway --config <đường-dẫn>\config.yaml"`, đặt *Startup directory* là thư mục `gateway`.