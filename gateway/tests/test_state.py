from datetime import datetime

from medbox_gateway.state import DoseTracker, parse_schedule

SCHED = parse_schedule('[{"slot":"morning","time":"7:00","track":1},{"slot":"evening","time":"19:00","track":3}]')


def at(h, m):
    return datetime(2026, 12, 5, h, m)


def status(tr, now):
    return {s["slot"]: s["status"] for s in tr.slots(SCHED, 30, now)}


def test_parse_schedule_normalises_time():
    assert SCHED[0]["time"] == "07:00"


def test_upcoming_pending_missed():
    tr = DoseTracker()
    tr._day = at(0, 0).date()
    assert status(tr, at(6, 0))["morning"] == "upcoming"
    assert status(tr, at(7, 5))["morning"] == "pending"
    assert status(tr, at(7, 31))["morning"] == "missed"


def test_taken_late_and_late_after_missed():
    tr = DoseTracker()
    tr._day = at(0, 0).date()
    tr.opens = [at(7, 4)]
    assert status(tr, at(8, 0))["morning"] == "taken"
    tr.opens = [at(7, 20)]
    assert status(tr, at(8, 0))["morning"] == "late"
    tr.opens = [at(8, 0)]          # sau cửa sổ 30' nhưng trong 90'
    assert status(tr, at(9, 0))["morning"] == "late"
    tr.opens = [at(6, 50)]         # mở trước giờ không tính
    assert status(tr, at(8, 0))["morning"] == "missed"


def test_next_dose_rolls_to_tomorrow():
    nd = DoseTracker.next_dose(SCHED, at(20, 0))
    assert nd["slot"] == "morning" and nd["inMin"] == 11 * 60
