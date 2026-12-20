"""OTA firmware và nạp lại lịch uống thuốc (T14).

fw_state theo quy ước CoreIOT: DOWNLOADING -> DOWNLOADED -> VERIFIED -> UPDATING -> UPDATED | FAILED.
CoreIOT (ThingsBoard) đọc fw_state, fw_error, current_fw_title, current_fw_version từ TELEMETRY,
không phải attribute: dashboard OTA chỉ hiện tiến trình khi gửi đúng loại.
"""

from __future__ import annotations

import hashlib
import logging
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import requests

from medbox_gateway import tasmota_adapter as ta
from medbox_gateway.state import parse_schedule, schedule_version

log = logging.getLogger(__name__)

DEFAULT_TEMPLATE = Path(__file__).resolve().parents[2] / "firmware" / "berry" / "schedule.be.tpl"


class _QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):
        log.info("HTTP OTA: " + fmt, *args)


class Ota:
    def __init__(self, cfg, bus, link, state, store) -> None:
        http = cfg.http
        paths = getattr(cfg, "paths", {}) or {}
        self.bus, self.link, self.state, self.store = bus, link, state, store
        self.public_ip = http.get("public_ip", "127.0.0.1")
        self.fw_port = int(http.get("fw_port", 8000))
        self.fw_dir = Path(paths.get("fw_dir", "fw")).resolve()
        self.fw_dir.mkdir(parents=True, exist_ok=True)
        self.template = Path(paths.get("schedule_template", DEFAULT_TEMPLATE))
        self._busy: set[str] = set()
        self._lock = threading.Lock()

    # ---------- Phục vụ file cho hộp tải ----------
    def serve_files(self) -> None:
        handler = partial(_QuietHandler, directory=str(self.fw_dir))
        server = ThreadingHTTPServer(("0.0.0.0", self.fw_port), handler)
        threading.Thread(target=server.serve_forever, daemon=True, name="ota-http").start()
        log.info("Phục vụ file OTA tại http://%s:%s/ (thư mục %s)", self.public_ip, self.fw_port, self.fw_dir)

    def url_for(self, filename: str) -> str:
        return f"http://{self.public_ip}:{self.fw_port}/{filename}"

    # ---------- Firmware ----------
    def report(self, dev, state: str, **extra) -> None:
        values = {"fw_state": state, **{k: v for k, v in extra.items() if v is not None}}
        log.info("OTA %s: %s %s", dev.name, state, extra or "")
        self.link.send_telemetry(dev.name, values)
        self.store.save_event(dev.name, "ota", values)

    def in_dose_window(self, dev) -> bool:
        return any(s["status"] == "pending" for s in dev.dose.slots(dev.schedule, dev.window_min))

    def download(self, url: str, path: Path) -> None:
        with requests.get(url, stream=True, timeout=30) as r:
            r.raise_for_status()
            with open(path, "wb") as f:
                for chunk in r.iter_content(64 * 1024):
                    f.write(chunk)

    @staticmethod
    def sha256_of(path: Path) -> str:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(64 * 1024), b""):
                h.update(chunk)
        return h.hexdigest().lower()

    @staticmethod
    def verify_checksum(path: Path, sha256: str) -> bool:
        return Ota.sha256_of(path) == sha256.strip().lower()

    @staticmethod
    def is_new_firmware(cur: str | None, cur_build: str | None, version: str,
                        old_version: str | None, old_build: str | None) -> bool:
        """Hộp đã chạy firmware mới chưa?

        Bản build lại từ cùng phiên bản Tasmota vẫn báo cùng số phiên bản (vd 14.3.0), nên so thêm
        BuildDateTime. Chưa biết phiên bản/bản build cũ thì chỉ tin khi khớp đúng phiên bản đích.
        """
        if not cur:
            return False
        if cur == version or cur.startswith(version):
            return True
        if old_build and cur_build and cur_build != old_build:
            return True
        return bool(old_version) and cur != old_version

    def wait_for_version(self, dev, old_version: str | None, old_build: str | None, version: str,
                         timeout: int = 300, poll: float = 10) -> bool:
        """Hỏi Status 2 định kỳ tới khi hộp báo firmware mới, hoặc hết giờ."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            time.sleep(poll)
            if not dev.online:
                continue  # đang khởi động lại
            self.bus.send(dev.topic, ta.cmd_status_fw())
            time.sleep(3)
            if self.is_new_firmware(dev.fw_version, dev.fw_build, version, old_version, old_build):
                return True
        return False

    def handle_fw_update(self, dev, url: str, version: str, sha256: str | None,
                         title: str = "medbox-tasmota") -> None:
        """Tải -> kiểm SHA-256 -> phục vụ qua HTTP -> ra lệnh Upgrade -> chờ hộp lên bản mới."""
        with self._lock:
            if dev.name in self._busy:
                log.warning("OTA %s đang chạy, bỏ qua yêu cầu mới", dev.name)
                return
            self._busy.add(dev.name)
        try:
            if self.in_dose_window(dev):
                return self.report(dev, "FAILED", fw_error="dose window")
            fname = f"{dev.topic}-{version}.bin".replace("/", "_")
            path = self.fw_dir / fname
            self.report(dev, "DOWNLOADING")
            try:
                self.download(url, path)
            except requests.RequestException as exc:
                return self.report(dev, "FAILED", fw_error=f"download: {exc}")
            self.report(dev, "DOWNLOADED")
            if sha256:
                if not self.verify_checksum(path, sha256):
                    path.unlink(missing_ok=True)
                    return self.report(dev, "FAILED", fw_error="checksum mismatch")
            else:
                # Gói external URL: CoreIOT không gửi checksum -> ghi SHA-256 của file vào log để đối chiếu
                log.warning("OTA %s: gói không có checksum, bỏ qua kiểm tra. SHA-256 file tải về: %s",
                            dev.name, self.sha256_of(path))
            self.report(dev, "VERIFIED")
            old, old_build = dev.fw_version, dev.fw_build
            self.bus.send(dev.topic, ta.cmd_upgrade(self.url_for(fname)))
            self.report(dev, "UPDATING")
            if self.wait_for_version(dev, old, old_build, version):
                self.report(dev, "UPDATED", current_fw_title=title, current_fw_version=dev.fw_version)
            else:
                self.report(dev, "FAILED", fw_error="timeout: hộp không lên phiên bản mới sau 5 phút")
        finally:
            with self._lock:
                self._busy.discard(dev.name)

    def on_fw_attributes(self, dev, attrs: dict) -> None:
        """CoreIOT gán OTA package: nhận fw_title, fw_version, fw_checksum(_algorithm), fw_url."""
        url = attrs.get("fw_url")
        if not url:
            return self.report(dev, "FAILED", fw_error="thiếu fw_url: tạo package bằng 'Use external URL' "
                                                       "hoặc dùng RPC fwUpdate")
        checksum = attrs.get("fw_checksum") or None
        algo = str(attrs.get("fw_checksum_algorithm", "SHA256")).upper().replace("-", "")
        if checksum and algo != "SHA256":
            return self.report(dev, "FAILED", fw_error=f"chỉ hỗ trợ SHA256, nhận {algo}")
        threading.Thread(target=self.handle_fw_update, daemon=True, name="ota",
                         args=(dev, url, str(attrs.get("fw_version")), checksum,
                               str(attrs.get("fw_title", "medbox-tasmota")))).start()

    # ---------- Lịch uống thuốc ----------
    def build_schedule_script(self, schedule, ver: str) -> str:
        """Điền danh sách liều và phiên bản vào file mẫu schedule.be.tpl (của TV1).

        Lịch rỗng/sai dạng -> ValueError (không bao giờ tạo script không có liều nào).
        """
        rows = []
        for s in parse_schedule(schedule):
            hh, mm = s["time"].split(":")
            rows.append(f'{{"slot": "{s["slot"]}", "h": {int(hh)}, "m": {int(mm)}, "track": {s["track"]}}}')
        out = []
        for line in self.template.read_text(encoding="utf-8").splitlines():
            if not line.lstrip().startswith("#"):  # không đụng vào dòng chú thích của file mẫu
                line = line.replace("{{VER}}", ver).replace("{{ROWS}}", ",\n  ".join(rows))
            out.append(line)
        return "\n".join(out) + "\n"

    def push_schedule(self, dev) -> bool:
        """Ghi schedule.be vào thư mục OTA; hộp online thì ra lệnh tải + nạp lại ngay.

        Hộp offline: file vẫn được ghi, Gateway đẩy lại khi hộp báo scheduleVer khác (xem
        Gateway.ensure_box_schedule). Trả về False nếu không tạo được script.
        """
        if not self.template.exists():
            log.error("Không thấy file mẫu %s – cần file của TV1", self.template)
            return False
        try:
            ver = schedule_version(dev.shared.get("schedule"))
            script = self.build_schedule_script(dev.shared.get("schedule"), ver)
        except ValueError as exc:
            log.error("Không đẩy lịch cho %s: %s", dev.name, exc)
            return False
        fname = f"schedule-{dev.topic}.be"
        (self.fw_dir / fname).write_text(script, encoding="utf-8")
        if dev.online:
            self.bus.send(dev.topic, ta.cmd_fetch_script(self.url_for(fname)))
            dev.last_push = (ver, time.time())
            log.info("Đã gửi lịch %s cho %s", ver, dev.name)
        else:
            log.info("Hộp %s offline, lịch %s sẽ được đẩy khi hộp online lại", dev.name, ver)
        self.store.save_event(dev.name, "schedule_push", {"ver": ver, "sent": dev.online})
        return True

    def on_schedule_ver(self, dev, ver: str) -> None:
        dev.schedule_ver = ver
        self.link.send_attributes(dev.name, {"scheduleVer": ver})