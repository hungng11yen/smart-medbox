"""Test đặc tả cho tasmota_adapter.

Các test đang đánh dấu xfail vì hàm chưa hiện thực. Hiện thực xong hàm nào
thì XOÁ dòng @pending của test đó – test phải chuyển sang PASS.
"""

import pytest

from medbox_gateway import tasmota_adapter as ta

pending = pytest.mark.xfail(raises=NotImplementedError, reason="chưa hiện thực", strict=True)


@pending
def test_split_topic():
    assert ta.split_topic("tele/medbox01/SENSOR") == ("medbox01", "SENSOR")
    assert ta.split_topic("medbox/medbox01/lid") == ("medbox01", "lid")
    assert ta.split_topic("random/topic") is None


@pending
def test_parse_sensor_dht20():
    payload = '{"Time":"2026-11-12T07:00:05","AHT2X":{"Temperature":27.4,"Humidity":61.2}}'
    assert ta.parse("SENSOR", payload) == {"temperature": 27.4, "humidity": 61.2}


@pending
def test_parse_lid_and_lwt():
    assert ta.parse("lid", '{"lid":1}') == {"lid": 1}
    assert ta.parse("LWT", "Online") == {"online": True}
    assert ta.parse("LWT", "Offline") == {"online": False}


@pending
def test_parse_bad_payload_returns_empty():
    assert ta.parse("SENSOR", "not json") == {}


@pending
def test_commands():
    assert ta.cmd_remind(1) == ("Event", "remind=1")
    assert ta.cmd_say(5) == ("Event", "say=5")
    assert ta.cmd_stop() == ("Event", "stop")
    assert ta.cmd_volume(80) == ("Backlog", "MP3Volume 80; Mem1 80")
