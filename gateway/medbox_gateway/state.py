"""Trạng thái hiện tại của từng hộp thuốc (dùng cho giao diện local) và theo dõi liều trong ngày.

DoseTracker tính trạng thái 3 liều hôm nay ngay tại Gateway, để giao diện local vẫn đúng khi mất Internet.
Kết quả chính thức (doseEvent, cảnh báo) vẫn do RuleChain trên CoreIOT quyết định.
"""

from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

DEFAULT_SCHEDULE = [
    {"slot": "morning", "time": "07:00", "track": 1},
    {"slot": "noon", "time": "12:00", "track": 2},
    {"slot": "evening", "time": "19:00", "track": 3},
]
SLOT_LABEL = {"morning": "Sáng", "noon": "Trưa", "evening": "Tối"}


def parse_schedule(value) -> list[dict]:
    """Nhận schedule dạng list hoặc chuỗi JSON (CoreIOT có thể gửi cả 2 kiểu)."""
    if isinstance(value, str):
        value = json.loads(value)
    out = []
    for s in value or []:
        hh, mm = str(s["time"]).split(":")
        out.append({"slot": str(s["slot"]), "time": f"{int(hh):02d}:{int(mm):02d}", "track": int(s.get("track", 1))})
    return sorted(out, key=lambda s: s["time"])


class DoseTracker:
    """Trạng thái liều hôm nay từ lịch + các lần mở nắp.

    upcoming: chưa đến giờ · pending: đang trong cửa sổ, chưa mở · taken: mở đúng giờ (trễ ≤ 10')
    late: mở muộn (trễ > 10', hoặc sau khi đã bỏ lỡ nhưng ≤ 90') · missed: quá cửa sổ chưa mở
    """

    LATE_AFTER_MIN = 10
    LATE_LIMIT_MIN = 90

    def __init__(self):
        self.opens: list[datetime] = []
        self._day = date.today()

    def add_open(self, when: datetime) -> None:
        self._roll()
        self.opens.append(when)

    def _roll(self, now: datetime | None = None) -> None:
        today = (now or datetime.now()).date()
        if today != self._day:
            self._day = today
            self.opens = [t for t in self.opens if t.date() == today]

    def slots(self, schedule: list[dict], window_min: int, now: datetime | None = None) -> list[dict]:
        now = now or datetime.now()
        self._roll(now)
        out = []
        for s in schedule:
            hh, mm = map(int, s["time"].split(":"))
            t = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
            first = next((o for o in sorted(self.opens) if t <= o <= t + timedelta(minutes=self.LATE_LIMIT_MIN)), None)
            delay = None
            if first and first < t + timedelta(minutes=window_min):
                delay = int((first - t).total_seconds() // 60)
                status = "taken" if delay <= self.LATE_AFTER_MIN else "late"
            elif first:
                delay = int((first - t).total_seconds() // 60)
                status = "late"
            elif now >= t + timedelta(minutes=window_min):
                status = "missed"
            elif now >= t:
                status = "pending"
            else:
                status = "upcoming"
            out.append({"slot": s["slot"], "label": SLOT_LABEL.get(s["slot"], s["slot"]),
                        "time": s["time"], "status": status, "delayMin": delay})
        return out

    @staticmethod
    def next_dose(schedule: list[dict], now: datetime | None = None) -> dict | None:
        now = now or datetime.now()
        for day_offset in (0, 1):
            for s in schedule:
                hh, mm = map(int, s["time"].split(":"))
                t = (now + timedelta(days=day_offset)).replace(hour=hh, minute=mm, second=0, microsecond=0)
                if t > now:
                    return {"slot": s["slot"], "label": SLOT_LABEL.get(s["slot"], s["slot"]),
                            "time": s["time"], "at": t.isoformat(timespec="seconds"),
                            "inMin": int((t - now).total_seconds() // 60)}
        return None


@dataclass
class DeviceState:
    name: str
    topic: str
    type: str = "medbox"
    online: bool = False
    lid: int | None = None
    temperature: float | None = None
    humidity: float | None = None
    rssi: int | None = None
    fw_version: str | None = None
    schedule_ver: str | None = None
    last_seen: float | None = None
    shared: dict = field(default_factory=lambda: {"schedule": DEFAULT_SCHEDULE, "windowMin": 30,
                                                  "remindEveryMin": 10, "tempMax": 30, "humMax": 75})
    dose: DoseTracker = field(default_factory=DoseTracker)

    @property
    def schedule(self) -> list[dict]:
        try:
            return parse_schedule(self.shared.get("schedule")) or DEFAULT_SCHEDULE
        except (ValueError, KeyError, TypeError):
            return DEFAULT_SCHEDULE

    @property
    def window_min(self) -> int:
        try:
            return int(self.shared.get("windowMin", 30))
        except (TypeError, ValueError):
            return 30

    def snapshot(self, cloud_connected: bool) -> dict:
        sched = self.schedule
        return {
            "device": self.name, "online": self.online, "lid": self.lid,
            "temperature": self.temperature, "humidity": self.humidity, "rssi": self.rssi,
            "tempMax": self.shared.get("tempMax"), "humMax": self.shared.get("humMax"),
            "fwVersion": self.fw_version, "scheduleVer": self.schedule_ver,
            "cloud": cloud_connected, "lastSeen": self.last_seen,
            "today": self.dose.slots(sched, self.window_min), "nextDose": DoseTracker.next_dose(sched),
        }


class StateStore:
    """Tra cứu thiết bị theo topic Tasmota hoặc theo tên CoreIOT; an toàn đa luồng."""

    def __init__(self, devices):
        self.lock = threading.RLock()
        self._by_topic = {d.topic: DeviceState(d.name, d.topic, d.type) for d in devices}
        self._by_name = {s.name: s for s in self._by_topic.values()}

    def by_topic(self, topic: str) -> DeviceState | None:
        return self._by_topic.get(topic)

    def by_name(self, name: str) -> DeviceState | None:
        return self._by_name.get(name)

    def all(self) -> list[DeviceState]:
        return list(self._by_topic.values())

    def touch(self, dev: DeviceState) -> None:
        dev.last_seen = time.time()
