"""OTA firmware và nạp lại lịch uống thuốc (T14).

fw_state theo quy ước CoreIOT: DOWNLOADING -> DOWNLOADED -> VERIFIED -> UPDATING -> UPDATED | FAILED
"""

from __future__ import annotations

from pathlib import Path

FW_DIR = Path("fw")
SCHEDULE_TEMPLATE = Path(__file__).resolve().parents[2] / "firmware" / "berry" / "schedule.be.tpl"


class Ota:
    def __init__(self, cfg, bus, link, state) -> None:
        self.cfg = cfg
        self.bus = bus
        self.link = link
        self.state = state

    # ---------- Firmware ----------

    def handle_fw_update(self, device, url: str, version: str, sha256: str) -> None:
        """Hàm chính: kiểm tra cửa sổ uống thuốc -> download -> verify -> gửi Upgrade -> chờ."""
        raise NotImplementedError

    def download(self, url: str, path: Path) -> None:
        """Tải file theo luồng (stream) về FW_DIR."""
        raise NotImplementedError

    def verify_checksum(self, path: Path, sha256: str) -> bool:
        """So SHA-256 của file với giá trị CoreIOT gửi xuống."""
        raise NotImplementedError

    def serve_files(self) -> None:
        """HTTP server port fw_port phục vụ FW_DIR cho hộp tải (chỉ trong LAN)."""
        raise NotImplementedError

    def wait_for_version(self, device, version: str, timeout: int = 300) -> bool:
        """Chờ LWT Offline -> Online, gửi Status 2, so phiên bản."""
        raise NotImplementedError

    def report(self, device, state: str, **extra) -> None:
        """Gửi client attribute fw_state (kèm fw_error, current_fw_version) lên CoreIOT."""
        raise NotImplementedError

    def in_dose_window(self, device) -> bool:
        """True nếu đang có liều pending – khi đó từ chối OTA."""
        raise NotImplementedError

    # ---------- Lịch uống thuốc ----------

    def on_schedule_changed(self, device, schedule: list[dict]) -> None:
        """Gọi khi shared attribute 'schedule' đổi: build_schedule_script rồi push_schedule."""
        raise NotImplementedError

    def build_schedule_script(self, schedule: list[dict], ver: str) -> str:
        """Đọc SCHEDULE_TEMPLATE, thay {{VER}} và {{ROWS}} bằng dữ liệu lịch."""
        raise NotImplementedError

    def push_schedule(self, device) -> None:
        """Ghi schedule.be vào FW_DIR, gửi lệnh tải + nạp lại xuống hộp."""
        raise NotImplementedError

    def on_schedule_ver(self, device, ver: str) -> None:
        """Nhận scheduleVer từ hộp, đẩy lên CoreIOT để xác nhận."""
        raise NotImplementedError
