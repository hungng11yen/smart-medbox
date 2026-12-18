"""Đồng bộ 2 chiều với CoreIOT qua Gateway MQTT API của ThingsBoard (T15).

Topic và payload: docs/mqtt-topics.md, mục 2.
"""

from __future__ import annotations

import itertools
import json
import logging
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

import paho.mqtt.client as mqtt

from medbox_gateway.store import now_ms

log = logging.getLogger(__name__)

T_CONNECT = "v1/gateway/connect"
T_DISCONNECT = "v1/gateway/disconnect"
T_TELEMETRY = "v1/gateway/telemetry"
T_ATTR = "v1/gateway/attributes"
T_ATTR_REQ = "v1/gateway/attributes/request"
T_ATTR_RESP = "v1/gateway/attributes/response"
T_RPC = "v1/gateway/rpc"

OnRpc = Callable[[str, int, str, dict], dict]   # trả về dict để gửi lại CoreIOT
OnAttr = Callable[[str, dict, str], None]   # (thiết bị, attribute, "update" | "response")


# ---- Hàm thuần (dễ test, không cần mạng) ----

def telemetry_payload(name: str, values: dict, ts: int) -> str:
    return json.dumps({name: [{"ts": ts, "values": values}]}, ensure_ascii=False)


def attributes_payload(name: str, attrs: dict) -> str:
    return json.dumps({name: attrs}, ensure_ascii=False)


def rpc_reply_payload(name: str, request_id: int, data: dict) -> str:
    return json.dumps({"device": name, "id": request_id, "data": data}, ensure_ascii=False)


def parse_rpc(payload: dict) -> tuple[str, int, str, dict] | None:
    """{"device": "A", "data": {"id": 1, "method": "m", "params": {...}}} -> (A, 1, m, params)."""
    try:
        data = payload["data"]
        params = data.get("params") or {}
        if isinstance(params, str):  # một số widget gửi params dạng chuỗi JSON
            try:
                params = json.loads(params)
            except ValueError:
                pass
        if not isinstance(params, dict):
            params = {"value": params}
        return payload["device"], int(data["id"]), str(data["method"]), params
    except (KeyError, TypeError, ValueError):
        return None


def parse_attr_response(payload: dict, pending_keys: list[str] | None) -> tuple[str, dict] | None:
    """Phản hồi xin attribute: nhiều khoá -> "values": {...}; 1 khoá -> "value": x."""
    dev = payload.get("device")
    if not dev:
        return None
    if isinstance(payload.get("values"), dict):
        return dev, payload["values"]
    if "value" in payload and pending_keys and len(pending_keys) == 1:
        return dev, {pending_keys[0]: payload["value"]}
    return None


class CoreIotLink:
    """Client MQTT tới CoreIOT; username = access token của Gateway device."""

    def __init__(self, cfg: dict, store, on_rpc: OnRpc, on_attr: OnAttr,
                 on_connected: Callable[[], None] | None = None) -> None:
        self.cfg = cfg
        self.store = store
        self.on_rpc = on_rpc
        self.on_attr = on_attr
        self.on_connected = on_connected
        self._connected = threading.Event()
        self.disconnected_since: float | None = time.time()
        self._req_ids = itertools.count(1)
        self._pending: dict[int, list[str]] = {}
        self._pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="rpc")
        self._flush_lock = threading.Lock()
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                                  client_id=cfg.get("client_id", "medbox-gateway-cloud"))
        self.client.username_pw_set(cfg["token"])
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_message = self._on_message
        self.client.reconnect_delay_set(1, 60)

    @property
    def connected(self) -> bool:
        return self._connected.is_set()

    def offline_seconds(self) -> float:
        return 0.0 if self.connected or self.disconnected_since is None else time.time() - self.disconnected_since

    def start(self) -> None:
        host, port = self.cfg.get("host", "app.coreiot.io"), int(self.cfg.get("port", 1883))
        log.info("Kết nối CoreIOT %s:%s", host, port)
        self.client.connect_async(host, port, keepalive=60)
        self.client.loop_start()

    def stop(self) -> None:
        self.client.disconnect()
        self.client.loop_stop()
        self._pool.shutdown(wait=False)

    # ---- gửi lên ----
    def _publish(self, topic: str, payload: str, queue_if_offline: bool) -> None:
        if self.connected:
            info = self.client.publish(topic, payload, qos=1)
            if info.rc == mqtt.MQTT_ERR_SUCCESS:
                return
        if queue_if_offline:
            self.store.enqueue(topic, payload)
            log.debug("Mất CoreIOT, xếp hàng: %s", topic)

    def connect_device(self, name: str, device_type: str) -> None:
        self._publish(T_CONNECT, json.dumps({"device": name, "type": device_type}), False)

    def disconnect_device(self, name: str) -> None:
        self._publish(T_DISCONNECT, json.dumps({"device": name}), False)

    def send_telemetry(self, name: str, values: dict, ts: int | None = None) -> None:
        self._publish(T_TELEMETRY, telemetry_payload(name, values, ts or now_ms()), True)

    def send_attributes(self, name: str, attrs: dict) -> None:
        self._publish(T_ATTR, attributes_payload(name, attrs), True)

    def request_shared(self, name: str, keys: list[str]) -> None:
        rid = next(self._req_ids)
        self._pending[rid] = keys
        payload = {"id": rid, "device": name, "client": False, "keys": keys}
        self._publish(T_ATTR_REQ, json.dumps(payload), False)

    def reply_rpc(self, name: str, request_id: int, data: dict) -> None:
        self._publish(T_RPC, rpc_reply_payload(name, request_id, data), False)

    def flush_outbox(self) -> None:
        """Gửi lại theo thứ tự các tin xếp hàng lúc mất mạng (giữ nguyên ts gốc trong payload)."""
        if not self._flush_lock.acquire(blocking=False):
            return
        try:
            sent = 0
            while self.connected:
                batch = self.store.dequeue_batch(100)
                if not batch:
                    break
                ok = []
                for row_id, topic, payload in batch:
                    info = self.client.publish(topic, payload, qos=1)
                    if info.rc != mqtt.MQTT_ERR_SUCCESS:
                        break
                    ok.append(row_id)
                self.store.ack(ok)
                sent += len(ok)
                time.sleep(0.2)  # không dồn quá nhiều tin cùng lúc
            if sent:
                log.info("Đã gửi bù %d tin lên CoreIOT", sent)
        finally:
            self._flush_lock.release()

    # ---- callback paho ----
    def _on_connect(self, client, userdata, flags, reason_code, properties) -> None:
        if reason_code.is_failure:
            log.error("CoreIOT từ chối kết nối: %s (sai access token? chưa bật 'Is gateway'?)", reason_code)
            return
        self._connected.set()
        self.disconnected_since = None
        client.subscribe([(T_RPC, 1), (T_ATTR, 1), (T_ATTR_RESP, 1)])
        log.info("Đã kết nối CoreIOT")
        if self.on_connected:
            self._pool.submit(self.on_connected)
        threading.Thread(target=self.flush_outbox, name="flush", daemon=True).start()

    def _on_disconnect(self, client, userdata, flags, reason_code, properties) -> None:
        self._connected.clear()
        self.disconnected_since = time.time()
        log.warning("Mất kết nối CoreIOT (%s), đang thử lại...", reason_code)

    def _on_message(self, client, userdata, msg) -> None:
        try:
            payload = json.loads(msg.payload.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            log.warning("Tin CoreIOT không phải JSON: %s", msg.topic)
            return
        if msg.topic == T_RPC:
            parsed = parse_rpc(payload)
            if parsed:
                self._pool.submit(self._handle_rpc, *parsed)
        elif msg.topic == T_ATTR:
            if payload.get("device") and isinstance(payload.get("data"), dict):
                self._pool.submit(self._safe_attr, payload["device"], payload["data"], "update")
        elif msg.topic == T_ATTR_RESP:
            keys = self._pending.pop(payload.get("id"), None)
            parsed = parse_attr_response(payload, keys)
            if parsed:
                self._pool.submit(self._safe_attr, *parsed, "response")

    def _handle_rpc(self, name: str, rid: int, method: str, params: dict) -> None:
        log.info("← RPC %s.%s(%s) id=%s", name, method, params, rid)
        try:
            result = self.on_rpc(name, rid, method, params)
        except Exception as exc:
            log.exception("RPC %s lỗi", method)
            result = {"success": False, "error": str(exc)}
        try:
            self.reply_rpc(name, rid, result)
        except Exception:
            log.exception("Không gửi được trả lời RPC %s", method)

    def _safe_attr(self, name: str, attrs: dict, source: str = "update") -> None:
        log.info("← attribute %s (%s): %s", name, source, list(attrs))
        try:
            self.on_attr(name, attrs, source)
        except Exception:
            log.exception("Lỗi xử lý attribute")
