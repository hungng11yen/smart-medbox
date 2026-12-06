"""Kết nối MQTT local với các hộp thuốc chạy Tasmota (T08)."""

from __future__ import annotations

import logging
from collections.abc import Callable

import paho.mqtt.client as mqtt

from medbox_gateway import tasmota_adapter as ta

log = logging.getLogger(__name__)

# Callback: (device_topic, kind, data) – data đã chuẩn hoá bởi tasmota_adapter.parse
OnData = Callable[[str, str, dict], None]

SUBSCRIPTIONS = [
    "tele/+/SENSOR",
    "tele/+/LWT",
    "tele/+/STATE",
    "stat/+/RESULT",
    "stat/+/STATUS2",
    "medbox/+/#",
]


class LocalBus:
    """Giữ kết nối tới Mosquitto, tự kết nối lại khi rớt."""

    def __init__(self, cfg: dict, on_data: OnData) -> None:
        self.cfg = cfg
        self.on_data = on_data
        self.connected = False
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                                  client_id=cfg.get("client_id", "medbox-gateway-local"))
        if cfg.get("user"):
            self.client.username_pw_set(cfg["user"], cfg.get("password"))
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_message = self._on_message
        self.client.reconnect_delay_set(1, 30)

    def start(self) -> None:
        """Kết nối broker (không chặn), subscribe khi kết nối xong, chạy vòng lặp nền."""
        host, port = self.cfg.get("host", "127.0.0.1"), int(self.cfg.get("port", 1883))
        log.info("Kết nối MQTT local %s:%s", host, port)
        self.client.connect_async(host, port, keepalive=30)
        self.client.loop_start()

    def stop(self) -> None:
        self.client.disconnect()
        self.client.loop_stop()

    def send_cmd(self, device_topic: str, cmd: str, value: str = "") -> None:
        """Publish lệnh tới cmnd/<device_topic>/<cmd>, vd send_cmd('medbox01', 'Event', 'remind=1')."""
        topic = f"cmnd/{device_topic}/{cmd}"
        log.info("→ hộp %s: %s", topic, value)
        self.client.publish(topic, value, qos=1)

    def send(self, device_topic: str, command: tuple[str, str]) -> None:
        """Gửi cặp (cmd, value) do tasmota_adapter.cmd_* trả về."""
        self.send_cmd(device_topic, *command)

    # ---- callback của paho ----
    def _on_connect(self, client, userdata, flags, reason_code, properties) -> None:
        if reason_code.is_failure:
            log.error("MQTT local từ chối kết nối: %s (sai user/password?)", reason_code)
            return
        self.connected = True
        client.subscribe([(t, 1) for t in SUBSCRIPTIONS])
        log.info("Đã kết nối MQTT local, subscribe %d topic", len(SUBSCRIPTIONS))

    def _on_disconnect(self, client, userdata, flags, reason_code, properties) -> None:
        self.connected = False
        log.warning("Mất kết nối MQTT local (%s), đang thử lại...", reason_code)

    def _on_message(self, client, userdata, msg) -> None:
        split = ta.split_topic(msg.topic)
        if not split:
            return
        dev, kind = split
        data = ta.parse(kind, msg.payload)
        if not data:
            return
        try:
            self.on_data(dev, kind, data)
        except Exception:  # không để 1 tin lỗi làm chết vòng lặp MQTT
            log.exception("Lỗi xử lý tin %s", msg.topic)
