"""Chuyển RPC từ CoreIOT (hoặc từ giao diện local) thành lệnh cho hộp thuốc (T08, T15).

Bảng method: docs/mqtt-topics.md, mục 3.
"""

from __future__ import annotations

import logging
import threading

from medbox_gateway import tasmota_adapter as ta

log = logging.getLogger(__name__)

SUPPORTED_METHODS = (
    "remind", "say", "stop", "setVolume", "testSpeaker", "fwUpdate", "reloadSchedule", "getStatus",
)
NEED_ONLINE = {"remind", "say", "stop", "setVolume", "testSpeaker", "fwUpdate", "reloadSchedule"}


class RpcRouter:
    def __init__(self, bus, state, store, ota, cloud_connected=lambda: False) -> None:
        self.bus = bus
        self.state = state
        self.store = store
        self.ota = ota
        self.cloud_connected = cloud_connected

    def route_rpc(self, device_name: str, request_id: int, method: str, params: dict) -> dict:
        """Xử lý 1 RPC, trả về dict để CoreIOT nhận làm kết quả."""
        dev = self.state.by_name(device_name)
        if dev is None:
            return {"success": False, "error": f"unknown device {device_name}"}
        if method not in SUPPORTED_METHODS:
            return {"success": False, "error": "unknown method"}
        if method in NEED_ONLINE and not dev.online:
            return {"success": False, "error": "device offline"}
        params = params or {}

        if method == "remind":
            track = int(params.get("track", 1))
            self.bus.send(dev.topic, ta.cmd_remind(track))
            self.store.save_event(dev.name, "remind", {"track": track, "source": "cloud"})
        elif method == "say":
            self.bus.send(dev.topic, ta.cmd_say(int(params.get("track", 5))))
        elif method == "stop":
            self.bus.send(dev.topic, ta.cmd_stop())
        elif method == "setVolume":
            value = params.get("value", params.get("volume", 80))
            self.bus.send(dev.topic, ta.cmd_volume(int(float(value))))
        elif method == "testSpeaker":
            self.bus.send(dev.topic, ta.cmd_say(int(params.get("track", 1))))
        elif method == "fwUpdate":
            for k in ("url", "version", "sha256"):
                if not params.get(k):
                    return {"success": False, "error": f"thiếu tham số {k}"}
            threading.Thread(target=self.ota.handle_fw_update, daemon=True, name="ota",
                             args=(dev, params["url"], str(params["version"]), params["sha256"])).start()
            return {"success": True, "status": "started"}
        elif method == "reloadSchedule":
            ok = self.ota.push_schedule(dev)
            return {"success": True} if ok else {"success": False, "error": "lịch không hợp lệ hoặc thiếu file mẫu"}
        elif method == "getStatus":
            if dev.online:
                self.bus.send(dev.topic, ta.cmd_status_fw())
            return {"success": True, **dev.snapshot(self.cloud_connected())}
        return {"success": True}
