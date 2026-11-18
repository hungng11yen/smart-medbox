"""Điểm khởi chạy Gateway: đọc config, nối các module với nhau."""

from __future__ import annotations

import argparse
import logging

from medbox_gateway.config import load_config

log = logging.getLogger("medbox")


def on_device_data(device_topic: str, data: dict) -> None:
    """Hàm trung tâm, gọi mỗi khi có dữ liệu từ hộp.

    1. Cập nhật state (trạng thái hiện tại cho UI local).
    2. store.save_telemetry / save_event.
    3. link.send_telemetry hoặc send_attributes lên CoreIOT.
    4. LWT Online/Offline -> link.connect_device / disconnect_device.
    5. webui.broadcast cho tablet.
    """
    raise NotImplementedError


def main() -> None:
    parser = argparse.ArgumentParser(description="Smart MedBox PC Gateway")
    parser.add_argument("--config", default="config.yaml", help="đường dẫn config.yaml")
    parser.add_argument("--log-level", default="INFO")
    args = parser.parse_args()

    logging.basicConfig(
        level=args.log_level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    cfg = load_config(args.config)
    log.info("Đã đọc config: %d thiết bị", len(cfg.devices))

    # TODO(TV2): khởi tạo theo thứ tự
    #   store = Store(...); store.init_schema()
    #   bus = LocalBus(cfg.local_mqtt, on_device_data)
    #   link = CoreIotLink(cfg.coreiot, store, on_rpc=router.route_rpc, on_attr=...)
    #   ota, router, fallback, webui
    #   bus.start(); link.start(); với mỗi device: link.request_shared(...)
    #   chạy socketio.run(app, port=cfg.http['ui_port'])
    raise NotImplementedError("Gateway chưa được hiện thực – xem TODO trong main.py")


if __name__ == "__main__":
    main()
