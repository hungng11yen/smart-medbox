"""Chuyển RPC từ CoreIOT thành lệnh cho hộp thuốc (T08, T15).

Bảng method: docs/mqtt-topics.md, mục 3.
"""

from __future__ import annotations

SUPPORTED_METHODS = (
    "remind",
    "say",
    "stop",
    "setVolume",
    "testSpeaker",
    "fwUpdate",
    "reloadSchedule",
    "getStatus",
)


class RpcRouter:
    def __init__(self, cfg, bus, link, state, ota) -> None:
        self.cfg = cfg
        self.bus = bus
        self.link = link
        self.state = state
        self.ota = ota

    def route_rpc(self, device_name: str, request_id: int, method: str, params: dict) -> None:
        """Xử lý 1 RPC và luôn trả lời CoreIOT bằng link.reply_rpc.

        - method không có trong SUPPORTED_METHODS -> {'success': False, 'error': 'unknown method'}
        - thiết bị đang offline                    -> {'success': False, 'error': 'device offline'}
        - fwUpdate / reloadSchedule                -> chuyển cho ota.py
        - còn lại                                  -> lệnh từ tasmota_adapter, gửi bằng bus.send_cmd
        """
        raise NotImplementedError
