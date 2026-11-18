"""Lịch dự phòng trên Gateway khi mất kết nối CoreIOT.

Có thể cắt nếu thiếu thời gian: hộp đã có lịch dự phòng riêng (schedule.be).
"""

from __future__ import annotations


class Fallback:
    def __init__(self, bus, link, store) -> None:
        self.bus = bus
        self.link = link
        self.store = store

    def load_schedule(self, device_name: str, schedule: list[dict]) -> None:
        """Nạp lại lịch từ shared attribute 'schedule'.

        Xoá job cũ, tạo job mới bằng APScheduler.
        """
        raise NotImplementedError

    def start(self) -> None:
        """Bật scheduler nền."""
        raise NotImplementedError

    def _on_dose_time(self, device_name: str, track: int) -> None:
        """Đến giờ: nếu link.connected đã False quá 2 phút thì tự gửi Event remind và ghi event."""
        raise NotImplementedError
