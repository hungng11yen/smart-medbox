"""Điểm khởi chạy Gateway: đọc config, nối các module với nhau."""

from __future__ import annotations

import argparse
import logging
import signal
import sys
import threading
from datetime import datetime

from medbox_gateway import tasmota_adapter as ta
from medbox_gateway.config import load_config
from medbox_gateway.coreiot_link import CoreIotLink
from medbox_gateway.fallback import Fallback
from medbox_gateway.local_bus import LocalBus
from medbox_gateway.ota import Ota
from medbox_gateway.rpc_router import RpcRouter
from medbox_gateway.state import StateStore
from medbox_gateway.store import Store, now_ms
from medbox_gateway.webui import Broadcaster, create_app

log = logging.getLogger("medbox")

SHARED_KEYS = ["schedule", "windowMin", "remindEveryMin", "tempMax", "humMax"]


class Gateway:
    def __init__(self, cfg) -> None:
        self.cfg = cfg
        self.store = Store(cfg.storage.get("db_path", "gateway.db"))
        self.store.init_schema()
        self.state = StateStore(cfg.devices)
        self.broadcaster = Broadcaster()
        self.bus = LocalBus(cfg.local_mqtt, self.on_device_data)
        self.link = CoreIotLink(cfg.coreiot, self.store, on_rpc=self.on_rpc, on_attr=self.on_attr,
                                on_connected=self.on_cloud_connected)
        self.ota = Ota(cfg, self.bus, self.link, self.state, self.store)
        self.router = RpcRouter(self.bus, self.state, self.store, self.ota, lambda: self.link.connected)
        self.fallback = Fallback(self.bus, self.link, self.state, self.store,
                                 cfg.storage.get("timezone", "Asia/Ho_Chi_Minh"))
        self._restore_today()

    def _restore_today(self) -> None:
        """Nạp lại các lần mở nắp hôm nay từ SQLite, để giao diện đúng sau khi khởi động lại."""
        midnight = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        for dev in self.state.all():
            for e in self.store.events_since(dev.name, int(midnight.timestamp() * 1000), ("lid_open",)):
                dev.dose.add_open(datetime.fromtimestamp(e["ts"] / 1000))

    # ---------- Dữ liệu từ hộp ----------
    def on_device_data(self, device_topic: str, kind: str, data: dict) -> None:
        """Hàm trung tâm, gọi mỗi khi có dữ liệu từ hộp."""
        dev = self.state.by_topic(device_topic)
        if dev is None:
            log.warning("Tin từ hộp lạ '%s' – thêm vào mục devices trong config.yaml nếu cần", device_topic)
            return
        with self.state.lock:
            self.state.touch(dev)
            ts = now_ms()
            if kind == ta.KIND_LWT:
                was = dev.online
                dev.online = data["online"]
                if dev.online:
                    self.link.connect_device(dev.name, dev.type)
                    self.link.send_telemetry(dev.name, {"online": True}, ts)
                    self.bus.send(dev.topic, ta.cmd_status_fw())
                    if not was:
                        log.info("Hộp %s online", dev.name)
                else:
                    self.link.send_telemetry(dev.name, {"online": False}, ts)
                    log.warning("Hộp %s offline", dev.name)
            elif kind == ta.KIND_SENSOR:
                dev.temperature = data.get("temperature")
                dev.humidity = data.get("humidity", dev.humidity)
                self.store.save_telemetry(dev.name, data, ts)
                self.link.send_telemetry(dev.name, data, ts)
            elif kind == ta.KIND_LID:
                dev.lid = data["lid"]
                self.store.save_event(dev.name, "lid_open" if dev.lid else "lid_close", ts=ts)
                if dev.lid:
                    dev.dose.add_open(datetime.fromtimestamp(ts / 1000))
                self.link.send_telemetry(dev.name, {"lid": dev.lid}, ts)
            elif kind == ta.KIND_STATE:
                dev.rssi = data["rssi"]
                self.link.send_telemetry(dev.name, data, ts)
            elif kind == ta.KIND_EVENT:
                evt = data["event"]
                self.store.save_event(dev.name, str(evt.get("type", "event")), evt, ts)
                if evt.get("type") == "local_remind":
                    self.link.send_telemetry(dev.name, {"localRemind": evt.get("track")}, ts)
            elif kind == ta.KIND_ATTR:
                if "scheduleVer" in data:
                    self.ota.on_schedule_ver(dev, str(data["scheduleVer"]))
                others = {k: v for k, v in data.items() if k != "scheduleVer"}
                if others:
                    self.link.send_attributes(dev.name, others)
            elif kind == ta.KIND_STATUS2:
                # Luôn gửi lại (chỉ xảy ra khi hộp vừa online): CoreIOT luôn có phiên bản đúng,
                # kể cả khi lần gửi trước bị mất hoặc thiết bị trên CoreIOT vừa được tạo lại.
                dev.fw_version = data["fwVersion"]
                self.link.send_attributes(dev.name, {"fwVersion": dev.fw_version})
            elif kind == ta.KIND_RESULT:
                log.debug("RESULT %s: %s", dev.name, data["result"])
        self.push_status(dev)

    def push_status(self, dev) -> None:
        self.broadcaster.broadcast("status", dev.snapshot(self.link.connected))

    # ---------- Từ CoreIOT ----------
    def on_rpc(self, device_name: str, request_id: int, method: str, params: dict) -> dict:
        return self.router.route_rpc(device_name, request_id, method, params)

    def on_attr(self, device_name: str, attrs: dict) -> None:
        dev = self.state.by_name(device_name)
        if dev is None:
            return
        shared = {k: v for k, v in attrs.items() if k in SHARED_KEYS}
        if shared:
            old_schedule = dev.shared.get("schedule")
            dev.shared.update(shared)
            if "schedule" in shared and shared["schedule"] != old_schedule:
                self.fallback.load_schedule(dev.name, dev.shared["schedule"])
                self.ota.push_schedule(dev)
        if "fw_version" in attrs and "fw_checksum" in attrs:
            self.ota.on_fw_attributes(dev, attrs)
        self.push_status(dev)

    def on_cloud_connected(self) -> None:
        for dev in self.state.all():
            if dev.online:
                self.link.connect_device(dev.name, dev.type)
            self.link.request_shared(dev.name, SHARED_KEYS)
            self.push_status(dev)

    # ---------- Chạy ----------
    def run(self) -> None:
        self.ota.serve_files()
        self.fallback.start()
        self.bus.start()
        self.link.start()
        app = create_app(self.state, self.router, self.store, self.broadcaster, lambda: self.link.connected)
        host = self.cfg.http.get("ui_host", "0.0.0.0")
        port = int(self.cfg.http.get("ui_port", 5000))
        log.info("Giao diện local: http://%s:%s/", self.cfg.http.get("public_ip", "localhost"), port)
        app.run(host=host, port=port, threaded=True, use_reloader=False)

    def stop(self) -> None:
        log.info("Đang tắt Gateway...")
        for f in (self.bus.stop, self.link.stop, self.fallback.scheduler.shutdown, self.store.close):
            try:
                f()
            except Exception:
                pass


def main() -> None:
    parser = argparse.ArgumentParser(description="Smart MedBox PC Gateway")
    parser.add_argument("--config", default="config.yaml", help="đường dẫn config.yaml")
    parser.add_argument("--log-level", default="INFO")
    args = parser.parse_args()

    # Windows: khi chuyển log ra file (> gateway.log), Python dùng bảng mã cũ của máy và
    # không ghi được tiếng Việt. Ép UTF-8 để log luôn đọc được.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    logging.basicConfig(level=args.log_level, format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    try:
        cfg = load_config(args.config)
    except (FileNotFoundError, ValueError) as exc:
        log.error("%s", exc)
        sys.exit(1)
    log.info("Đã đọc config: %d thiết bị", len(cfg.devices))

    gw = Gateway(cfg)

    def _stop(*_):
        gw.stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, _stop)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _stop)
    if threading.current_thread() is threading.main_thread():
        gw.run()


if __name__ == "__main__":
    main()
