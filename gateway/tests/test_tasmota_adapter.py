from medbox_gateway import tasmota_adapter as ta


def test_split_topic():
    assert ta.split_topic("tele/medbox01/SENSOR") == ("medbox01", "SENSOR")
    assert ta.split_topic("medbox/medbox01/lid") == ("medbox01", "lid")
    assert ta.split_topic("stat/medbox01/STATUS2") == ("medbox01", "STATUS2")
    assert ta.split_topic("random/topic") is None
    assert ta.split_topic("tele/medbox01/UNKNOWN") is None


def test_parse_sensor_dht20():
    payload = '{"Time":"2026-11-12T07:00:05","AHT2X":{"Temperature":27.44,"Humidity":61.2},"TempUnit":"C"}'
    assert ta.parse("SENSOR", payload) == {"temperature": 27.4, "humidity": 61.2}


def test_parse_lid_lwt_state_status():
    assert ta.parse("lid", b'{"lid":1}') == {"lid": 1}
    assert ta.parse("LWT", b"Online") == {"online": True}
    assert ta.parse("LWT", "Offline") == {"online": False}
    assert ta.parse("STATE", '{"Wifi":{"RSSI":78}}') == {"rssi": 78}
    assert ta.parse("STATUS2", '{"StatusFWR":{"Version":"14.3.0(tasmota)"}}') == {"fwVersion": "14.3.0"}
    assert ta.parse("STATUS2", '{"StatusFWR":{"Version":"14.3.0(medbox)","BuildDateTime":"2026-12-01T10:00:00"}}') \
        == {"fwVersion": "14.3.0", "fwBuild": "2026-12-01T10:00:00"}
    assert ta.parse("attr", '{"scheduleVer":"v1"}') == {"scheduleVer": "v1"}


def test_parse_bad_payload_returns_empty():
    assert ta.parse("SENSOR", "not json") == {}
    assert ta.parse("LWT", "???") == {}


def test_commands():
    assert ta.cmd_remind(1) == ("Event", "remind=1")
    assert ta.cmd_say(5) == ("Event", "say=5")
    assert ta.cmd_stop() == ("Event", "stop")
    assert ta.cmd_volume(80) == ("Backlog", "MP3Volume 80; Mem1 80")
    assert ta.cmd_volume(150) == ("Backlog", "MP3Volume 100; Mem1 100")
    assert ta.cmd_upgrade("http://gw/x.bin") == ("Backlog", "OtaUrl http://gw/x.bin; Upgrade 1")
    cmd, val = ta.cmd_fetch_script("http://gw/s.be")
    assert cmd == "Backlog" and 'urlfetch("http://gw/s.be"' in val and "load(" in val
