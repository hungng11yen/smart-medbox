"""Test luồng chính của Gateway với bus/CoreIOT giả (không cần mạng, không cần Mosquitto).

Dùng file mẫu thật firmware/berry/schedule.be.tpl để bắt lỗi lệch giữa Gateway và script của hộp.
"""

import time
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from medbox_gateway import main as gw_main
from medbox_gateway.config import Config, Device
from medbox_gateway.main import Gateway
from medbox_gateway.ota import Ota
from medbox_gateway.state import parse_schedule, schedule_version
from medbox_gateway.webui import Broadcaster, create_app

TEMPLATE = Path(__file__).resolve().parents[2] / "firmware" / "berry" / "schedule.be.tpl"
NEW = [{"slot": "morning", "time": "06:30", "track": 1}, {"slot": "noon", "time": "11:45", "track": 2},
       {"slot": "evening", "time": "18:15", "track": 3}]


class FakeBus:
    def __init__(self):
        self.sent = []

    def send(self, topic, command):
        self.sent.append((topic, *command))

    def fetches(self):
        return [s for s in self.sent if s[1] == "Backlog" and "urlfetch" in s[2]]


class FakeLink:
    def __init__(self):
        self.connected = True
        self.offline = 0.0
        self.telemetry = []
        self.attributes = []

    def offline_seconds(self):
        return 0.0 if self.connected else self.offline

    def send_telemetry(self, name, values, ts=None):
        self.telemetry.append((name, values))

    def send_attributes(self, name, attrs):
        self.attributes.append((name, attrs))

    def connect_device(self, *a):
        pass

    def request_shared(self, *a):
        pass


def make_gateway(tmp_path):
    cfg = Config(local_mqtt={}, coreiot={"token": "t"}, http={"public_ip": "10.0.0.5", "fw_port": 8000},
                 storage={"db_path": str(tmp_path / "g.db")}, devices=[Device("MedBox-01", "medbox01")],
                 paths={"fw_dir": str(tmp_path / "fw"), "schedule_template": str(TEMPLATE)})
    gw = Gateway(cfg)
    bus, link = FakeBus(), FakeLink()
    for obj in (gw, gw.ota, gw.router, gw.fallback):
        obj.bus = bus
    for obj in (gw, gw.ota, gw.fallback):
        obj.link = link
    dev = gw.state.by_name("MedBox-01")
    return gw, dev, bus, link


def dose_jobs(gw):
    return sorted(j.id for j in gw.fallback.scheduler.get_jobs() if j.id.startswith("dose:"))


# ---------- kiểm tra lịch ----------

@pytest.mark.parametrize("bad", [[], "[]", {}, "", "không phải json", [{"slot": "m", "time": ""}],
                                 [{"slot": "m", "time": "25:00"}], [{"time": "07:00"}],
                                 [{"slot": "a", "time": "07:00"}, {"slot": "a", "time": "08:00"}],
                                 [{"slot": "a", "time": "07:00", "track": 0}]])
def test_parse_schedule_rejects_bad_input(bad):
    with pytest.raises(ValueError):
        parse_schedule(bad)


def test_schedule_version_is_stable_and_changes_with_content():
    v1 = schedule_version(NEW)
    assert v1 == schedule_version(list(reversed(NEW)))   # thứ tự không ảnh hưởng
    assert v1.startswith("0630-1145-1815-")
    changed = [dict(NEW[0], track=4), *NEW[1:]]
    assert schedule_version(changed) != v1                # đổi track cũng là lịch mới


def test_empty_schedule_cannot_become_a_script(tmp_path):
    ota = Ota.__new__(Ota)
    ota.template = TEMPLATE
    with pytest.raises(ValueError):
        ota.build_schedule_script([], "x")
    script = ota.build_schedule_script(NEW, "v1")
    assert 'var SCHED_VER = "v1"' in script and '"h": 6, "m": 30' in script
    assert "{{ROWS}}" not in script.split("var SCHED_VER")[1]


# ---------- lịch từ CoreIOT ----------

def test_invalid_schedule_from_cloud_keeps_everything(tmp_path):
    gw, dev, bus, link = make_gateway(tmp_path)
    dev.online = True
    gw.on_attr("MedBox-01", {"schedule": NEW}, "update")
    jobs_before, sent_before = dose_jobs(gw), len(bus.sent)
    for bad in ([], {}, "", [{"slot": "x", "time": ""}]):
        gw.on_attr("MedBox-01", {"schedule": bad, "windowMin": 25}, "update")
    assert dose_jobs(gw) == jobs_before            # lịch dự phòng không bị xoá
    assert len(bus.sent) == sent_before            # không đẩy lịch rỗng xuống hộp
    assert dev.schedule == parse_schedule(NEW)
    assert dev.shared["windowMin"] == 25           # khoá hợp lệ khác vẫn nhận
    assert gw.store.events_since("MedBox-01", 0, ("schedule_rejected",))


def test_valid_schedule_is_pushed_and_remembered(tmp_path):
    gw, dev, bus, link = make_gateway(tmp_path)
    dev.online = True
    gw.on_attr("MedBox-01", {"schedule": '[{"slot":"morning","time":"6:30","track":1}]'}, "response")
    assert len(bus.fetches()) == 1
    assert "schedule-medbox01.be" in bus.fetches()[0][2]
    assert dose_jobs(gw) == ["dose:MedBox-01:morning"]
    gw.on_attr("MedBox-01", {"schedule": [{"slot": "morning", "time": "06:30", "track": 1}]}, "update")
    assert len(bus.fetches()) == 1                 # cùng lịch: không đẩy lại
    gw.store.close()
    gw2, dev2, _, _ = make_gateway(tmp_path)        # khởi động lại (mất mạng): vẫn nhớ lịch
    assert dev2.schedule_known and dev2.schedule[0]["time"] == "06:30"


def test_schedule_changed_while_box_offline_is_pushed_when_box_returns(tmp_path, monkeypatch):
    gw, dev, bus, link = make_gateway(tmp_path)
    dev.online = False
    gw.on_attr("MedBox-01", {"schedule": NEW}, "update")
    assert bus.fetches() == []
    # Hộp bật lại và báo đang chạy lịch cũ -> Gateway đẩy ngay
    gw.on_device_data("medbox01", "LWT", {"online": True})
    gw.on_device_data("medbox01", "attr", {"scheduleVer": "0700-1200-1900-abcd"})
    assert len(bus.fetches()) == 1
    # Hộp nạp xong, báo đúng phiên bản -> không đẩy nữa
    gw.on_device_data("medbox01", "attr", {"scheduleVer": schedule_version(NEW)})
    assert len(bus.fetches()) == 1


def test_box_silent_after_reconnect_gets_schedule(tmp_path, monkeypatch):
    monkeypatch.setattr(gw_main, "ONLINE_CHECK_S", 0.05)
    gw, dev, bus, link = make_gateway(tmp_path)
    gw.on_attr("MedBox-01", {"schedule": NEW}, "update")
    gw.on_device_data("medbox01", "LWT", {"online": True})
    time.sleep(0.3)
    assert len(bus.fetches()) == 1


def test_unknown_schedule_is_not_forced_on_box(tmp_path, monkeypatch):
    monkeypatch.setattr(gw_main, "ONLINE_CHECK_S", 0.05)
    gw, dev, bus, link = make_gateway(tmp_path)      # chưa từng nhận lịch từ CoreIOT
    gw.on_device_data("medbox01", "LWT", {"online": True})
    gw.on_device_data("medbox01", "attr", {"scheduleVer": "lich-rieng-cua-hop"})
    time.sleep(0.3)
    assert bus.fetches() == []                       # không ghi đè lịch của hộp bằng lịch mặc định


# ---------- lịch sửa trên Web UI ----------

def test_local_schedule_flow(tmp_path):
    gw, dev, bus, link = make_gateway(tmp_path)
    dev.online = True
    old = [{"slot": "morning", "time": "07:00", "track": 1}]
    gw.on_attr("MedBox-01", {"schedule": old}, "update")
    res = gw.set_local_schedule(dev, NEW)
    assert res["success"] and res["ver"] == schedule_version(NEW)
    assert ("MedBox-01", {"scheduleRequest": parse_schedule(NEW)}) in link.attributes
    assert dev.snapshot(True)["schedulePending"] is True
    fetches = len(bus.fetches())
    # Kết nối lại CoreIOT, CoreIOT vẫn trả lịch cũ: giữ lịch vừa sửa
    gw.on_attr("MedBox-01", {"schedule": old}, "response")
    assert dev.schedule == parse_schedule(NEW) and len(bus.fetches()) == fetches
    # RuleChain chép scheduleRequest sang schedule -> CoreIOT đẩy về đúng lịch: hết chờ
    gw.on_attr("MedBox-01", {"schedule": NEW}, "update")
    assert dev.pending_schedule is None and len(bus.fetches()) == fetches


def test_dashboard_change_wins_over_local(tmp_path):
    gw, dev, bus, link = make_gateway(tmp_path)
    dev.online = True
    gw.set_local_schedule(dev, NEW)
    dash = [{"slot": "morning", "time": "08:00", "track": 1}]
    gw.on_attr("MedBox-01", {"schedule": dash}, "update")
    assert dev.pending_schedule is None and dev.schedule == parse_schedule(dash)


def test_local_schedule_api(tmp_path):
    gw, dev, bus, link = make_gateway(tmp_path)
    app = create_app(gw.state, gw.router, gw.store, Broadcaster(), lambda: True, set_schedule=gw.set_local_schedule)
    c = app.test_client()
    r = c.post("/api/schedule", json={"schedule": [{"slot": "morning", "time": "", "track": 1}]})
    assert r.status_code == 400 and r.get_json()["success"] is False
    r = c.post("/api/schedule", json={"schedule": NEW})
    assert r.status_code == 200 and r.get_json()["boxOnline"] is False
    assert c.get("/api/history?device=Khong-co").status_code == 404
    assert c.post("/api/cmd/test?device=Khong-co").status_code == 404


# ---------- sự kiện, OTA ----------

def test_box_events_reach_coreiot(tmp_path):
    gw, dev, bus, link = make_gateway(tmp_path)
    gw.on_device_data("medbox01", "event", {"event": {"type": "taken"}})
    gw.on_device_data("medbox01", "event", {"event": {"type": "local_remind", "track": 1}})
    assert ("MedBox-01", {"boxEvent": {"type": "taken"}}) in link.telemetry
    assert ("MedBox-01", {"boxEvent": {"type": "local_remind", "track": 1}, "localRemind": 1}) in link.telemetry


def test_ota_state_is_telemetry(tmp_path):
    gw, dev, bus, link = make_gateway(tmp_path)
    gw.ota.report(dev, "UPDATED", current_fw_version="14.4.0", fw_error=None)
    assert link.telemetry[-1] == ("MedBox-01", {"fw_state": "UPDATED", "current_fw_version": "14.4.0"})
    assert link.attributes == []
    gw.on_device_data("medbox01", "STATUS2", {"fwVersion": "14.3.0", "fwBuild": "2026-12-01T10:00:00"})
    assert dev.fw_build == "2026-12-01T10:00:00"
    assert ("MedBox-01", {"fwVersion": "14.3.0"}) in link.attributes


def test_is_new_firmware():
    new = Ota.is_new_firmware
    assert new("14.4.0", None, "14.4.0", "14.3.0", None)              # đúng phiên bản đích
    assert new("14.3.0", "B2", "medbox-v2", "14.3.0", "B1")            # build lại, cùng số phiên bản
    assert not new("14.3.0", "B1", "medbox-v2", "14.3.0", "B1")        # hộp chưa đổi gì
    assert not new("14.3.0", None, "14.4.0", None, None)               # không biết bản cũ: không đoán
    assert not new(None, None, "14.4.0", "14.3.0", "B1")


# ---------- lịch dự phòng của Gateway ----------

def test_fallback_reminds_once_when_cloud_down(tmp_path):
    gw, dev, bus, link = make_gateway(tmp_path)
    t = (datetime.now() - timedelta(minutes=2)).replace(second=0, microsecond=0)
    if t.date() != datetime.now().date():
        pytest.skip("sát nửa đêm")
    sched = [{"slot": "morning", "time": t.strftime("%H:%M"), "track": 1}]
    gw.on_attr("MedBox-01", {"schedule": sched, "windowMin": 30}, "update")
    dev.online = True
    bus.sent.clear()
    link.connected, link.offline = True, 0
    gw.fallback._on_dose_time("MedBox-01", 1, "morning")
    assert bus.sent == []                                   # CoreIOT còn: RuleChain lo
    link.connected, link.offline = False, 300
    gw.fallback._on_dose_time("MedBox-01", 1, "morning")
    assert bus.sent == [("medbox01", "Event", "remind=1")]  # mất CoreIOT > 2 phút: Gateway nhắc
    dev.dose.add_open(datetime.now())                       # đã mở nắp
    gw.fallback._on_dose_time("MedBox-01", 1, "morning")
    assert len(bus.sent) == 1                               # không nhắc thừa
