from pathlib import Path

from medbox_gateway.config import load_config

EXAMPLE = Path(__file__).resolve().parents[1] / "config.example.yaml"


def test_example_config_loads():
    cfg = load_config(EXAMPLE)
    assert cfg.coreiot["host"] == "app.coreiot.io"
    assert cfg.device_by_topic("medbox01").name == "MedBox-01"
    assert cfg.device_by_name("MedBox-01").topic == "medbox01"
    assert cfg.device_by_topic("unknown") is None
