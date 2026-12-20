"""Điểm khởi chạy Gateway: đọc config, nối các module với nhau."""

from __future__ import annotations

import argparse
import logging
import signal
import sys
import threading
import time
from datetime import datetime

from medbox_gateway import tasmota_adapter as ta
from medbox_gateway.config import load_config
from medbox_gateway.coreiot_link import CoreIotLink
from medbox_gateway.fallback import Fallback
from medbox_gateway.local_bus import LocalBus
from medbox_gateway.ota import Ota
from medbox_gateway.rpc_router import RpcRouter
from medbox_gateway.state import DEFAULT_SCHEDULE, StateStore, parse_schedule, schedule_version
from medbox_gateway.store import Store, now_ms
from medbox_gateway.webui import Broadcaster, create_app

log = logging.getLogger("medbox")

SHARED_KEYS = ["schedule", "windowMin", "remindEveryMin", "tempMax", "humMax"]
RESYNC_S = 120        # không đẩy lại cùng một phiên bản lịch trong vòng 2 phút
ONLINE_CHECK_S = 20   # hộp online lại: chờ hộp tự báo scheduleVer, quá 20 giây thì kiểm tra và đẩy lịch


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
        self.fallback = Fallback(self.bus, self.link, self.state, self.store,
                                 cfg.storage.get("timezone", "Asia/Ho_Chi_Minh"))
        self.router = RpcRouter(self.bus, self.state, self.store, self.ota, lambda: self.link.connected)
        self._restore_shared()
        self._restore_today()

    # ---------- Nhớ qua lần khởi động lại ----------
    def _restore_shared(self) -> None:
        """Nạp lại lịch và cấu hình đã nhận từ CoreIOT, để lịch dự phòng đúng cả khi khởi động lúc mất mạng."""
        for dev in self.state.all():
            saved = self.store.kv_get(f"shared:{dev.name}")
            if isinstance(saved, dict):
                dev.shared.update({k: v for k, v in saved.items() if k in SHARED_KEYS and k != "schedule"})
                if "schedule" in saved:
                    try:
                        dev.shared["schedule"] = parse_schedule(saved["schedule"])
                        dev.schedule_known = True
                    except ValueError:
                        dev.shared["schedule"] = DEFAULT_SCHEDULE
            pending = self.store.kv_get(f"pending:{dev.name}")
            if pending:
                try:
                    dev.pending_schedule = parse_schedule(pending)
                except ValueError:
                    dev.pending_schedule = None

    def _save_shared(self, dev) -> None:
        data = {k: v for k, v in dev.shared.items() if k != "schedule" or dev.schedule_known}
        self.store.kv_set(f"shared:{dev.name}", data)
        self.store.kv_set(f"pending:{dev.name}", dev.pending_schedule)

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
                    self.bus.send(dev.topic, ta.cmd_query_volume())
                    # Hộp có thể vừa khởi động lại: chưa biết hộp đang chạy lịch nào cho tới khi hộp báo lại
                    dev.schedule_ver = None
                    timer = threading.Timer(ONLINE_CHECK_S, self._ensure_later, args=[dev.name])
                    timer.daemon = True
                    timer.start()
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
                values = {"boxEvent": evt}  # taken, missed, alert, local_remind: để RuleChain/Dashboard dùng
                if evt.get("type") == "local_remind":
                    values["localRemind"] = evt.get("track")
                self.link.send_telemetry(dev.name, values, ts)
            elif kind == ta.KIND_ATTR:
                if "scheduleVer" in data:
                    self.ota.on_schedule_ver(dev, str(data["scheduleVer"]))
                    self.ensure_box_schedule(dev)
                others = {k: v for k, v in data.items() if k != "scheduleVer"}
                if others:
                    self.link.send_attributes(dev.name, others)
            elif kind == ta.KIND_STATUS2:
                # Luôn gửi lại (chỉ xảy ra khi hộp vừa online): CoreIOT luôn có phiên bản đúng,
                # kể cả khi lần gửi trước bị mất hoặc thiết bị trên CoreIOT vừa được tạo lại.
                dev.fw_version = data["fwVersion"]
                dev.fw_build = data.get("fwBuild", dev.fw_build)
                self.link.send_attributes(dev.name, {"fwVersion": dev.fw_version})
                self.link.send_telemetry(dev.name, {"current_fw_version": dev.fw_version}, ts)
            elif kind == ta.KIND_RESULT:
                log.debug("RESULT %s: %s", dev.name, data["result"])
                vol = data.get("volume")
                if vol is not None and vol != dev.volume:
                    # Âm lượng đổi (từ Web UI, CoreIOT hay Console): báo cho cả CoreIOT và Web UI
                    dev.volume = vol
                    self.link.send_telemetry(dev.name, {"volume": vol}, ts)
                    log.info("Âm lượng %s: %d%%", dev.name, vol)
        self.push_status(dev)

    def push_status(self, dev) -> None:
        self.broadcaster.broadcast("status", dev.snapshot(self.link.connected))

    # ---------- Lịch trên hộp ----------
    def ensure_box_schedule(self, dev) -> bool:
        """Hộp chạy lịch khác lịch Gateway đang giữ (vd đổi lịch lúc hộp offline) -> đẩy lại. True nếu đã đẩy."""
        if not dev.schedule_known or not dev.online:
            return False
        try:
            want = schedule_version(dev.schedule)
        except ValueError:
            return False
        if dev.schedule_ver == want:
            return False
        if dev.last_push and dev.last_push[0] == want and time.time() - dev.last_push[1] < RESYNC_S:
            return False  # vừa đẩy xong, chờ hộp báo lại
        log.info("Hộp %s đang chạy lịch %s, Gateway giữ lịch %s: đẩy lại", dev.name, dev.schedule_ver, want)
        return self.ota.push_schedule(dev)

    def _ensure_later(self, device_name: str) -> None:
        dev = self.state.by_name(device_name)
        if dev is None:
            return
        with self.state.lock:
            self.ensure_box_schedule(dev)

    def set_local_schedule(self, dev, items) -> dict:
        """Lịch sửa trên Web UI: áp dụng ngay cho hộp và lịch dự phòng, gửi đề nghị lên CoreIOT.

        CoreIOT giữ lịch chính thức (shared attribute 'schedule'). Gateway không tự ghi được shared
        attribute, nên gửi client attribute 'scheduleRequest'; RuleChain của TV3 chép nó sang
        'schedule'. Khi CoreIOT gửi về đúng lịch này, lịch hết trạng thái "chờ xác nhận".
        """
        try:
            new = parse_schedule(items)
        except ValueError as exc:
            return {"success": False, "invalid": True, "error": str(exc)}
        with self.state.lock:
            dev.pending_schedule = new
            dev.shared["schedule"] = new
            dev.schedule_known = True
            self._save_shared(dev)
            self.fallback.load_schedule(dev.name, new)
            ok = self.ota.push_schedule(dev)
        self.link.send_attributes(dev.name, {"scheduleRequest": new})
        self.store.save_event(dev.name, "schedule_local", {"schedule": new})
        self.push_status(dev)
        if not ok:
            return {"success": False, "error": "không tạo được schedule.be (thiếu file mẫu?)"}
        return {"success": True, "ver": schedule_version(new), "boxOnline": dev.online,
                "cloud": self.link.connected}

    # ---------- Từ CoreIOT ----------
    def on_rpc(self, device_name: str, request_id: int, method: str, params: dict) -> dict:
        return self.router.route_rpc(device_name, request_id, method, params)

    def on_attr(self, device_name: str, attrs: dict, source: str = "update") -> None:
        """source = "update" (CoreIOT đẩy khi có thay đổi) hoặc "response" (Gateway hỏi lúc vừa kết nối)."""
        dev = self.state.by_name(device_name)
        if dev is None:
            return
        with self.state.lock:
            shared = {k: v for k, v in attrs.items() if k in SHARED_KEYS}
            new = None
            if "schedule" in shared:
                try:
                    new = parse_schedule(shared["schedule"])
                except ValueError as exc:
                    log.warning("Bỏ qua 'schedule' không hợp lệ từ CoreIOT (%s); hộp giữ lịch đang chạy", exc)
                    self.store.save_event(dev.name, "schedule_rejected", {"error": str(exc)})
                    new = None
                    del shared["schedule"]
                else:
                    pending = dev.pending_schedule
                    if pending is not None and new != pending and source == "response":
                        log.info("CoreIOT vẫn giữ lịch cũ; giữ lịch vừa sửa trên Web UI, chờ CoreIOT cập nhật")
                        new = None
                        del shared["schedule"]
                    else:
                        if pending is not None:
                            log.info("CoreIOT đã xác nhận lịch" if new == pending
                                     else "Lịch trên Dashboard thay cho lịch sửa trên Web UI")
                            dev.pending_schedule = None
                        shared["schedule"] = new
            if shared:
                changed = new is not None and (not dev.schedule_known or new != dev.schedule)
                dev.shared.update(shared)
                if new is not None:
                    dev.schedule_known = True
                self._save_shared(dev)
                if changed:
                    self.fallback.load_schedule(dev.name, new)
                    self.ota.push_schedule(dev)
                elif new is not None:
                    self.ensure_box_schedule(dev)
            # Gói "Use external URL" chỉ có fw_title, fw_version, fw_url (CoreIOT không gửi checksum)
            if "fw_version" in attrs and ("fw_url" in attrs or "fw_checksum" in attrs):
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
        app = create_app(self.state, self.router, self.store, self.broadcaster, lambda: self.link.connected,
                         set_schedule=self.set_local_schedule)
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