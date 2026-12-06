from pathlib import Path

import pytest

from medbox_gateway.config import load_config

EXAMPLE = Path(__file__).resolve().parents[1] / "config.example.yaml"


def test_example_requires_real_token():
    with pytest.raises(ValueError, match="token"):
        load_config(EXAMPLE)


def test_filled_config_loads(tmp_path):
    text = EXAMPLE.read_text(encoding="utf-8").replace("<ACCESS-TOKEN-CUA-HomeGateway-01>", "abc123")
    p = tmp_path / "config.yaml"
    p.write_text(text, encoding="utf-8")
    cfg = load_config(p)
    assert cfg.coreiot["token"] == "abc123"
    assert cfg.device_by_topic("medbox01").name == "MedBox-01"
    assert cfg.device_by_name("MedBox-01").topic == "medbox01"
    assert cfg.device_by_topic("unknown") is None
    assert cfg.paths["fw_dir"].endswith("fw")


def test_missing_file_message(tmp_path):
    with pytest.raises(FileNotFoundError, match="config.example.yaml"):
        load_config(tmp_path / "nope.yaml")
