"""Kết nối MQTT local với các hộp thuốc chạy Tasmota (T08)."""

from __future__ import annotations

from collections.abc import Callable

# Callback: (device_topic, data) với data là dict đã chuẩn hoá bởi tasmota_adapter.parse
OnData = Callable[[str, dict], None]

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

    def start(self) -> None:
        """Kết nối broker bằng user/password trong cfg, subscribe SUBSCRIPTIONS, chạy loop nền."""
        raise NotImplementedError

    def stop(self) -> None:
        """Ngắt kết nối gọn gàng khi tắt chương trình."""
        raise NotImplementedError

    def send_cmd(self, device_topic: str, cmd: str, value: str = "") -> None:
        """Publish lệnh tới cmnd/<device_topic>/<cmd>.

        Ví dụ: send_cmd('medbox01', 'Event', 'remind=1').
        """
        raise NotImplementedError

    def _on_message(self, client, userdata, msg) -> None:
        """Tách topic bằng split_topic, chuẩn hoá bằng parse, rồi gọi self.on_data."""
        raise NotImplementedError
