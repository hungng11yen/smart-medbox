"""Lưu trữ SQLite: lịch sử cho UI local và hàng đợi gửi bù (T15).

Bảng:
- telemetry(ts, device, key, value)       – biểu đồ local
- events(ts, device, type, data)          – lid_open, remind, local_remind, dose_*, ota
- outbox(id, topic, payload, ts)          – tin chưa gửi được lên CoreIOT
"""

from __future__ import annotations


class Store:
    def __init__(self, db_path: str) -> None:
        self.db_path = db_path

    def init_schema(self) -> None:
        """Tạo 3 bảng và index (device, key, ts) nếu chưa có."""
        raise NotImplementedError

    def save_telemetry(self, device: str, values: dict, ts: int) -> None:
        """Ghi mỗi khoá trong values thành 1 dòng telemetry."""
        raise NotImplementedError

    def save_event(self, device: str, event_type: str, data: dict, ts: int) -> None:
        """Ghi 1 sự kiện (data lưu dạng JSON)."""
        raise NotImplementedError

    def enqueue(self, topic: str, payload: str, ts: int) -> None:
        """Thêm 1 tin vào outbox."""
        raise NotImplementedError

    def dequeue_batch(self, n: int = 100) -> list[tuple[int, str, str]]:
        """Lấy tối đa n tin cũ nhất trong outbox: (id, topic, payload)."""
        raise NotImplementedError

    def ack(self, ids: list[int]) -> None:
        """Xoá các tin đã gửi thành công khỏi outbox."""
        raise NotImplementedError

    def history(self, device: str, days: int = 7) -> dict:
        """Trả {'events': [...], 'temperature': [...]} cho /api/history."""
        raise NotImplementedError

    def cleanup(self, telemetry_days: int, events_days: int) -> None:
        """Xoá dữ liệu cũ; chạy hằng ngày lúc 03:00."""
        raise NotImplementedError
