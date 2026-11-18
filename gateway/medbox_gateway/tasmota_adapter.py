"""Chuyển payload Tasmota <-> dữ liệu chuẩn của hệ thống.

Hợp đồng dữ liệu: docs/mqtt-topics.md, mục 1.
"""

from __future__ import annotations

# Kiểu tin Gateway nhận từ hộp, tách từ topic
KIND_SENSOR = "SENSOR"     # tele/<topic>/SENSOR
KIND_LWT = "LWT"           # tele/<topic>/LWT
KIND_STATE = "STATE"       # tele/<topic>/STATE
KIND_LID = "lid"           # medbox/<topic>/lid
KIND_EVENT = "event"       # medbox/<topic>/event
KIND_ATTR = "attr"         # medbox/<topic>/attr
KIND_STATUS2 = "STATUS2"   # stat/<topic>/STATUS2


def split_topic(topic: str) -> tuple[str, str] | None:
    """Tách MQTT topic thành (device_topic, kind).

    Ví dụ: 'tele/medbox01/SENSOR' -> ('medbox01', 'SENSOR');
           'medbox/medbox01/lid'  -> ('medbox01', 'lid').
    Topic không thuộc hệ thống -> None.
    """
    raise NotImplementedError


def parse(kind: str, payload: bytes | str) -> dict:
    """Chuẩn hoá 1 tin từ hộp thành dict dữ liệu chung.

    - SENSOR  -> {'temperature': float, 'humidity': float}  (đọc khoá 'AHT2X' của DHT20)
    - LWT     -> {'online': bool}
    - STATE   -> {'rssi': int}
    - lid     -> {'lid': 0|1}
    - event   -> {'event': {...}}
    - attr    -> các khoá client attribute, vd {'scheduleVer': '...'}
    - STATUS2 -> {'fwVersion': '...'}
    Payload hỏng hoặc thiếu khoá -> trả {} (không ném lỗi, chỉ ghi log).
    """
    raise NotImplementedError


# ---- Lệnh gửi xuống hộp: mỗi hàm trả về (command, value) cho LocalBus.send_cmd ----

def cmd_remind(track: int) -> tuple[str, str]:
    """Nhắc uống thuốc: phát track + nháy LED -> ('Event', 'remind=<track>')."""
    raise NotImplementedError


def cmd_say(track: int) -> tuple[str, str]:
    """Chỉ phát 1 câu, không nháy LED -> ('Event', 'say=<track>')."""
    raise NotImplementedError


def cmd_stop() -> tuple[str, str]:
    """Dừng nhắc -> ('Event', 'stop')."""
    raise NotImplementedError


def cmd_volume(value: int) -> tuple[str, str]:
    """Đặt âm lượng 0–100 và lưu vào Mem1 -> ('Backlog', 'MP3Volume v; Mem1 v')."""
    raise NotImplementedError


def cmd_upgrade(url: str) -> tuple[str, str]:
    """OTA firmware -> ('Backlog', 'OtaUrl <url>; Upgrade 1')."""
    raise NotImplementedError


def cmd_fetch_script(url: str) -> tuple[str, str]:
    """Tải và nạp lại schedule.be bằng tasmota.urlfetch() + load()."""
    raise NotImplementedError
