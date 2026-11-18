"""Giao diện giám sát local cho tablet tại nhà (T10).

Route:
    GET  /                    trang giao diện
    GET  /api/status          {online, lid, temperature, humidity, cloud, nextDose, today}
    GET  /api/history?days=7  lịch sử uống thuốc + nhiệt độ
    POST /api/cmd/stop        Event stop
    POST /api/cmd/test        Event say=1
    POST /api/cmd/volume      {"value": 80}
Socket.IO push: 'telemetry', 'event', 'status'
"""

from __future__ import annotations


def create_app(state, bus, store):
    """Tạo Flask app + SocketIO, đăng ký các route ở trên. Trả về (app, socketio)."""
    raise NotImplementedError


def broadcast(socketio, event: str, data: dict) -> None:
    """Đẩy dữ liệu realtime tới mọi tablet đang mở trang."""
    raise NotImplementedError
