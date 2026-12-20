"""Chuyển payload Tasmota <-> dữ liệu chuẩn của hệ thống.

Hợp đồng dữ liệu: docs/mqtt-topics.md, mục 1.
"""

from __future__ import annotations

import json
import logging

log = logging.getLogger(__name__)

# Kiểu tin Gateway nhận từ hộp, tách từ topic
KIND_SENSOR = "SENSOR"     # tele/<topic>/SENSOR
KIND_LWT = "LWT"           # tele/<topic>/LWT
KIND_STATE = "STATE"       # tele/<topic>/STATE
KIND_RESULT = "RESULT"     # stat/<topic>/RESULT
KIND_STATUS2 = "STATUS2"   # stat/<topic>/STATUS2
KIND_LID = "lid"           # medbox/<topic>/lid
KIND_EVENT = "event"       # medbox/<topic>/event
KIND_ATTR = "attr"         # medbox/<topic>/attr

_TELE = {KIND_SENSOR, KIND_LWT, KIND_STATE}
_STAT = {KIND_RESULT, KIND_STATUS2}
_MEDBOX = {KIND_LID, KIND_EVENT, KIND_ATTR}


def split_topic(topic: str) -> tuple[str, str] | None:
    """Tách MQTT topic thành (device_topic, kind).

    'tele/medbox01/SENSOR' -> ('medbox01', 'SENSOR'); 'medbox/medbox01/lid' -> ('medbox01', 'lid').
    Topic không thuộc hệ thống -> None.
    """
    parts = topic.split("/")
    if len(parts) != 3:
        return None
    prefix, dev, kind = parts
    if (prefix == "tele" and kind in _TELE) or (prefix == "stat" and kind in _STAT) \
            or (prefix == "medbox" and kind in _MEDBOX):
        return dev, kind
    return None


def _json(payload: bytes | str) -> dict | None:
    try:
        text = payload.decode("utf-8") if isinstance(payload, bytes | bytearray) else payload
        data = json.loads(text)
        return data if isinstance(data, dict) else None
    except (ValueError, UnicodeDecodeError):
        return None


def _version(text: str) -> str:
    """'14.3.0(tasmota)' -> '14.3.0'."""
    return text.split("(")[0].strip()


def parse(kind: str, payload: bytes | str) -> dict:
    """Chuẩn hoá 1 tin từ hộp thành dict dữ liệu chung. Payload hỏng -> {} (chỉ ghi log)."""
    if kind == KIND_LWT:
        text = payload.decode("utf-8", "ignore") if isinstance(payload, bytes | bytearray) else payload
        text = text.strip()
        if text in ("Online", "Offline"):
            return {"online": text == "Online"}
        log.warning("LWT lạ: %r", text)
        return {}

    data = _json(payload)
    if data is None:
        log.warning("Payload không phải JSON (%s): %r", kind, payload[:80])
        return {}

    if kind == KIND_SENSOR:
        # DHT20 hiện dưới khoá "AHT2X"; nhận mọi khoá có Temperature để đổi cảm biến không phải sửa code
        for val in data.values():
            if isinstance(val, dict) and "Temperature" in val:
                out = {"temperature": round(float(val["Temperature"]), 1)}
                if "Humidity" in val:
                    out["humidity"] = round(float(val["Humidity"]), 1)
                return out
        return {}
    if kind == KIND_STATE:
        wifi = data.get("Wifi") or {}
        return {"rssi": int(wifi["RSSI"])} if "RSSI" in wifi else {}
    if kind == KIND_LID:
        if "lid" in data:
            return {"lid": 1 if int(data["lid"]) else 0}
        return {}
    if kind == KIND_EVENT:
        return {"event": data}
    if kind == KIND_ATTR:
        return data
    if kind == KIND_STATUS2:
        fwr = data.get("StatusFWR") or {}
        if "Version" not in fwr:
            return {}
        out = {"fwVersion": _version(str(fwr["Version"]))}
        if fwr.get("BuildDateTime"):
            out["fwBuild"] = str(fwr["BuildDateTime"])
        return out
    if kind == KIND_RESULT:
        out = {"result": data}
        vol = _volume(data)
        if vol is not None:
            out["volume"] = vol
        return out
    return {}


def _volume(data: dict) -> int | None:
    """Âm lượng hộp đang dùng, đọc từ phản hồi {"MP3Volume":70} hoặc {"Mem1":"70"} (Mem1 lưu âm lượng)."""
    for key in ("MP3Volume", "Mem1"):
        if key in data:
            try:
                v = int(float(str(data[key]).strip()))
            except ValueError:
                return None
            return v if 0 <= v <= 100 else None
    return None


# ---- Lệnh gửi xuống hộp: mỗi hàm trả về (command, value) cho LocalBus.send_cmd ----

def cmd_remind(track: int) -> tuple[str, str]:
    """Nhắc uống thuốc: phát track + nháy LED."""
    return "Event", f"remind={int(track)}"


def cmd_say(track: int) -> tuple[str, str]:
    """Chỉ phát 1 câu, không nháy LED."""
    return "Event", f"say={int(track)}"


def cmd_stop() -> tuple[str, str]:
    """Dừng nhắc."""
    return "Event", "stop"


def cmd_volume(value: int) -> tuple[str, str]:
    """Đặt âm lượng 0–100 và lưu vào Mem1 để giữ sau khi mất điện."""
    v = max(0, min(100, int(value)))
    return "Backlog", f"MP3Volume {v}; Mem1 {v}"


def cmd_query_volume() -> tuple[str, str]:
    """Hỏi âm lượng đã lưu (Mem1); hộp trả về stat/<topic>/RESULT = {"Mem1":"70"}."""
    return "Mem1", ""


def cmd_status_fw() -> tuple[str, str]:
    """Hỏi phiên bản firmware (trả lời ở stat/<topic>/STATUS2)."""
    return "Status", "2"


def cmd_upgrade(url: str) -> tuple[str, str]:
    """OTA firmware."""
    return "Backlog", f"OtaUrl {url}; Upgrade 1"


def cmd_fetch_script(url: str) -> tuple[str, str]:
    """Tải schedule.be về bộ nhớ hộp rồi nạp lại ngay (không khởi động lại)."""
    return "Backlog", f'Br tasmota.urlfetch("{url}", "/schedule.be"); Br load("/schedule.be")'