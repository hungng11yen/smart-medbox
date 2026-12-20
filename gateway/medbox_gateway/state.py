"""Trạng thái hiện tại của từng hộp thuốc (dùng cho giao diện local) và theo dõi liều trong ngày.

DoseTracker tính trạng thái 3 liều hôm nay ngay tại Gateway, để giao diện local vẫn đúng khi mất Internet.
Kết quả chính thức (doseEvent, cảnh báo) vẫn do RuleChain trên CoreIOT quyết định.
"""

from __future__ import annotations

import hashlib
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


MAX_SLOTS = 6


def _parse_time(value) -> str:
    text = str(value).strip()
    parts = text.split(":")
    if len(parts) != 2 or not all(p.strip().isdigit() for p in parts):
        raise ValueError(f"giờ '{text}' không đúng dạng HH:MM")
    hh, mm = int(parts[0]), int(parts[1])
    if not (0 <= hh <= 23 and 0 <= mm <= 59):
        raise ValueError(f"giờ '{text}' ngoài khoảng 00:00–23:59")
    return f"{hh:02d}:{mm:02d}"


def parse_schedule(value) -> list[dict]:
    """Kiểm tra và chuẩn hoá lịch (CoreIOT có thể gửi list hoặc chuỗi JSON).

    Lịch rỗng hoặc sai dạng -> ValueError. Không bao giờ trả về list rỗng: một lịch rỗng
    đẩy xuống hộp sẽ làm hộp ngừng nhắc hoàn toàn.
    """
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError as exc:
            raise ValueError("schedule không phải JSON hợp lệ") from exc
    if not isinstance(value, list) or not value:
        raise ValueError("schedule phải là danh sách có ít nhất 1 liều")
    if len(value) > MAX_SLOTS:
        raise ValueError(f"schedule tối đa {MAX_SLOTS} liều")
    out, slots, times = [], set(), set()
    for s in value:
        if not isinstance(s, dict) or "slot" not in s or "time" not in s:
            raise ValueError("mỗi liều cần có 'slot' và 'time'")
        slot = str(s["slot"]).strip()
        if not slot:
            raise ValueError("'slot' không được để trống")
        time_ = _parse_time(s["time"])
        try:
            track = int(s.get("track", 1))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"track của '{slot}' phải là số") from exc
        if not 1 <= track <= 255:
            raise ValueError(f"track của '{slot}' phải trong 1–255")
        if slot in slots or time_ in times:
            raise ValueError(f"trùng liều '{slot}' hoặc giờ {time_}")
        slots.add(slot)
        times.add(time_)
        out.append({"slot": slot, "time": time_, "track": track})
    return sorted(out, key=lambda s: s["time"])


def schedule_version(schedule: list[dict]) -> str:
    """Phiên bản lịch suy ra từ nội dung: cùng lịch -> cùng phiên bản, đổi lịch -> phiên bản mới.

    Ví dụ '0700-1200-1900-3f2a'. Nhờ vậy Gateway biết hộp đang chạy đúng lịch hay chưa.
    """
    norm = parse_schedule(schedule)
    digest = hashlib.sha1(json.dumps(norm, sort_keys=True).encode("utf-8")).hexdigest()[:4]
    return "-".join(s["time"].replace(":", "") for s in norm) + "-" + digest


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


def _positive_int(value, default: int) -> int:
    try:
        v = int(float(value))
    except (TypeError, ValueError):
        return default
    return v if v > 0 else default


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
    volume: int | None = None            # âm lượng loa hộp đang dùng (0–100), lấy từ phản hồi của hộp
    fw_version: str | None = None
    schedule_ver: str | None = None      # phiên bản lịch hộp đang chạy (hộp tự báo)
    fw_build: str | None = None          # BuildDateTime của firmware, để nhận ra OTA thành công
    last_seen: float | None = None
    shared: dict = field(default_factory=lambda: {"schedule": DEFAULT_SCHEDULE, "windowMin": 30,
                                                  "remindEveryMin": 10, "tempMax": 30, "humMax": 75})
    dose: DoseTracker = field(default_factory=DoseTracker)
    schedule_known: bool = False         # đã có lịch thật (từ CoreIOT, Web UI hoặc lưu từ lần chạy trước)
    pending_schedule: list | None = None  # lịch sửa trên Web UI, chờ CoreIOT xác nhận
    last_push: tuple[str, float] | None = None  # (phiên bản, thời điểm) lần đẩy lịch gần nhất

    @property
    def schedule(self) -> list[dict]:
        try:
            return parse_schedule(self.shared.get("schedule")) or DEFAULT_SCHEDULE
        except (ValueError, KeyError, TypeError):
            return DEFAULT_SCHEDULE

    @property
    def window_min(self) -> int:
        return _positive_int(self.shared.get("windowMin"), 30)


    def snapshot(self, cloud_connected: bool) -> dict:
        sched = self.schedule
        return {
            "device": self.name, "online": self.online, "lid": self.lid,
            "temperature": self.temperature, "humidity": self.humidity, "rssi": self.rssi,
            "volume": self.volume,
            "tempMax": self.shared.get("tempMax"), "humMax": self.shared.get("humMax"),
            "fwVersion": self.fw_version, "scheduleVer": self.schedule_ver,
            "cloud": cloud_connected, "lastSeen": self.last_seen,
            "today": self.dose.slots(sched, self.window_min), "nextDose": DoseTracker.next_dose(sched),
            "schedulePending": self.pending_schedule is not None,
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