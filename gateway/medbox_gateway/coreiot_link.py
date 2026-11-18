"""Đồng bộ 2 chiều với CoreIOT qua Gateway MQTT API (T15).

Topic và payload: docs/mqtt-topics.md, mục 2.
"""

from __future__ import annotations

from collections.abc import Callable

# (device_name, request_id, method, params)
OnRpc = Callable[[str, int, str, dict], None]
# (device_name, attributes)
OnAttr = Callable[[str, dict], None]


class CoreIotLink:
    """Client MQTT tới CoreIOT; username = access token của Gateway device."""

    def __init__(self, cfg: dict, store, on_rpc: OnRpc, on_attr: OnAttr) -> None:
        self.cfg = cfg
        self.store = store
        self.on_rpc = on_rpc
        self.on_attr = on_attr

    @property
    def connected(self) -> bool:
        """True khi đang kết nối CoreIOT (fallback.py và ota.py dùng)."""
        raise NotImplementedError

    def start(self) -> None:
        """Kết nối, subscribe v1/gateway/rpc và v1/gateway/attributes, chạy loop nền.

        Mỗi lần on_connect: gọi flush_outbox() để gửi bù dữ liệu lúc mất mạng.
        """
        raise NotImplementedError

    def connect_device(self, name: str, device_type: str) -> None:
        """Publish v1/gateway/connect – báo thiết bị con online (CoreIOT tự tạo nếu chưa có)."""
        raise NotImplementedError

    def disconnect_device(self, name: str) -> None:
        """Publish v1/gateway/disconnect – khi nhận LWT Offline."""
        raise NotImplementedError

    def send_telemetry(self, name: str, values: dict, ts: int | None = None) -> None:
        """Publish v1/gateway/telemetry kèm ts (ms).

        Mất kết nối -> ghi vào store.outbox để gửi bù, giữ nguyên ts gốc.
        """
        raise NotImplementedError

    def send_attributes(self, name: str, attrs: dict) -> None:
        """Publish client attributes qua v1/gateway/attributes."""
        raise NotImplementedError

    def request_shared(self, name: str, keys: list[str]) -> None:
        """Xin shared attributes (schedule, windowMin...) khi Gateway khởi động."""
        raise NotImplementedError

    def reply_rpc(self, name: str, request_id: int, data: dict) -> None:
        """Trả lời RPC 2 chiều qua v1/gateway/rpc."""
        raise NotImplementedError

    def flush_outbox(self) -> None:
        """Gửi lại toàn bộ bản ghi trong outbox theo thứ tự thời gian, xoá khi gửi thành công."""
        raise NotImplementedError

    def _on_message(self, client, userdata, msg) -> None:
        """Phân loại tin: rpc -> self.on_rpc; attributes / attributes/response -> self.on_attr."""
        raise NotImplementedError
