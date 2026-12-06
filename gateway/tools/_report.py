"""Phần dùng chung cho các công cụ kiểm tra: in kết quả ĐẠT/LỖI và lưu báo cáo Markdown.

Mỗi kiểm tra ghi 4 thông tin:
- name   : kiểm tra cái gì
- status : PASS / FAIL / WARN / SKIP
- detail : thấy gì thực tế
- fix    : nếu lỗi thì làm gì (bỏ trống khi đạt)

Báo cáo lưu ở gateway/test-results/<thời-gian>-<tên-công-cụ>.md để đưa vào báo cáo nhóm.
"""

from __future__ import annotations

import platform
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

LABEL = {"PASS": "ĐẠT", "FAIL": "LỖI", "WARN": "CHÚ Ý", "SKIP": "BỎ QUA"}

# Windows: ép in UTF-8 để không lỗi chữ tiếng Việt khi chuyển hướng ra file
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass


@dataclass
class Item:
    code: str
    name: str
    status: str
    detail: str = ""
    fix: str = ""


class Report:
    def __init__(self, tool: str, title: str) -> None:
        self.tool = tool
        self.title = title
        self.items: list[Item] = []
        self.started = datetime.now()
        print(f"\n=== {title} ===  ({self.started:%Y-%m-%d %H:%M:%S})\n")

    def add(self, code: str, name: str, status: str, detail: str = "", fix: str = "") -> bool:
        item = Item(code, name, status, detail, fix)
        self.items.append(item)
        print(f"[{LABEL[status]:^7}] {code} {name}")
        if detail:
            print(f"          {detail}")
        if fix and status in ("FAIL", "WARN"):
            print(f"          -> Cách sửa: {fix}")
        return status == "PASS"

    def ok(self, code, name, detail=""):
        return self.add(code, name, "PASS", detail)

    def fail(self, code, name, detail="", fix=""):
        return self.add(code, name, "FAIL", detail, fix)

    def warn(self, code, name, detail="", fix=""):
        return self.add(code, name, "WARN", detail, fix)

    def skip(self, code, name, detail=""):
        return self.add(code, name, "SKIP", detail)

    def count(self, status: str) -> int:
        return sum(1 for i in self.items if i.status == status)

    @property
    def failed(self) -> bool:
        return self.count("FAIL") > 0

    def finish(self, out_dir: Path | None = None) -> int:
        """In tổng kết, lưu báo cáo; trả về mã thoát 0 (không có LỖI) hoặc 1."""
        summary = (f"{self.count('PASS')} đạt, {self.count('FAIL')} lỗi, "
                   f"{self.count('WARN')} cần chú ý, {self.count('SKIP')} bỏ qua")
        verdict = "KHÔNG ĐẠT" if self.failed else "ĐẠT"
        print(f"\nKết luận: {verdict} ({summary})")
        out_dir = out_dir or Path(__file__).resolve().parent.parent / "test-results"
        try:
            out_dir.mkdir(parents=True, exist_ok=True)
            path = out_dir / f"{self.started:%Y%m%d-%H%M%S}-{self.tool}.md"
            path.write_text(self.markdown(verdict, summary), encoding="utf-8")
            print(f"Đã lưu báo cáo: {path}")
        except OSError as exc:
            print(f"(Không lưu được báo cáo: {exc})")
        return 1 if self.failed else 0

    def markdown(self, verdict: str, summary: str) -> str:
        lines = [
            f"# {self.title}",
            "",
            f"- Thời gian: {self.started:%Y-%m-%d %H:%M:%S}",
            f"- Máy: {platform.node()} ({platform.system()} {platform.release()}, Python {platform.python_version()})",
            f"- Kết luận: **{verdict}** ({summary})",
            "",
            "| Mã | Kiểm tra | Kết quả | Chi tiết | Cách sửa |",
            "| --- | --- | --- | --- | --- |",
        ]
        for i in self.items:
            cells = [i.code, i.name, LABEL[i.status], i.detail, i.fix if i.status in ("FAIL", "WARN") else ""]
            lines.append("| " + " | ".join(c.replace("|", "\\|").replace("\n", " ") for c in cells) + " |")
        return "\n".join(lines) + "\n"
