import hashlib
from types import SimpleNamespace

from medbox_gateway.ota import Ota


def make_ota(tmp_path):
    tpl = tmp_path / "schedule.be.tpl"
    tpl.write_text('var SCHEDULE_VER = "{{VER}}"\nvar SCHEDULE = [\n  {{ROWS}}\n]\n', encoding="utf-8")
    cfg = SimpleNamespace(http={"public_ip": "10.0.0.5", "fw_port": 8000},
                          paths={"fw_dir": str(tmp_path / "fw"), "schedule_template": str(tpl)})
    return Ota(cfg, bus=None, link=None, state=None, store=None)


def test_build_schedule_script(tmp_path):
    ota = make_ota(tmp_path)
    text = ota.build_schedule_script('[{"slot":"noon","time":"12:05","track":2}]', "v9")
    assert 'SCHEDULE_VER = "v9"' in text
    assert '{"slot": "noon", "h": 12, "m": 5, "track": 2}' in text
    assert ota.url_for("a.be") == "http://10.0.0.5:8000/a.be"


def test_verify_checksum(tmp_path):
    f = tmp_path / "x.bin"
    f.write_bytes(b"firmware")
    assert Ota.verify_checksum(f, hashlib.sha256(b"firmware").hexdigest().upper())
    assert not Ota.verify_checksum(f, "00")


def test_schedule_comments_untouched(tmp_path):
    from medbox_gateway.ota import Ota

    tpl = tmp_path / "s.be.tpl"
    tpl.write_text('# mẫu: {{ROWS}}\nvar SCHEDULE_VER = "{{VER}}"\nvar ROWS = [\n  {{ROWS}}\n]\n', encoding="utf-8")
    ota = Ota.__new__(Ota)
    ota.template = tpl
    out = Ota.build_schedule_script(ota, [{"slot": "morning", "time": "06:30", "track": 1}], "V1")
    assert out.splitlines()[0] == "# mẫu: {{ROWS}}"
    assert out.count('"h": 6') == 1 and 'SCHEDULE_VER = "V1"' in out
