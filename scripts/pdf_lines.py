"""Lấy từng dòng chữ kèm cỡ chữ từ PDF bằng pdfminer.six (chỉ chạy trên máy này, nhóm `ingest`).

Mỗi dòng có: trang, toạ độ, cỡ chữ chủ đạo, văn bản; chữ cỡ nhỏ (chỉ số trên) được tách riêng để
`ingest_legal.py` nhận ra dấu chú thích. Không dùng model, không sửa câu chữ: chỉ gom chữ có sẵn.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from pdfminer.high_level import extract_pages
from pdfminer.layout import LTChar, LTTextContainer, LTTextLine

# Chữ nhỏ hơn mức này (so với cỡ chữ chủ đạo của dòng) coi là chỉ số trên.
SUPERSCRIPT_MAX = 10.5
MARK_OPEN, MARK_CLOSE = "\u27e6", "\u27e7"  # ⟦ ⟧ bọc quanh số chú thích trong thân văn bản


@dataclass
class Line:
    page: int
    y: float
    x0: float
    size: float  # cỡ chữ chủ đạo (bỏ chỉ số trên)
    text: str  # đã chuẩn hoá khoảng trắng; số chú thích nằm giữa ⟦ ⟧
    lead_marker: str = ""  # nếu dòng bắt đầu bằng chỉ số trên (đầu chú thích): các chữ số đó
    marks: list[str] = field(default_factory=list)  # các nhóm số ⟦...⟧ gặp trong dòng


def _norm_spaces(s: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", s)).strip()


def _line_from_ltline(page_no: int, ln: LTTextLine) -> Line | None:
    chars = [c for c in ln if isinstance(c, LTChar)]
    big = [c for c in chars if c.size > SUPERSCRIPT_MAX and not c.get_text().isspace()]
    if not big:
        return None
    size = Counter(round(c.size, 1) for c in big).most_common(1)[0][0]
    out: list[str] = []
    run: list[str] = []
    marks: list[str] = []
    lead = ""
    seen_big = False

    def flush():
        if run:
            digits = "".join(run)
            run.clear()
            return digits
        return ""

    for c in ln:
        if not isinstance(c, LTChar):
            out.append(c.get_text() if hasattr(c, "get_text") else "")
            continue
        t = c.get_text()
        if c.size <= SUPERSCRIPT_MAX and not t.isspace():
            run.append(t)
            continue
        d = flush()
        if d:
            if seen_big:
                out.append(f"{MARK_OPEN}{d}{MARK_CLOSE}")
                marks.append(d)
            else:
                lead = d
        if not t.isspace():
            seen_big = True
        out.append(t)
    d = flush()
    if d:
        if seen_big:
            out.append(f"{MARK_OPEN}{d}{MARK_CLOSE}")
            marks.append(d)
        else:
            lead = d
    text = _norm_spaces("".join(out))
    if not text and not lead:
        return None
    return Line(page_no, ln.y1, ln.x0, size, text, lead, marks)


def read_lines(pdf: Path) -> list[Line]:
    """Mọi dòng của PDF theo thứ tự trang, rồi từ trên xuống dưới."""
    result: list[Line] = []
    for page_no, page in enumerate(extract_pages(str(pdf)), 1):
        rows: list[Line] = []
        for el in page:
            if isinstance(el, LTTextContainer):
                for ln in el:
                    if isinstance(ln, LTTextLine):
                        got = _line_from_ltline(page_no, ln)
                        if got:
                            rows.append(got)
        rows.sort(key=lambda r: (-round(r.y), r.x0))
        # Gộp các mảnh cùng một hàng (cách nhau chưa tới 2 điểm theo trục y).
        merged: list[Line] = []
        for r in rows:
            if merged and abs(merged[-1].y - r.y) < 2 and not r.lead_marker:
                prev = merged[-1]
                prev.text = _norm_spaces(prev.text + " " + r.text)
                prev.marks += r.marks
            else:
                merged.append(r)
        result.extend(merged)
    return result
