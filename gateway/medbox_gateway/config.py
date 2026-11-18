"""Đọc và kiểm tra config.yaml."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass
class Device:
    name: str
    topic: str
    type: str = "medbox"


@dataclass
class Config:
    local_mqtt: dict
    coreiot: dict
    http: dict
    storage: dict
    devices: list[Device]

    def device_by_topic(self, topic: str) -> Device | None:
        """Tìm thiết bị theo topic Tasmota (vd 'medbox01')."""
        return next((d for d in self.devices if d.topic == topic), None)

    def device_by_name(self, name: str) -> Device | None:
        """Tìm thiết bị theo tên trên CoreIOT (vd 'MedBox-01')."""
        return next((d for d in self.devices if d.name == name), None)


def load_config(path: str | Path) -> Config:
    """Đọc file YAML và trả về Config. Thiếu khoá bắt buộc thì báo lỗi rõ ràng."""
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    for key in ("local_mqtt", "coreiot", "http", "devices"):
        if key not in raw:
            raise ValueError(f"config thiếu mục '{key}'")
    return Config(
        local_mqtt=raw["local_mqtt"],
        coreiot=raw["coreiot"],
        http=raw["http"],
        storage=raw.get("storage", {}),
        devices=[Device(**d) for d in raw["devices"]],
    )
