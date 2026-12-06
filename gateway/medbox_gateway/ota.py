"""OTA firmware và nạp lại lịch uống thuốc (T14).

fw_state theo quy ước CoreIOT: DOWNLOADING -> DOWNLOADED -> VERIFIED -> UPDATING -> UPDATED | FAILED
"""

from __future__ import annotations

import hashlib
import logging
import threading
import time
from datetime import datetime
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import requests

from medbox_gateway import tasmota_adapter as ta
from medbox_gateway.state import parse_schedule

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
        attrs = {"fw_state": state, **{k: v for k, v in extra.items() if v is not None}}
        log.info("OTA %s: %s %s", dev.name, state, extra or "")
        self.link.send_attributes(dev.name, attrs)
        self.store.save_event(dev.name, "ota", attrs)

    def in_dose_window(self, dev) -> bool:
        return any(s["status"] == "pending" for s in dev.dose.slots(dev.schedule, dev.window_min))

    def download(self, url: str, path: Path) -> None:
        with requests.get(url, stream=True, timeout=30) as r:
            r.raise_for_status()
            with open(path, "wb") as f:
                for chunk in r.iter_content(64 * 1024):
                    f.write(chunk)

    @staticmethod
    def verify_checksum(path: Path, sha256: str) -> bool:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(64 * 1024), b""):
                h.update(chunk)
        return h.hexdigest().lower() == sha256.strip().lower()

    def wait_for_version(self, dev, old_version: str | None, version: str, timeout: int = 300) -> bool:
        """Chờ hộp khởi động lại (LWT Offline -> Online) rồi hỏi Status 2 và so phiên bản."""
        deadline = time.time() + timeout
        went_offline = False
        while time.time() < deadline:
            if not dev.online:
                went_offline = True
            if went_offline and dev.online:
                self.bus.send(dev.topic, ta.cmd_status_fw())
                time.sleep(3)
                cur = dev.fw_version
                if cur and (cur == version or cur.startswith(version) or cur != old_version):
                    return True
            time.sleep(2)
        return False

    def handle_fw_update(self, dev, url: str, version: str, sha256: str, title: str = "medbox-tasmota") -> None:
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
            self.report(dev, "DOWNLOADING", fw_title=title, fw_version=version)
            try:
                self.download(url, path)
            except requests.RequestException as exc:
                return self.report(dev, "FAILED", fw_error=f"download: {exc}")
            self.report(dev, "DOWNLOADED")
            if not self.verify_checksum(path, sha256):
                path.unlink(missing_ok=True)
                return self.report(dev, "FAILED", fw_error="checksum mismatch")
            self.report(dev, "VERIFIED")
            old = dev.fw_version
            self.bus.send(dev.topic, ta.cmd_upgrade(self.url_for(fname)))
            self.report(dev, "UPDATING")
            if self.wait_for_version(dev, old, version):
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
        algo = str(attrs.get("fw_checksum_algorithm", "SHA256")).upper().replace("-", "")
        if algo != "SHA256":
            return self.report(dev, "FAILED", fw_error=f"chỉ hỗ trợ SHA256, nhận {algo}")
        threading.Thread(target=self.handle_fw_update, daemon=True, name="ota",
                         args=(dev, url, str(attrs.get("fw_version")), str(attrs.get("fw_checksum")),
                               str(attrs.get("fw_title", "medbox-tasmota")))).start()

    # ---------- Lịch uống thuốc ----------
    def build_schedule_script(self, schedule, ver: str) -> str:
        """Điền danh sách liều và phiên bản vào file mẫu schedule.be.tpl (của TV1)."""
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
        """Ghi schedule.be vào thư mục OTA và ra lệnh cho hộp tải + nạp lại."""
        if not self.template.exists():
            log.error("Không thấy file mẫu %s – cần file của TV1", self.template)
            return False
        ver = datetime.now().strftime("%Y%m%d-%H%M%S")
        fname = f"schedule-{dev.topic}.be"
        (self.fw_dir / fname).write_text(self.build_schedule_script(dev.shared.get("schedule"), ver), encoding="utf-8")
        if dev.online:
            self.bus.send(dev.topic, ta.cmd_fetch_script(self.url_for(fname)))
            log.info("Đã gửi lịch mới %s cho %s", ver, dev.name)
        else:
            log.info("Hộp %s offline, lịch %s sẽ được đẩy khi online", dev.name, ver)
        self.store.save_event(dev.name, "schedule_push", {"ver": ver})
        return True

    def on_schedule_ver(self, dev, ver: str) -> None:
        dev.schedule_ver = ver
        self.link.send_attributes(dev.name, {"scheduleVer": ver})
