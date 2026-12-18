"""Lịch dự phòng trên Gateway: đến giờ mà CoreIOT đã mất kết nối > 2 phút thì Gateway tự ra lệnh nhắc.

Hộp còn lịch dự phòng riêng (schedule.be) cho trường hợp tắt luôn cả PC.
"""

from __future__ import annotations

import logging
from zoneinfo import ZoneInfo

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from medbox_gateway import tasmota_adapter as ta
from medbox_gateway.state import parse_schedule

log = logging.getLogger(__name__)

OFFLINE_GRACE_S = 120


class Fallback:
    def __init__(self, bus, link, state, store, timezone: str = "Asia/Ho_Chi_Minh") -> None:
        self.bus, self.link, self.state, self.store = bus, link, state, store
        # Đặt múi giờ cố định, không phụ thuộc cách máy khai báo múi giờ
        self.scheduler = BackgroundScheduler(timezone=ZoneInfo(timezone))

    def start(self) -> None:
        self.scheduler.start()
        self.scheduler.add_job(self.store.cleanup, CronTrigger(hour=3, minute=0), id="cleanup", replace_existing=True)
        for dev in self.state.all():
            self.load_schedule(dev.name, dev.schedule)

    def load_schedule(self, device_name: str, schedule) -> bool:
        """Đặt lại các mốc kiểm tra (giờ hẹn + 2 phút).

        Kiểm tra lịch TRƯỚC rồi mới xoá lịch cũ: lịch rỗng/sai dạng -> giữ nguyên lịch cũ, trả về False.
        """
        try:
            slots = parse_schedule(schedule)
        except ValueError as exc:
            log.warning("Giữ lịch dự phòng cũ của %s, lịch mới không hợp lệ: %s", device_name, exc)
            return False
        for job in self.scheduler.get_jobs():
            if job.id.startswith(f"dose:{device_name}:"):
                job.remove()
        for s in slots:
            hh, mm = map(int, s["time"].split(":"))
            total = hh * 60 + mm + 2           # kiểm tra lúc giờ hẹn + 2 phút
            h, m = (total // 60) % 24, total % 60
            self.scheduler.add_job(self._on_dose_time, CronTrigger(hour=h, minute=m),
                                   id=f"dose:{device_name}:{s['slot']}", replace_existing=True,
                                   args=[device_name, s["track"], s["slot"]])
        log.info("Lịch dự phòng %s: %s", device_name, [s["time"] for s in slots])
        return True

    def _on_dose_time(self, device_name: str, track: int, slot: str) -> None:
        dev = self.state.by_name(device_name)
        if dev is None or not dev.online:
            return
        if self.link.connected or self.link.offline_seconds() < OFFLINE_GRACE_S:
            return  # CoreIOT vẫn hoạt động, RuleChain lo việc nhắc
        # Đã mở nắp từ lúc T (DoseTracker dùng giờ máy; selfcheck S04 kiểm tra giờ máy = giờ Việt Nam)
        status = next((s["status"] for s in dev.dose.slots(dev.schedule, dev.window_min) if s["slot"] == slot), None)
        if status in ("taken", "late"):
            log.info("Liều %s của %s đã mở nắp, Gateway không cần nhắc", slot, device_name)
            return
        log.warning("CoreIOT mất kết nối, Gateway tự nhắc %s (%s)", device_name, slot)
        self.bus.send(dev.topic, ta.cmd_remind(track))
        self.store.save_event(dev.name, "gateway_remind", {"slot": slot, "track": track})
