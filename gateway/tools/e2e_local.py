"""Kiểm thử đầu-cuối phần TRONG NHÀ: hộp <-> Mosquitto <-> Gateway <-> Web UI.

Chạy khi Gateway ĐANG CHẠY và hộp (giả hoặc thật) đang online:
    python tools/e2e_local.py               # với hộp giả fake_tasmota.py: tự động hoàn toàn
    python tools/e2e_local.py --real-box    # với hộp thật: bạn tự mở/đóng nắp khi được nhắc,
                                            # bỏ qua bài giả lập mất kết nối

Công cụ đóng vai "người quan sát": nó nghe trộm Mosquitto, gọi Web API của Gateway và
so kết quả thực tế với kết quả mong đợi. Không cần Internet, không cần CoreIOT.
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _report import Report  # noqa: E402


def wait_until(fn, timeout: float, step: float = 0.2):
    """Gọi fn() lặp lại tới khi trả về giá trị 'đúng' hoặc hết giờ. Trả về (giá trị, số giây đã chờ)."""
    t0 = time.monotonic()
    while True:
        val = fn()
        if val:
            return val, time.monotonic() - t0
        if time.monotonic() - t0 > timeout:
            return None, time.monotonic() - t0
        time.sleep(step)


class MqttSpy:
    """Client MQTT nghe mọi lệnh Gateway gửi xuống hộp, và giả tin từ hộp khi cần."""

    def __init__(self, host, port, user, password, topic):
        import paho.mqtt.client as mqtt

        self.topic = topic
        self.msgs: list[tuple[float, str, str]] = []
        self.ready = threading.Event()
        self.rc = None
        self.c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"e2e-spy-{int(time.time())}")
        self.c.username_pw_set(user, password)
        self.c.on_connect = self._on_connect
        self.c.on_message = self._on_message
        self.c.connect(host, port, keepalive=30)
        self.c.loop_start()

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        self.rc = reason_code
        if not reason_code.is_failure:
            client.subscribe(f"cmnd/{self.topic}/#", qos=1)
        self.ready.set()

    def _on_message(self, client, userdata, msg):
        self.msgs.append((time.monotonic(), msg.topic, msg.payload.decode("utf-8", "replace")))

    def find(self, since: float, cmd: str):
        for t, tp, pl in self.msgs:
            if t >= since and tp == f"cmnd/{self.topic}/{cmd}":
                return pl
        return None

    def publish(self, suffix_topic: str, payload: str):
        self.c.publish(suffix_topic, payload, qos=1)

    def close(self):
        self.c.disconnect()
        self.c.loop_stop()


class SseListener:
    """Mở /api/stream như một trình duyệt và ghi lại các sự kiện 'status' nhận được."""

    def __init__(self, url: str):
        self.url = url
        self.events: list[tuple[float, dict]] = []
        self.opened = threading.Event()
        self.error = None
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        import requests

        try:
            with requests.get(self.url, stream=True, timeout=(5, 60)) as resp:
                self.opened.set()
                event = None
                for line in resp.iter_lines(decode_unicode=True):
                    if line.startswith("event:"):
                        event = line[6:].strip()
                    elif line.startswith("data:") and event == "status":
                        self.events.append((time.monotonic(), json.loads(line[5:])))
        except Exception as exc:  # hết giờ hoặc Gateway tắt
            self.error = exc
            self.opened.set()

    def got(self, since: float, pred) -> bool:
        return any(t >= since and pred(d) for t, d in self.events)


def main() -> int:
    ap = argparse.ArgumentParser(description="Kiểm thử đầu-cuối trong nhà")
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--device", help="tên hộp trên CoreIOT, mặc định là hộp đầu tiên trong config")
    ap.add_argument("--real-box", action="store_true", help="đang dùng hộp thật: mở/đóng nắp bằng tay")
    ap.add_argument("--volume", type=int, default=70, help="âm lượng dùng để thử (mặc định 70)")
    args = ap.parse_args()

    import requests

    from medbox_gateway.config import load_config

    r = Report("e2e_local", "Kiểm thử đầu-cuối trong nhà (hộp - Mosquitto - Gateway - Web UI)")
    cfg = load_config(args.config)
    dev = cfg.device_by_name(args.device) if args.device else cfg.devices[0]
    base = f"http://127.0.0.1:{cfg.http.get('ui_port', 5000)}"
    q = f"?device={dev.name}"

    def status():
        try:
            return requests.get(f"{base}/api/status{q}", timeout=3).json()
        except Exception:
            return None

    def cmd(action, body=None):
        resp = requests.post(f"{base}/api/cmd/{action}{q}", json=body or {}, timeout=5)
        return resp.status_code, resp.json()

    # L01-L03: Gateway sống, hộp online
    st = status()
    if st is None:
        r.fail("L01", "Web API của Gateway trả lời", f"không gọi được {base}/api/status",
               "chạy Gateway trước: python -m medbox_gateway --config config.yaml")
        return r.finish()
    r.ok("L01", "Web API của Gateway trả lời", f"{base} - hộp {st.get('device')}")
    if st.get("cloud"):
        r.ok("L02", "Gateway đang nối CoreIOT")
    else:
        r.warn("L02", "Gateway đang nối CoreIOT", "cloud = false (không ảnh hưởng bài này)",
               "nếu không cố ý ngắt mạng: xem log Gateway, chạy selfcheck mục S15-S16")
    if not st.get("online"):
        r.fail("L03", "Hộp đang online", "Gateway thấy hộp offline",
               "chạy hộp giả: python tools/fake_tasmota.py --user medbox --password ... ; hoặc bật hộp thật")
        return r.finish()
    r.ok("L03", "Hộp đang online", f"fw {st.get('fwVersion')}, rssi {st.get('rssi')}")

    # L04: cảm biến
    val, waited = wait_until(lambda: (status() or {}).get("temperature") is not None, 70, 1)
    s = status() or {}
    if val:
        r.ok("L04", "Có số đo nhiệt độ/độ ẩm từ hộp", f"{s.get('temperature')} °C, {s.get('humidity')} %")
    else:
        r.fail("L04", "Có số đo nhiệt độ/độ ẩm từ hộp", "chờ 70 giây không có tele/.../SENSOR",
               "hộp thật: kiểm tra DHT20 và TelePeriod; xem MQTT Explorer có tin SENSOR không")

    # L05: client quan sát MQTT
    lm = cfg.local_mqtt
    spy = MqttSpy(lm.get("host", "127.0.0.1"), int(lm.get("port", 1883)),
                  lm.get("user"), str(lm.get("password")), dev.topic)
    spy.ready.wait(5)
    if spy.rc is None or spy.rc.is_failure:
        r.fail("L05", "Client kiểm thử đăng nhập Mosquitto", str(spy.rc), "chạy selfcheck mục S10-S11")
        return r.finish()
    r.ok("L05", "Client kiểm thử đăng nhập Mosquitto", f"đang nghe cmnd/{dev.topic}/#")

    # L06: SSE
    sse = SseListener(f"{base}/api/stream")
    sse.opened.wait(5)
    if sse.error:
        r.fail("L06", "Kênh cập nhật tức thì /api/stream mở được", str(sse.error))
    else:
        r.ok("L06", "Kênh cập nhật tức thì /api/stream mở được")
    time.sleep(0.5)

    # L07-L10: nắp hộp
    t0 = time.monotonic()
    t0_ms = int(time.time() * 1000)
    if args.real_box:
        input("\n>>> Hãy MỞ NẮP hộp thật rồi bấm Enter... ")
    else:
        spy.publish(f"medbox/{dev.topic}/lid", json.dumps({"lid": 1}))
    _, waited = wait_until(lambda: (status() or {}).get("lid") == 1, 10)
    if (status() or {}).get("lid") == 1:
        r.ok("L07", "Mở nắp: Gateway ghi nhận lid = 1", f"sau {waited * 1000:.0f} ms")
    else:
        r.fail("L07", "Mở nắp: Gateway ghi nhận lid = 1", "sau 10 giây vẫn chưa thấy",
               "hộp thật: xem MQTT Explorer có medbox/<topic>/lid với {\"lid\":1} không (hợp đồng dữ liệu)")
    if sse.got(t0, lambda d: d.get("lid") == 1):
        r.ok("L08", "Web UI nhận cập nhật tức thì qua SSE")
    else:
        r.fail("L08", "Web UI nhận cập nhật tức thì qua SSE", "không có sự kiện status chứa lid = 1",
               "xem log Gateway; trình duyệt/antivirus có thể chặn kết nối giữ lâu")
    if args.real_box:
        input(">>> Hãy ĐÓNG NẮP rồi bấm Enter... ")
    else:
        spy.publish(f"medbox/{dev.topic}/lid", json.dumps({"lid": 0}))
    _, waited = wait_until(lambda: (status() or {}).get("lid") == 0, 10)
    if (status() or {}).get("lid") == 0:
        r.ok("L09", "Đóng nắp: Gateway ghi nhận lid = 0", f"sau {waited * 1000:.0f} ms")
    else:
        r.fail("L09", "Đóng nắp: Gateway ghi nhận lid = 0", "sau 10 giây vẫn chưa thấy")
    hist = requests.get(f"{base}/api/history{q}&days=1", timeout=5).json()
    opened = [e for e in hist.get("events", []) if e["type"] == "lid_open" and e["ts"] >= t0_ms - 2000]
    if opened:
        r.ok("L10", "Lần mở nắp được ghi vào SQLite (lịch sử)", f"{len(opened)} bản ghi mới")
    else:
        r.fail("L10", "Lần mở nắp được ghi vào SQLite (lịch sử)", "không thấy sự kiện lid_open mới",
               "xem log Gateway có lỗi SQLite không; kiểm tra quyền ghi db_path (selfcheck S18)")

    # L11-L13: lệnh từ Web UI xuống hộp
    def check_cmd(code, name, action, body, mqtt_cmd, expected):
        t = time.monotonic()
        http_code, res = cmd(action, body)
        got, waited = wait_until(lambda: spy.find(t, mqtt_cmd), 5)
        if http_code == 200 and res.get("success") and got == expected:
            r.ok(code, name, f"cmnd/{dev.topic}/{mqtt_cmd} = '{got}' sau {waited * 1000:.0f} ms")
        else:
            r.fail(code, name, f"HTTP {http_code} {res}; MQTT nhận: {got!r}, mong đợi {expected!r}",
                   "xem log Gateway dòng '→ hộp ...'")

    check_cmd("L11", "Nút Thử loa: lệnh tới hộp", "test", None, "Event", "say=1")
    check_cmd("L12", f"Nút Âm lượng: đặt {args.volume}", "volume", {"value": args.volume}, "Backlog",
              f"MP3Volume {args.volume}; Mem1 {args.volume}")
    check_cmd("L13", "Nút Tắt nhắc: lệnh tới hộp", "stop", None, "Event", "stop")

    # L14-L16: phát hiện hộp mất kết nối
    if args.real_box:
        r.skip("L14", "Phát hiện hộp mất kết nối", "--real-box: tự thử bằng cách rút điện hộp, xem Web UI")
    else:
        spy.publish(f"tele/{dev.topic}/LWT", "Offline")
        _, waited = wait_until(lambda: (status() or {}).get("online") is False, 5)
        if (status() or {}).get("online") is False:
            r.ok("L14", "Tin LWT Offline -> Gateway báo hộp mất kết nối", f"sau {waited * 1000:.0f} ms")
            http_code, res = cmd("test")
            if http_code == 409 and res.get("error") == "device offline":
                r.ok("L15", "Hộp offline: lệnh bị từ chối rõ ràng", "HTTP 409 device offline")
            else:
                r.fail("L15", "Hộp offline: lệnh bị từ chối rõ ràng", f"HTTP {http_code} {res}")
        else:
            r.fail("L14", "Tin LWT Offline -> Gateway báo hộp mất kết nối", "online vẫn là true sau 5 giây")
        spy.publish(f"tele/{dev.topic}/LWT", "Online")
        _, waited = wait_until(lambda: (status() or {}).get("online") is True, 5)
        if (status() or {}).get("online"):
            r.ok("L16", "Tin LWT Online -> hộp online trở lại", f"sau {waited * 1000:.0f} ms")
        else:
            r.fail("L16", "Tin LWT Online -> hộp online trở lại", "online vẫn false")

    spy.close()
    return r.finish()


if __name__ == "__main__":
    sys.exit(main())
