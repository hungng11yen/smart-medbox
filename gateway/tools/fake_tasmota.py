"""Hộp thuốc GIẢ LẬP: đóng vai Tasmota để TV2 thử Gateway khi chưa có phần cứng.

Chạy:  python tools/fake_tasmota.py --host 127.0.0.1 --user medbox --password <mat-khau>
Gõ lệnh rồi Enter:
    m = mở nắp      d = đóng nắp      n = nhiệt độ nóng (33 °C)      b = nhiệt độ bình thường
    x = tắt hộp (gửi LWT Offline, như rút điện)      o = bật lại      q = thoát
Hộp giả lập in ra màn hình mọi lệnh Gateway gửi xuống (nhắc, phát câu, âm lượng, OTA, nạp lịch).
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
import threading
import time
from datetime import datetime

import paho.mqtt.client as mqtt

for _s in (sys.stdout, sys.stderr):  # Windows: in được tiếng Việt cả khi chuyển hướng ra file
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

try:
    import requests
except ImportError:  # requests đã có trong dependency của gateway
    requests = None


class FakeBox:
    def __init__(self, args):
        self.t = args.topic
        self.version = "14.3.0(sim)"
        self.build = "2026-12-01T10:00:00"
        self.lid = 0
        self.temp = 27.0
        self.alive = True
        self.c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"fake-{self.t}")
        if args.user:
            self.c.username_pw_set(args.user, args.password)
        self.c.will_set(f"tele/{self.t}/LWT", "Offline", qos=1, retain=True)
        self.c.on_connect = self.on_connect
        self.c.on_message = self.on_message
        self.c.connect(args.host, args.port, 30)
        self.c.loop_start()

    def say(self, text):
        print(f"[{datetime.now():%H:%M:%S}] {text}")

    def pub(self, topic, payload, retain=False):
        self.c.publish(topic, payload if isinstance(payload, str) else json.dumps(payload), qos=1, retain=retain)

    def on_connect(self, c, u, f, rc, p):
        if rc.is_failure:
            self.say(f"Broker từ chối: {rc} (kiểm tra user/password)")
            return
        c.subscribe(f"cmnd/{self.t}/#")
        self.online()
        self.say("Đã kết nối broker. Gõ m/d/n/b/x/o/q rồi Enter.")

    def online(self):
        self.alive = True
        self.pub(f"tele/{self.t}/LWT", "Online", retain=True)
        self.pub(f"medbox/{self.t}/lid", {"lid": self.lid})
        self.sensor()

    def offline(self):
        self.alive = False
        self.pub(f"tele/{self.t}/LWT", "Offline", retain=True)

    def sensor(self):
        hum = round(60 + random.uniform(-2, 2), 1)
        self.pub(f"tele/{self.t}/SENSOR", {"Time": datetime.now().isoformat(timespec="seconds"),
                                          "AHT2X": {"Temperature": round(self.temp + random.uniform(-.2, .2), 1),
                                                    "Humidity": hum}, "TempUnit": "C"})
        self.pub(f"tele/{self.t}/STATE", {"Wifi": {"RSSI": random.randint(60, 90)}})

    def on_message(self, c, u, msg):
        if not self.alive:
            return
        cmd = msg.topic.split("/")[-1]
        val = msg.payload.decode("utf-8", "ignore")
        if cmd == "Event":
            if val.startswith("remind="):
                self.say(f"LOA: phát track {val.split('=')[1]} + LED nháy (nhắc uống thuốc)")
            elif val.startswith("say="):
                self.say(f"LOA: phát track {val.split('=')[1]}")
            elif val == "stop":
                self.say("LOA: dừng, LED tắt")
        elif cmd == "Status" and val == "2":
            self.pub(f"stat/{self.t}/STATUS2", {"StatusFWR": {"Version": self.version,
                                                               "BuildDateTime": self.build}})
        elif cmd == "Backlog":
            for part in [p.strip() for p in val.split(";")]:
                self.handle_backlog(part)
        else:
            self.say(f"Lệnh {cmd} = {val}")

    def handle_backlog(self, part):
        if part.startswith("MP3Volume"):
            self.say(f"LOA: âm lượng {part.split()[1]}")
        elif part.startswith("OtaUrl"):
            self.ota_url = part.split(maxsplit=1)[1]
        elif part == "Upgrade 1":
            threading.Thread(target=self.fake_upgrade, daemon=True).start()
        elif part.startswith("Br tasmota.urlfetch"):
            url = re.search(r'urlfetch\("([^"]+)"', part).group(1)
            threading.Thread(target=self.fake_fetch, args=(url,), daemon=True).start()

    def fake_upgrade(self):
        self.say(f"OTA: tải {getattr(self, 'ota_url', '?')} ...")
        if requests:
            try:
                n = len(requests.get(self.ota_url, timeout=10).content)
                self.say(f"OTA: tải xong {n} byte, khởi động lại")
            except Exception as exc:
                self.say(f"OTA: lỗi tải {exc}")
                return
        time.sleep(1)
        self.offline()
        time.sleep(5)
        m = re.search(r"-([0-9][^/]*)\.bin$", getattr(self, "ota_url", ""))
        self.version = f"{m.group(1)}(sim)" if m else "14.4.0(sim)"
        self.build = datetime.now().isoformat(timespec="seconds")
        self.online()
        self.say(f"OTA: đã lên {self.version}")

    def fake_fetch(self, url):
        self.say(f"Lịch: tải {url}")
        ver = "unknown"
        if requests:
            try:
                text = requests.get(url, timeout=10).text
                text = "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("#"))
                m = re.search(r'SCHED(?:ULE)?_VER\s*=\s*"([^"]+)"', text)  # file mẫu dùng SCHED_VER
                ver = m.group(1) if m else ver
                times = re.findall(r'"h":\s*(\d+),\s*"m":\s*(\d+)', text)
                self.say("Lịch: đã nạp " + ", ".join(f"{int(h):02d}:{int(mi):02d}" for h, mi in times))
            except Exception as exc:
                self.say(f"Lịch: lỗi tải {exc}")
                return
        self.pub(f"medbox/{self.t}/attr", {"scheduleVer": ver})

    def loop_sensor(self, period):
        while True:
            time.sleep(period)
            if self.alive:
                self.sensor()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=1883)
    ap.add_argument("--user", default="medbox")
    ap.add_argument("--password", default="")
    ap.add_argument("--topic", default="medbox01")
    ap.add_argument("--period", type=int, default=10, help="chu kỳ gửi nhiệt độ (giây)")
    args = ap.parse_args()
    box = FakeBox(args)
    threading.Thread(target=box.loop_sensor, args=(args.period,), daemon=True).start()
    while True:
        try:
            k = input().strip().lower()
        except (EOFError, KeyboardInterrupt):
            k = "q"
        if k == "m":
            box.lid = 1; box.pub(f"medbox/{box.t}/lid", {"lid": 1}); box.say("Nắp: MỞ")  # noqa: E702
        elif k == "d":
            box.lid = 0; box.pub(f"medbox/{box.t}/lid", {"lid": 0}); box.say("Nắp: ĐÓNG")  # noqa: E702
        elif k == "n":
            box.temp = 33.0; box.sensor(); box.say("Nhiệt độ: 33 °C")  # noqa: E702
        elif k == "b":
            box.temp = 27.0; box.sensor(); box.say("Nhiệt độ: 27 °C")  # noqa: E702
        elif k == "x":
            box.offline(); box.say("Hộp: TẮT (Offline)")  # noqa: E702
        elif k == "o":
            box.online(); box.say("Hộp: BẬT (Online)")  # noqa: E702
        elif k == "q":
            box.offline(); time.sleep(0.5); break  # noqa: E702


if __name__ == "__main__":
    main()
