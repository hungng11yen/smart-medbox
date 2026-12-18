"""Lưu trữ SQLite: lịch sử cho UI local và hàng đợi gửi bù (T15).

Bảng:
- telemetry(ts, device, key, value)       – biểu đồ local
- events(ts, device, type, data)          – lid_open, lid_close, remind, local_remind, ota...
- outbox(id, topic, payload, ts)          – tin chưa gửi được lên CoreIOT
- kv(k, v)                                – giá trị cần nhớ qua lần khởi động lại (lịch, cấu hình từ CoreIOT)
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS telemetry (ts INTEGER, device TEXT, key TEXT, value REAL);
CREATE TABLE IF NOT EXISTS events    (ts INTEGER, device TEXT, type TEXT, data TEXT);
CREATE TABLE IF NOT EXISTS outbox    (id INTEGER PRIMARY KEY AUTOINCREMENT, topic TEXT, payload TEXT, ts INTEGER);
CREATE TABLE IF NOT EXISTS kv        (k TEXT PRIMARY KEY, v TEXT);
CREATE INDEX IF NOT EXISTS idx_tel ON telemetry(device, key, ts);
CREATE INDEX IF NOT EXISTS idx_evt ON events(device, ts);
"""


def now_ms() -> int:
    return int(time.time() * 1000)


class Store:
    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        self._lock = threading.Lock()
        self._db = sqlite3.connect(db_path, check_same_thread=False)
        self._db.execute("PRAGMA journal_mode=WAL")

    def init_schema(self) -> None:
        with self._lock:
            self._db.executescript(SCHEMA)
            self._db.commit()

    def save_telemetry(self, device: str, values: dict, ts: int | None = None) -> None:
        ts = ts or now_ms()
        rows = [(ts, device, k, float(v)) for k, v in values.items()
                if isinstance(v, int | float) and not isinstance(v, bool)]
        if rows:
            with self._lock:
                self._db.executemany("INSERT INTO telemetry VALUES (?,?,?,?)", rows)
                self._db.commit()

    def save_event(self, device: str, event_type: str, data: dict | None = None, ts: int | None = None) -> None:
        with self._lock:
            self._db.execute("INSERT INTO events VALUES (?,?,?,?)",
                             (ts or now_ms(), device, event_type, json.dumps(data or {}, ensure_ascii=False)))
            self._db.commit()

    def enqueue(self, topic: str, payload: str, ts: int | None = None) -> None:
        with self._lock:
            self._db.execute("INSERT INTO outbox(topic, payload, ts) VALUES (?,?,?)", (topic, payload, ts or now_ms()))
            self._db.commit()

    def dequeue_batch(self, n: int = 100) -> list[tuple[int, str, str]]:
        with self._lock:
            return self._db.execute("SELECT id, topic, payload FROM outbox ORDER BY id LIMIT ?", (n,)).fetchall()

    def ack(self, ids: list[int]) -> None:
        if not ids:
            return
        with self._lock:
            self._db.executemany("DELETE FROM outbox WHERE id = ?", [(i,) for i in ids])
            self._db.commit()

    def kv_set(self, key: str, value) -> None:
        with self._lock:
            self._db.execute("INSERT OR REPLACE INTO kv VALUES (?,?)", (key, json.dumps(value, ensure_ascii=False)))
            self._db.commit()

    def kv_get(self, key: str, default=None):
        with self._lock:
            row = self._db.execute("SELECT v FROM kv WHERE k = ?", (key,)).fetchone()
        if row is None:
            return default
        try:
            return json.loads(row[0])
        except ValueError:
            return default

    def outbox_size(self) -> int:
        with self._lock:
            return self._db.execute("SELECT COUNT(*) FROM outbox").fetchone()[0]

    def events_since(self, device: str, since_ms: int, types: tuple[str, ...] | None = None) -> list[dict]:
        sql = "SELECT ts, type, data FROM events WHERE device = ? AND ts >= ?"
        args: list = [device, since_ms]
        if types:
            sql += f" AND type IN ({','.join('?' * len(types))})"
            args += list(types)
        with self._lock:
            rows = self._db.execute(sql + " ORDER BY ts", args).fetchall()
        return [{"ts": ts, "type": t, "data": json.loads(d or "{}")} for ts, t, d in rows]

    def history(self, device: str, days: int = 7) -> dict:
        since = now_ms() - days * 86_400_000
        with self._lock:
            temps = self._db.execute(
                "SELECT ts, key, value FROM telemetry WHERE device = ? AND key IN ('temperature','humidity') "
                "AND ts >= ? ORDER BY ts", (device, since)).fetchall()
        series: dict[str, list] = {"temperature": [], "humidity": []}
        for ts, key, val in temps:
            series[key].append([ts, val])
        return {"events": self.events_since(device, since), **series}

    def cleanup(self, telemetry_days: int = 30, events_days: int = 365) -> None:
        now = now_ms()
        with self._lock:
            self._db.execute("DELETE FROM telemetry WHERE ts < ?", (now - telemetry_days * 86_400_000,))
            self._db.execute("DELETE FROM events WHERE ts < ?", (now - events_days * 86_400_000,))
            self._db.commit()

    def close(self) -> None:
        with self._lock:
            self._db.close()
