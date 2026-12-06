import json

from medbox_gateway.config import Device
from medbox_gateway.coreiot_link import (
    attributes_payload,
    parse_attr_response,
    parse_rpc,
    rpc_reply_payload,
    telemetry_payload,
)
from medbox_gateway.rpc_router import RpcRouter
from medbox_gateway.state import StateStore
from medbox_gateway.store import Store


class FakeBus:
    def __init__(self):
        self.sent = []

    def send(self, topic, command):
        self.sent.append((topic, *command))


class FakeOta:
    def __init__(self):
        self.calls = []

    def handle_fw_update(self, *a):
        self.calls.append(a)

    def push_schedule(self, dev):
        return True


def make(tmp_path):
    state = StateStore([Device("MedBox-01", "medbox01")])
    store = Store(str(tmp_path / "t.db"))
    store.init_schema()
    bus = FakeBus()
    return state, bus, RpcRouter(bus, state, store, FakeOta())


def test_offline_and_unknown(tmp_path):
    state, bus, r = make(tmp_path)
    assert r.route_rpc("MedBox-01", 1, "remind", {"track": 1}) == {"success": False, "error": "device offline"}
    assert r.route_rpc("MedBox-01", 1, "dance", {})["error"] == "unknown method"
    assert r.route_rpc("Nope", 1, "remind", {})["success"] is False
    assert bus.sent == []


def test_commands_reach_box(tmp_path):
    state, bus, r = make(tmp_path)
    state.by_name("MedBox-01").online = True
    assert r.route_rpc("MedBox-01", 1, "remind", {"track": 2})["success"]
    assert r.route_rpc("MedBox-01", 2, "setVolume", {"value": "70"})["success"]
    assert r.route_rpc("MedBox-01", 3, "stop", {})["success"]
    assert bus.sent == [("medbox01", "Event", "remind=2"), ("medbox01", "Backlog", "MP3Volume 70; Mem1 70"),
                        ("medbox01", "Event", "stop")]
    assert r.route_rpc("MedBox-01", 4, "fwUpdate", {"url": "x"})["success"] is False   # thiếu version, sha256


def test_cloud_payloads():
    assert json.loads(telemetry_payload("A", {"lid": 1}, 5)) == {"A": [{"ts": 5, "values": {"lid": 1}}]}
    assert json.loads(attributes_payload("A", {"x": 1})) == {"A": {"x": 1}}
    reply = json.loads(rpc_reply_payload("A", 7, {"success": True}))
    assert reply == {"device": "A", "id": 7, "data": {"success": True}}
    rpc = parse_rpc({"device": "A", "data": {"id": 3, "method": "say", "params": {"track": 5}}})
    assert rpc == ("A", 3, "say", {"track": 5})
    assert parse_rpc({"device": "A", "data": {"id": 3, "method": "setVolume", "params": "80"}})[3] == {"value": 80}
    assert parse_attr_response({"id": 1, "device": "A", "values": {"a": 1}}, ["a", "b"]) == ("A", {"a": 1})
    assert parse_attr_response({"id": 1, "device": "A", "value": 30}, ["windowMin"]) == ("A", {"windowMin": 30})


def test_outbox_roundtrip(tmp_path):
    s = Store(str(tmp_path / "o.db"))
    s.init_schema()
    s.enqueue("t1", "p1")
    s.enqueue("t2", "p2")
    batch = s.dequeue_batch(10)
    assert [b[1] for b in batch] == ["t1", "t2"]
    s.ack([batch[0][0]])
    assert s.outbox_size() == 1
