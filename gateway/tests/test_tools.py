"""Test cho các công cụ kiểm tra trong tools/ (phần không cần mạng thật)."""

import sys
import threading
from pathlib import Path

import pytest
from flask import Flask, jsonify, request
from werkzeug.serving import make_server

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import cloud_check  # noqa: E402
import selfcheck  # noqa: E402


def test_python_version_rule():
    assert selfcheck.python_ok((3, 11))
    assert selfcheck.python_ok((3, 13))
    assert not selfcheck.python_ok((3, 10))


def test_template_problems_ignores_comments():
    good = '# {{ROWS}} trong chú thích\nvar V = "{{VER}}"\nvar R = [\n  {{ROWS}}\n]\n'
    only_comment = '# {{VER}} {{ROWS}}\nvar V = "x"\n'
    assert selfcheck.template_problems(good) == []
    assert selfcheck.template_problems(only_comment) == ["{{VER}}", "{{ROWS}}"]


def test_placeholder_detection():
    assert selfcheck.is_placeholder("<MAT-KHAU>")
    assert selfcheck.is_placeholder("")
    assert not selfcheck.is_placeholder("abc123")


def test_schedule_helpers():
    assert cloud_check.as_schedule('[{"slot":"m","time":"07:00","track":1}]')[0]["time"] == "07:00"
    assert cloud_check.as_schedule("không phải JSON") is None
    base = [{"slot": "morning", "time": "00:00", "track": 1}]
    assert cloud_check.shifted(base)[0]["time"] == "23:59"  # lùi qua nửa đêm
    assert base[0]["time"] == "00:00"  # không sửa bản gốc


@pytest.fixture
def fake_coreiot():
    """Máy chủ giả trả lời đúng dạng REST API của ThingsBoard."""
    app = Flask(__name__)
    shared = {}

    @app.post("/api/auth/login")
    def login():
        if request.json["password"] != "pw":
            return jsonify({"message": "Invalid username or password"}), 401
        return jsonify({"token": "T"})

    @app.get("/api/tenant/devices")
    def device():
        assert request.headers["X-Authorization"] == "Bearer T"
        return jsonify({"id": {"id": "dev-1"}, "type": "medbox"})

    @app.get("/api/plugins/telemetry/DEVICE/dev-1/values/timeseries")
    def latest():
        return jsonify({"temperature": [{"ts": 1, "value": "27.5"}], "lid": []})

    @app.post("/api/plugins/telemetry/DEVICE/dev-1/attributes/SHARED_SCOPE")
    def set_shared():
        shared.update(request.json)
        return "", 200

    @app.get("/api/plugins/telemetry/DEVICE/dev-1/values/attributes/SHARED_SCOPE")
    def get_shared():
        return jsonify([{"key": k, "value": v} for k, v in shared.items()])

    @app.post("/api/plugins/rpc/twoway/dev-1")
    def rpc():
        if request.json["method"] == "getStatus":
            return jsonify({"success": True, "online": True})
        return jsonify({"message": "timeout"}), 408

    srv = make_server("127.0.0.1", 0, app)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def test_coreiot_api_against_fake(fake_coreiot):
    api = cloud_check.CoreIotApi(fake_coreiot)
    with pytest.raises(Exception) as err:
        api.login("a@b", "sai")
    assert "sai email" in cloud_check.http_hint(err.value)
    api.login("a@b", "pw")
    assert api.device("MedBox-01")["id"]["id"] == "dev-1"
    assert api.latest("dev-1", ["temperature", "lid"]) == {"temperature": {"ts": 1, "value": "27.5"}}
    api.set_shared("dev-1", {"schedule": [{"slot": "m", "time": "07:00", "track": 1}]})
    assert api.attributes("dev-1", "SHARED_SCOPE", ["schedule"])["schedule"][0]["time"] == "07:00"
    code, body, _ = api.rpc("dev-1", "getStatus")
    assert code == 200 and body["success"]
    code, _, _ = api.rpc("dev-1", "remind")
    assert code == 408
