"""Kiểm tra môi trường trước khi chạy Gateway (chạy khi Gateway ĐANG TẮT).

Cách chạy (trong thư mục gateway, đã activate .venv):
    python tools/selfcheck.py
    python tools/selfcheck.py --medbox-password <mat-khau-medbox>   # kiểm tra luôn tài khoản của hộp

Công cụ không sửa gì trên máy, chỉ đọc và thử kết nối. Mỗi dòng LỖI kèm cách sửa.
"""

from __future__ import annotations

import argparse
import importlib
import os
import socket
import sys
import tempfile
import threading
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _report import Report  # noqa: E402

MIN_PY = (3, 11)
PACKAGES = [("paho.mqtt.client", "paho-mqtt"), ("flask", "flask"), ("apscheduler", "apscheduler"),
            ("requests", "requests"), ("yaml", "pyyaml"), ("medbox_gateway", "medbox-gateway (chính dự án)")]


# ---------- các hàm nhỏ, tách riêng để test được ----------

def python_ok(version: tuple[int, int]) -> bool:
    return tuple(version[:2]) >= MIN_PY


def template_problems(text: str) -> list[str]:
    """Trả về danh sách chỗ thiếu trong file mẫu lịch của TV1."""
    body = "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("#"))
    return [m for m in ("{{VER}}", "{{ROWS}}") if m not in body]


def is_placeholder(value) -> bool:
    return not value or "<" in str(value)


def local_ips() -> set[str]:
    """Các địa chỉ IPv4 của máy này (không gửi gói tin nào ra ngoài)."""
    ips: set[str] = set()
    try:
        ips.update(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        pass
    try:  # mẹo: "kết nối" UDP chỉ để hệ điều hành chọn card mạng, không gửi gì
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            ips.add(s.getsockname()[0])
    except OSError:
        pass
    return {ip for ip in ips if not ip.startswith("127.")}


def port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(("0.0.0.0", port))
            return True
        except OSError:
            return False


def tcp_open(host: str, port: int, timeout: float = 3.0) -> str | None:
    """None nếu mở được kết nối TCP, ngược lại trả về mô tả lỗi."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return None
    except OSError as exc:
        return str(exc)


def mqtt_login(host: str, port: int, user: str, password: str, timeout: float = 8.0) -> tuple[bool, str]:
    """Thử đăng nhập MQTT. Trả về (thành công?, mô tả)."""
    import paho.mqtt.client as mqtt

    done = threading.Event()
    result: dict = {}

    def on_connect(client, userdata, flags, reason_code, properties):
        result["rc"] = reason_code
        done.set()

    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"selfcheck-{os.getpid()}")
    c.username_pw_set(user, password)
    c.on_connect = on_connect
    try:
        c.connect(host, port, keepalive=30)
    except OSError as exc:
        return False, f"không mở được kết nối: {exc}"
    c.loop_start()
    done.wait(timeout)
    c.disconnect()
    c.loop_stop()
    if "rc" not in result:
        return False, f"không nhận được trả lời sau {timeout:.0f} giây"
    rc = result["rc"]
    return (not rc.is_failure), str(rc)


# ---------- chương trình chính ----------

def main() -> int:
    ap = argparse.ArgumentParser(description="Kiểm tra môi trường Gateway")
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--medbox-password", help="mật khẩu tài khoản medbox để thử đăng nhập như hộp")
    ap.add_argument("--skip-cloud", action="store_true", help="không thử kết nối CoreIOT")
    args = ap.parse_args()
    r = Report("selfcheck", "Kiểm tra môi trường Gateway")

    # S01 Python
    v = sys.version_info
    if python_ok((v.major, v.minor)):
        r.ok("S01", "Phiên bản Python", f"{v.major}.{v.minor}.{v.micro}")
    else:
        r.fail("S01", "Phiên bản Python", f"đang dùng {v.major}.{v.minor}, cần >= 3.11",
               "cài Python 3.12 từ python.org, tạo lại .venv")

    # S02 thư viện
    missing = []
    for mod, pkg in PACKAGES:
        try:
            importlib.import_module(mod)
        except ImportError:
            missing.append(pkg)
    if missing:
        r.fail("S02", "Đủ thư viện", "thiếu: " + ", ".join(missing),
               'activate .venv rồi chạy: pip install -e ".[dev]"')
    else:
        r.ok("S02", "Đủ thư viện", f"{len(PACKAGES)} gói")
    in_venv = sys.prefix != getattr(sys, "base_prefix", sys.prefix)
    if not in_venv:
        r.warn("S03", "Đang chạy trong .venv", "đang dùng Python chung của máy",
               r"chạy .venv\Scripts\activate trước (dòng lệnh phải có chữ (.venv))")
    else:
        r.ok("S03", "Đang chạy trong .venv", sys.prefix)

    # S04 múi giờ
    try:
        from zoneinfo import ZoneInfo
        now_vn = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh"))
        drift_h = abs((now_vn.replace(tzinfo=None) - datetime.now()).total_seconds()) / 3600
        detail = f"giờ Việt Nam: {now_vn:%H:%M}, giờ máy: {datetime.now():%H:%M}"
        if drift_h > 0.1:
            r.warn("S04", "Múi giờ", detail, "Gateway vẫn nhắc đúng giờ VN, nhưng nên chỉnh múi giờ Windows về UTC+7")
        else:
            r.ok("S04", "Múi giờ", detail)
    except Exception as exc:  # thiếu tzdata trên Windows
        r.fail("S04", "Múi giờ", f"không đọc được Asia/Ho_Chi_Minh ({exc})", "pip install tzdata")

    # S05 config
    if missing:
        r.skip("S05", "Đọc config.yaml", "thiếu thư viện")
        return r.finish()
    from medbox_gateway.config import load_config
    try:
        cfg = load_config(args.config)
        boxes = ", ".join(f"{d.name}/{d.topic}" for d in cfg.devices)
        r.ok("S05", "Đọc config.yaml", f"{len(cfg.devices)} hộp: {boxes}")
    except Exception as exc:
        r.fail("S05", "Đọc config.yaml", str(exc), "copy config.example.yaml config.yaml rồi điền đủ; kiểm tra thụt lề")
        return r.finish()

    lm, http = cfg.local_mqtt, cfg.http
    if is_placeholder(lm.get("password")):
        r.fail("S06", "Mật khẩu MQTT của gateway đã điền", "local_mqtt.password vẫn là chữ giữ chỗ",
               "điền mật khẩu đã đặt bằng mosquitto_passwd")
    else:
        r.ok("S06", "Mật khẩu MQTT của gateway đã điền")

    # S07 IP công bố cho hộp
    ips = local_ips()
    pub = str(http.get("public_ip", ""))
    if pub in ips:
        r.ok("S07", "http.public_ip là IP của máy này", pub)
    else:
        r.warn("S07", "http.public_ip là IP của máy này", f"config ghi {pub}, máy đang có {sorted(ips) or 'không rõ'}",
               "sửa public_ip theo ipconfig; nếu IP hay đổi, đặt DHCP Reservation trên router")

    # S08-S09 cổng
    for code, key, default in (("S08", "ui_port", 5000), ("S09", "fw_port", 8000)):
        port = int(http.get(key, default))
        if port_free(port):
            r.ok(code, f"Cổng {port} ({key}) còn trống")
        else:
            r.warn(code, f"Cổng {port} ({key}) còn trống", "đang có chương trình khác dùng",
                   "nếu Gateway đang chạy thì bình thường; nếu không, đổi cổng trong config.yaml")

    # S10-S12 Mosquitto
    host, port = lm.get("host", "127.0.0.1"), int(lm.get("port", 1883))
    err = tcp_open(host, port)
    if err:
        r.fail("S10", f"Mosquitto đang chạy ở {host}:{port}", err,
               "nháy đúp deploy\\windows\\run_mosquitto.bat và giữ cửa sổ đó mở; "
                   "nếu nó tự tắt, đọc dòng Error trong cửa sổ")
    else:
        r.ok("S10", f"Mosquitto đang chạy ở {host}:{port}")
        ok, why = mqtt_login(host, port, lm.get("user", ""), str(lm.get("password", "")))
        if ok:
            r.ok("S11", f"Đăng nhập Mosquitto bằng user '{lm.get('user')}'", why)
        else:
            r.fail("S11", f"Đăng nhập Mosquitto bằng user '{lm.get('user')}'", why,
                   "sai mật khẩu: chạy lại setup_mosquitto.bat, rồi tắt và mở lại run_mosquitto.bat")
        ok_anon, why_anon = mqtt_login(host, port, "", "")
        if ok_anon:
            r.warn("S12", "Mosquitto từ chối người không có tài khoản", "đăng nhập ẩn danh VẪN được",
                   "medbox-mosquitto\\mosquitto.conf phải có allow_anonymous false; mở lại run_mosquitto.bat")
        else:
            r.ok("S12", "Mosquitto từ chối người không có tài khoản", why_anon)
        if args.medbox_password:
            ok, why = mqtt_login(host, port, "medbox", args.medbox_password)
            if ok:
                r.ok("S13", "Đăng nhập bằng tài khoản medbox (như hộp)", why)
            else:
                r.fail("S13", "Đăng nhập bằng tài khoản medbox (như hộp)", why,
                       "chạy lại setup_mosquitto.bat, rồi tắt và mở lại run_mosquitto.bat")
        else:
            r.skip("S13", "Đăng nhập bằng tài khoản medbox", "thêm --medbox-password để kiểm tra")
        if pub and pub in ips:
            err = tcp_open(pub, port)
            if err:
                r.fail("S14", f"Mosquitto nhận kết nối qua IP LAN {pub}", err,
                       "medbox-mosquitto\\mosquitto.conf phải có dòng: listener 1883 0.0.0.0")
            else:
                r.ok("S14", f"Mosquitto nhận kết nối qua IP LAN {pub}")
        else:
            r.skip("S14", "Mosquitto nhận kết nối qua IP LAN", "public_ip chưa đúng (xem S07)")

    # S15-S16 CoreIOT
    ch, cp = cfg.coreiot.get("host", "app.coreiot.io"), int(cfg.coreiot.get("port", 1883))
    if args.skip_cloud:
        r.skip("S15", "Kết nối CoreIOT", "--skip-cloud")
    else:
        err = tcp_open(ch, cp, timeout=6)
        if err:
            r.fail("S15", f"Mở được {ch}:{cp}", err, "kiểm tra Internet; mạng trường/công ty có thể chặn cổng 1883")
        else:
            r.ok("S15", f"Mở được {ch}:{cp}")
            ok, why = mqtt_login(ch, cp, str(cfg.coreiot["token"]), "")
            if ok:
                r.ok("S16", "Token HomeGateway-01 được CoreIOT chấp nhận", why)
            else:
                r.fail("S16", "Token HomeGateway-01 được CoreIOT chấp nhận", why,
                       "copy lại access token của HomeGateway-01; kiểm tra đã bật 'Is gateway'")

    # S17 file mẫu lịch của TV1
    tpl = Path(cfg.paths.get("schedule_template", ""))
    if not tpl.is_file():
        r.warn("S17", "Có file mẫu lịch schedule.be.tpl", f"không thấy {tpl}",
               "file của TV1 (firmware/berry). Thiếu thì Gateway vẫn nhắc dự phòng nhưng không đẩy lịch xuống hộp")
    else:
        miss = template_problems(tpl.read_text(encoding="utf-8"))
        if miss:
            r.warn("S17", "Có file mẫu lịch schedule.be.tpl", "thiếu " + ", ".join(miss) + " ngoài dòng chú thích",
                   "nhờ TV1 thêm {{VER}} và {{ROWS}} vào file mẫu")
        else:
            r.ok("S17", "Có file mẫu lịch schedule.be.tpl", str(tpl))

    # S18 thư mục ghi được
    targets = {"fw_dir": Path(cfg.paths.get("fw_dir", "fw")),
               "db_path": Path(cfg.storage.get("db_path", "gateway.db")).resolve().parent}
    bad = []
    for name, d in targets.items():
        try:
            d.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=d):
                pass
        except OSError as exc:
            bad.append(f"{name}={d} ({exc})")
    if bad:
        r.fail("S18", "Ghi được thư mục dữ liệu", "; ".join(bad),
               "đặt dự án ở thư mục của bạn, không trong Program Files")
    else:
        r.ok("S18", "Ghi được thư mục dữ liệu", ", ".join(str(d) for d in targets.values()))

    return r.finish()


if __name__ == "__main__":
    sys.exit(main())
