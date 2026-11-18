# PC Gateway

Người phụ trách: **TV2**. Chương trình Python chạy nền trên PC/Raspberry Pi cùng máy với Mosquitto.

## Cài đặt

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp config.example.yaml config.yaml
python -m medbox_gateway --config config.yaml
```

## Module

| Module | Vai trò | Tiêu chí |
| --- | --- | --- |
| `main.py` | Khởi tạo, nối các module, hàm trung tâm `on_device_data` | T08 |
| `local_bus.py` | MQTT local với Tasmota | T08 |
| `tasmota_adapter.py` | Chuẩn hoá payload Tasmota ↔ dữ liệu chung | T08 |
| `coreiot_link.py` | Gateway MQTT API của CoreIOT | T15 |
| `rpc_router.py` | Map RPC từ cloud sang lệnh Tasmota | T08, T15 |
| `store.py` | SQLite: lịch sử + hàng đợi gửi bù | T15 |
| `fallback.py` | Lịch dự phòng khi mất cloud | – |
| `ota.py` | OTA firmware + đẩy lịch mới | T14 |
| `webui.py` | Flask + Socket.IO cho tablet | T10 |

Mỗi hàm trong code hiện là **khung** (docstring mô tả việc cần làm + `NotImplementedError`). Hiện thực xong hàm nào thì bỏ `xfail` ở test tương ứng trong `tests/`.

## Chạy kiểm tra

```bash
ruff check .
pytest -q
```

## Chạy như service

- **Linux / Raspberry Pi**: tạo unit systemd `medbox-gateway.service` chạy `medbox-gateway --config /opt/medbox/config.yaml`, `Restart=always`.
- **Windows**: dùng NSSM để đăng ký service.
