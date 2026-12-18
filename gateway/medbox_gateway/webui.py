"""Giao diện giám sát local cho màn hình tại nhà (T10).

Route:
    GET  /                    trang giao diện
    GET  /api/status          trạng thái hiện tại của hộp đầu tiên (hoặc ?device=MedBox-01)
    GET  /api/history?days=7  lịch sử sự kiện + nhiệt độ
    GET  /api/stream          Server-Sent Events: đẩy trạng thái mới tới trình duyệt
    POST /api/cmd/stop        tắt nhắc
    POST /api/cmd/test        thử loa (track 1)
    POST /api/cmd/volume      {"value": 80}
    POST /api/schedule        {"schedule": [{"slot": "morning", "time": "07:00", "track": 1}, ...]}

Dùng Server-Sent Events thay cho Socket.IO: không cần thư viện JS từ Internet, giao diện chạy cả khi mất mạng.
"""

from __future__ import annotations

import json
import logging
import queue
import threading

from flask import Flask, Response, jsonify, render_template, request

log = logging.getLogger(__name__)


class Broadcaster:
    """Gửi tin tới mọi trình duyệt đang mở trang."""

    def __init__(self) -> None:
        self._clients: list[queue.Queue] = []
        self._lock = threading.Lock()

    def subscribe(self) -> queue.Queue:
        q: queue.Queue = queue.Queue(maxsize=50)
        with self._lock:
            self._clients.append(q)
        return q

    def unsubscribe(self, q: queue.Queue) -> None:
        with self._lock:
            if q in self._clients:
                self._clients.remove(q)

    def broadcast(self, event: str, data: dict) -> None:
        msg = f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
        with self._lock:
            for q in list(self._clients):
                try:
                    q.put_nowait(msg)
                except queue.Full:
                    self._clients.remove(q)


def create_app(state, router, store, broadcaster: Broadcaster, cloud_connected, set_schedule=None) -> Flask:
    app = Flask(__name__)
    app.json.ensure_ascii = False

    def pick_device():
        name = request.args.get("device")
        return state.by_name(name) if name else (state.all() or [None])[0]

    def unknown_device():
        return jsonify({"success": False, "error": "unknown device"}), 404

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/api/status")
    def status():
        dev = pick_device()
        if dev is None:
            return jsonify({"error": "unknown device"}), 404
        return jsonify(dev.snapshot(cloud_connected()))

    @app.get("/api/history")
    def history():
        dev = pick_device()
        if dev is None:
            return unknown_device()
        try:
            days = max(1, min(30, int(request.args.get("days", 7))))
        except ValueError:
            days = 7
        return jsonify(store.history(dev.name, days))

    @app.post("/api/cmd/<action>")
    def command(action):
        dev = pick_device()
        if dev is None:
            return unknown_device()
        body = request.get_json(silent=True) or {}
        mapping = {"stop": ("stop", {}), "test": ("testSpeaker", {"track": 1}),
                   "volume": ("setVolume", {"value": body.get("value", 80)})}
        if action not in mapping:
            return jsonify({"success": False, "error": "unknown action"}), 404
        method, params = mapping[action]
        result = router.route_rpc(dev.name, 0, method, params)
        return jsonify(result), (200 if result.get("success") else 409)

    @app.post("/api/schedule")
    def update_schedule():
        dev = pick_device()
        if dev is None:
            return unknown_device()
        if set_schedule is None:
            return jsonify({"success": False, "error": "chưa hỗ trợ"}), 501
        body = request.get_json(silent=True) or {}
        result = set_schedule(dev, body.get("schedule"))
        if result.get("success"):
            return jsonify(result), 200
        return jsonify(result), (400 if result.get("invalid") else 500)

    @app.get("/api/stream")
    def stream():
        q = broadcaster.subscribe()

        def gen():
            try:
                yield "retry: 3000\n\n"
                while True:
                    try:
                        yield q.get(timeout=15)
                    except queue.Empty:
                        yield ": keep-alive\n\n"
            finally:
                broadcaster.unsubscribe(q)

        return Response(gen(), mimetype="text/event-stream",
                        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    return app
