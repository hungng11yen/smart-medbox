"""Nghiệm thu từ phía CoreIOT: đóng vai dashboard, gọi REST API của CoreIOT (ThingsBoard).

Chạy khi Gateway đang chạy, đã nối CoreIOT, và hộp (giả hoặc thật) đang online:
    python tools/cloud_check.py --user email@cua-ban.com
    python tools/cloud_check.py --user email@cua-ban.com --sound      # thêm bài thử loa (hộp sẽ kêu)
    python tools/cloud_check.py --user ... --skip-schedule             # không đụng tới lịch

Mật khẩu CoreIOT được hỏi khi chạy (không hiện ra màn hình) hoặc lấy từ biến môi trường
COREIOT_PASSWORD. Công cụ KHÔNG lưu mật khẩu ở đâu cả.

Bài đổi lịch sẽ tạm đổi shared attribute 'schedule' rồi TRẢ LẠI lịch cũ ở cuối.
"""

from __future__ import annotations

import argparse
import copy
import getpass
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _report import Report  # noqa: E402

FRESH_S = 300  # số đo nhiệt độ cũ hơn 5 phút coi như không còn chảy về


class CoreIotApi:
    """Bọc vài API REST của ThingsBoard mà bài kiểm tra cần."""

    def __init__(self, base: str, timeout: float = 15):
        import requests

        self.base = base.rstrip("/")
        self.s = requests.Session()
        self.timeout = timeout

    def _url(self, path: str) -> str:
        return f"{self.base}{path}"

    def login(self, user: str, password: str) -> None:
        resp = self.s.post(self._url("/api/auth/login"), json={"username": user, "password": password},
                           timeout=self.timeout)
        resp.raise_for_status()
        self.s.headers["X-Authorization"] = "Bearer " + resp.json()["token"]

    def device(self, name: str) -> dict:
        resp = self.s.get(self._url("/api/tenant/devices"), params={"deviceName": name}, timeout=self.timeout)
        resp.raise_for_status()
        return resp.json()

    def latest(self, dev_id: str, keys: list[str]) -> dict:
        resp = self.s.get(self._url(f"/api/plugins/telemetry/DEVICE/{dev_id}/values/timeseries"),
                          params={"keys": ",".join(keys)}, timeout=self.timeout)
        resp.raise_for_status()
        return {k: v[0] for k, v in resp.json().items() if v}

    def attributes(self, dev_id: str, scope: str, keys: list[str]) -> dict:
        resp = self.s.get(self._url(f"/api/plugins/telemetry/DEVICE/{dev_id}/values/attributes/{scope}"),
                          params={"keys": ",".join(keys)}, timeout=self.timeout)
        resp.raise_for_status()
        return {a["key"]: a["value"] for a in resp.json()}

    def set_shared(self, dev_id: str, values: dict) -> None:
        resp = self.s.post(self._url(f"/api/plugins/telemetry/DEVICE/{dev_id}/attributes/SHARED_SCOPE"),
                           json=values, timeout=self.timeout)
        resp.raise_for_status()

    def rpc(self, dev_id: str, method: str, params: dict | None = None, timeout_ms: int = 10000):
        """Gọi RPC hai chiều. Trả về (mã HTTP, dữ liệu trả lời hoặc chữ lỗi, số giây)."""
        t0 = time.monotonic()
        resp = self.s.post(self._url(f"/api/plugins/rpc/twoway/{dev_id}"),
                           json={"method": method, "params": params or {}, "timeout": timeout_ms},
                           timeout=timeout_ms / 1000 + 10)
        took = time.monotonic() - t0
        try:
            body = resp.json()
        except ValueError:
            body = resp.text
        return resp.status_code, body, took


def as_schedule(value):
    """Shared attribute 'schedule' có thể là list hoặc chuỗi JSON."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return None
    return value if isinstance(value, list) else None


def shifted(schedule: list[dict]) -> list[dict]:
    """Bản sao lịch, lùi giờ liều cuối 1 phút: đủ khác để Gateway đẩy lịch, không ảnh hưởng thực tế."""
    new = copy.deepcopy(schedule)
    hh, mm = map(int, new[-1]["time"].split(":"))
    total = (hh * 60 + mm - 1) % (24 * 60)
    new[-1]["time"] = f"{total // 60:02d}:{total % 60:02d}"
    return new


def mask_email(email: str) -> str:
    """Không ghi nguyên email vào báo cáo (báo cáo được commit lên Git)."""
    name, _, domain = email.partition("@")
    return f"{name[:1]}***@{domain}" if domain else "***"


def http_hint(exc) -> str:
    code = getattr(getattr(exc, "response", None), "status_code", None)
    return {401: "sai email/mật khẩu CoreIOT",
            403: "tài khoản không có quyền Tenant (dùng tài khoản đã tạo thiết bị)",
            404: "không tìm thấy: kiểm tra tên thiết bị đúng chữ hoa/thường"}.get(code, str(exc))


def main() -> int:
    ap = argparse.ArgumentParser(description="Nghiệm thu Gateway từ phía CoreIOT")
    ap.add_argument("--url", default="https://app.coreiot.io")
    ap.add_argument("--user", required=True, help="email đăng nhập CoreIOT")
    ap.add_argument("--password", help="mật khẩu (nên bỏ trống để được hỏi khi chạy)")
    ap.add_argument("--device", default="MedBox-01")
    ap.add_argument("--sound", action="store_true", help="thử RPC testSpeaker (hộp sẽ phát loa)")
    ap.add_argument("--skip-schedule", action="store_true", help="bỏ qua bài đổi lịch")
    ap.add_argument("--wait", type=int, default=60, help="số giây chờ hộp báo scheduleVer mới")
    args = ap.parse_args()
    password = args.password or os.environ.get("COREIOT_PASSWORD") or getpass.getpass("Mật khẩu CoreIOT: ")

    r = Report("cloud_check", f"Nghiệm thu qua CoreIOT ({args.url}, thiết bị {args.device})")
    api = CoreIotApi(args.url)

    try:
        api.login(args.user, password)
        r.ok("C01", "Đăng nhập CoreIOT", mask_email(args.user))
    except Exception as exc:
        r.fail("C01", "Đăng nhập CoreIOT", http_hint(exc), "đăng nhập thử trên trình duyệt với cùng email/mật khẩu")
        return r.finish()

    try:
        dev = api.device(args.device)
        dev_id = dev["id"]["id"]
        r.ok("C02", f"Thiết bị {args.device} tồn tại", f"loại '{dev.get('type')}', id {dev_id}")
    except Exception as exc:
        r.fail("C02", f"Thiết bị {args.device} tồn tại", http_hint(exc),
               "chạy Gateway với hộp online để CoreIOT tự tạo thiết bị (Gateway gửi v1/gateway/connect)")
        return r.finish()

    # C03-C04: dữ liệu đang chảy lên
    latest = api.latest(dev_id, ["temperature", "humidity", "online", "lid"])
    now_ms = time.time() * 1000
    temp = latest.get("temperature")
    if temp and now_ms - temp["ts"] < FRESH_S * 1000:
        r.ok("C03", "Nhiệt độ mới nhất còn 'tươi' (dưới 5 phút)",
             f"{temp['value']} °C, cách đây {(now_ms - temp['ts']) / 1000:.0f} giây")
    elif temp:
        r.fail("C03", "Nhiệt độ mới nhất còn 'tươi' (dưới 5 phút)",
               f"số đo cuối cách đây {(now_ms - temp['ts']) / 60000:.0f} phút",
               "Gateway hoặc hộp đang tắt / Gateway mất kết nối CoreIOT: xem log Gateway")
    else:
        r.fail("C03", "Có telemetry nhiệt độ", "chưa từng nhận temperature",
               "chạy e2e_local để kiểm tra phần trong nhà trước")
    online = latest.get("online")
    if online and str(online["value"]).lower() == "true":
        r.ok("C04", "Telemetry online = true")
    else:
        r.fail("C04", "Telemetry online = true", f"giá trị cuối: {online}", "bật hộp; xem tin tele/<topic>/LWT")

    client = api.attributes(dev_id, "CLIENT_SCOPE", ["fwVersion", "scheduleVer"])
    if client.get("fwVersion"):
        r.ok("C05", "Client attribute fwVersion có giá trị", str(client["fwVersion"]))
    else:
        r.warn("C05", "Client attribute fwVersion có giá trị", "chưa có",
               "Gateway hỏi phiên bản (Status 2) mỗi khi hộp online; thử tắt/bật hộp")

    # C06-C08: RPC
    code, body, took = api.rpc(dev_id, "getStatus")
    if code == 200 and isinstance(body, dict) and body.get("success"):
        r.ok("C06", "RPC getStatus đi về trọn vòng", f"{took * 1000:.0f} ms; hộp online={body.get('online')}")
    else:
        r.fail("C06", "RPC getStatus đi về trọn vòng", f"HTTP {code}: {str(body)[:200]}",
               "408/504 = Gateway không trả lời: Gateway có chạy và nối CoreIOT không? Gửi RPC tới MedBox-01")
    code, body, _ = api.rpc(dev_id, "khongTonTai")
    if code == 200 and isinstance(body, dict) and body.get("error") == "unknown method":
        r.ok("C07", "RPC lạ bị từ chối rõ ràng", json.dumps(body, ensure_ascii=False))
    else:
        r.fail("C07", "RPC lạ bị từ chối rõ ràng", f"HTTP {code}: {str(body)[:200]}")
    if args.sound:
        code, body, took = api.rpc(dev_id, "testSpeaker", {"track": 1})
        if code == 200 and isinstance(body, dict) and body.get("success"):
            r.ok("C08", "RPC testSpeaker (nghe hộp kêu)", f"{took * 1000:.0f} ms")
        else:
            r.fail("C08", "RPC testSpeaker", f"HTTP {code}: {str(body)[:200]}")
    else:
        r.skip("C08", "RPC testSpeaker", "thêm --sound để thử")

    # C09-C10: đổi lịch -> Gateway đẩy xuống hộp -> hộp báo scheduleVer mới
    if args.skip_schedule:
        r.skip("C09", "Đổi lịch trên CoreIOT tới được hộp", "--skip-schedule")
        return r.finish()
    from medbox_gateway.state import DEFAULT_SCHEDULE

    shared = api.attributes(dev_id, "SHARED_SCOPE", ["schedule"])
    original = as_schedule(shared.get("schedule"))
    base = original or DEFAULT_SCHEDULE
    test_sched = shifted(base)
    ver_before = client.get("scheduleVer")
    try:
        api.set_shared(dev_id, {"schedule": test_sched})
        got = None
        t0 = time.monotonic()
        while time.monotonic() - t0 < args.wait:
            time.sleep(2)
            ver = api.attributes(dev_id, "CLIENT_SCOPE", ["scheduleVer"]).get("scheduleVer")
            if ver and ver != ver_before:
                got = ver
                break
        if got:
            r.ok("C09", "Đổi lịch trên CoreIOT tới được hộp",
                 f"scheduleVer {ver_before} -> {got} sau {time.monotonic() - t0:.0f} giây")
        else:
            r.warn("C09", "Đổi lịch trên CoreIOT tới được hộp", f"sau {args.wait} giây scheduleVer không đổi",
                   "xem log Gateway: 'Đã gửi lịch mới' là phần TV2 đã xong; nếu hộp không báo lại thì "
                   "kiểm tra file schedule.be.tpl và phần Berry của TV1")
    finally:
        try:
            api.set_shared(dev_id, {"schedule": base})
            r.ok("C10", "Trả lại lịch ban đầu", json.dumps([s["time"] for s in base]))
        except Exception as exc:
            r.fail("C10", "Trả lại lịch ban đầu", str(exc), "vào CoreIOT sửa tay shared attribute 'schedule'")
    return r.finish()


if __name__ == "__main__":
    sys.exit(main())
