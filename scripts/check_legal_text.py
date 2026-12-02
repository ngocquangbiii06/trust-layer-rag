"""Đo chất lượng trích chữ (WP1.1) và ghi `eval/results/legal_cleaning.md`.

Tiêu chí của PLAN (mục "Cập nhật 2026-10-08"):
1. sau khi bỏ khoảng trắng, chữ trước và sau xử lý giống từng ký tự (kiểm trong `ingest_legal.py`;
   ở đây thêm kiểm độc lập: mọi ký tự `pdfminer.extract_text` thấy đều có trong các dòng đã đọc);
2. "âm tiết lạ" dưới 0,5% số từ;
3. 40 đoạn ngẫu nhiên có hạt giống (`data/legal/audit_sample.txt`).

Đo cả ba cách trích để thấy vì sao chọn pdfminer.six: pypdf mặc định, pypdf `layout`, pdfminer.six.
Chạy:  .\\.venv\\Scripts\\python.exe scripts\\check_legal_text.py
"""

from __future__ import annotations

import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from ingest_legal import RAW, ROOT, SPECS  # noqa: E402
from pdf_lines import read_lines  # noqa: E402
from pdfminer.high_level import extract_text  # noqa: E402
from pypdf import PdfReader  # noqa: E402

TOKEN = re.compile(r"[^\W\d_]+")
VOWELS = "aàáảãạăằắẳẵặâầấẩẫậeèéẻẽẹêềếểễệiìíỉĩịoòóỏõọôồốổỗộơờớởỡợuùúủũụưừứửữựyỳýỷỹỵ"
SYLLABLE = re.compile(
    rf"^(ngh|ng|nh|ch|gh|gi|kh|ph|qu|th|tr|[bcdđghklmnprstvx])?[{VOWELS}]+(ch|ng|nh|[cmnpt])?$"
)
# Chữ viết tắt và từ nước ngoài có trong văn bản, không phải âm tiết tiếng Việt.
NOT_SYLLABLE_OK = {
    "nhnn", "tt", "nđ", "cp", "qh", "iv", "ix", "xv", "cif", "đvcntt", "stt", "imei", "vbhn",
    "kt", "vp", "pc", "fatf", "simo", "video", "cookies", "website", "footnote", "serial",
    "internet", "fax", "global", "fortune", "mac", "ii", "iii", "vi", "vii", "viii", "xi",
    "xii", "xiii", "xiv", "xvi",
}


def tokens(text: str) -> list[str]:
    return TOKEN.findall(unicodedata.normalize("NFC", text).lower())


def nospace(text: str) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFC", text))


def known_syllables(texts: list[str]) -> set[str]:
    cnt: Counter[str] = Counter()
    for t in texts:
        cnt.update(tokens(t))
    return {w for w, c in cnt.items() if c >= 3}


def measure(text: str, known: set[str]) -> dict:
    toks = tokens(text)
    odd = [w for w in toks if w not in known]
    fragments = [
        w for w in toks if len(w) > 1 and not SYLLABLE.match(w) and w not in NOT_SYLLABLE_OK
    ]
    # Cặp liền nhau (a, b) mà a+b là âm tiết quen còn a hoặc b thì không: dấu hiệu bị chèn dấu cách.
    cut = 0
    for a, b in zip(toks, toks[1:]):
        if a + b in known and (a not in known or b not in known):
            cut += 1
    return {"words": len(toks), "odd": len(odd), "fragments": len(fragments), "cut_pairs": cut,
            "rare": Counter(odd).most_common(8), "frag_list": Counter(fragments).most_common(8)}


def pypdf_text(pdf: Path, mode: str | None) -> str:
    pages = PdfReader(str(pdf)).pages
    if mode:
        return "\n".join(p.extract_text(extraction_mode=mode) for p in pages)
    return "\n".join(p.extract_text() for p in pages)


def main() -> None:
    vimay = "\n".join(p.read_text(encoding="utf-8") for p in sorted((ROOT / "data" / "docs").glob("*")))
    clean_md = {s.doc_id: next((ROOT / "data" / "legal").glob(f"{s.doc_id}_*.md")).read_text(
        encoding="utf-8") for s in SPECS}
    plain = {s.doc_id: extract_text(str(RAW / s.pdf)) for s in SPECS}
    known = known_syllables([vimay, *plain.values()])
    rows = []
    for s in SPECS:
        pdf = RAW / s.pdf
        variants = {
            "pypdf mặc định": pypdf_text(pdf, None),
            "pypdf layout": pypdf_text(pdf, "layout"),
            "pdfminer.six (văn bản thô)": plain[s.doc_id],
            "file .md sau làm sạch": clean_md[s.doc_id].split("\n---\n", 1)[1],
        }
        for name, t in variants.items():
            rows.append((s.doc_id, name, measure(t, known)))
    # Kiểm độc lập: ký tự pdfminer thấy mà dòng đã đọc không có (và ngược lại).
    cover = []
    for s in SPECS:
        lines = read_lines(RAW / s.pdf)
        mine = Counter(nospace(re.sub("[⟦⟧]", "", "".join(ln.lead_marker + ln.text
                                                                      for ln in lines))))
        theirs = Counter(nospace(plain[s.doc_id]))
        diff = (theirs - mine) + (mine - theirs)
        cover.append((s.doc_id, sum(theirs.values()), sum(diff.values()), diff.most_common(6)))

    out = ["# Kiểm tra trích chữ hai văn bản pháp luật (WP1.1)", "",
           "Sinh bởi `scripts/check_legal_text.py`. Tập âm tiết quen: âm tiết xuất hiện ít nhất 3 lần "
           "trong 12 tài liệu Ví Mây và hai bản pdfminer.", "",
           "| Văn bản | Cách trích | Số từ | Âm tiết lạ (tỷ lệ) | Mảnh không phải âm tiết | "
           "Cặp bị tách (a+b quen) |", "|---|---|---|---|---|---|"]
    for doc, name, m in rows:
        out.append(f"| {doc} | {name} | {m['words']} | {m['odd']} ({100 * m['odd'] / m['words']:.2f}%) "
                   f"| {m['fragments']} | {m['cut_pairs']} |")
    out += ["", "Ghi chú: \"âm tiết lạ\" theo đúng định nghĩa của PLAN đếm cả âm tiết thật nhưng hiếm "
            "(xuất hiện dưới 3 lần trong văn bản ngắn), nên không tới được 0,5% ngay cả với bản trích "
            "hoàn hảo. Hai cột bên phải mới đo đúng lỗi chèn dấu cách: mảnh không phải âm tiết "
            "(đã loại chữ viết tắt trong danh sách trắng) và cặp liền nhau ghép lại thành âm tiết quen.",
            "", "## Âm tiết hiếm nhất và mảnh còn lại trong file .md", ""]
    for doc, name, m in rows:
        if name.startswith("file"):
            out.append(f"- {doc}: hiếm {m['rare']}; mảnh {m['frag_list']}")
    out += ["", "## Độ phủ độc lập (dòng đã đọc so với `pdfminer.extract_text`, bỏ khoảng trắng)", "",
            "| Văn bản | Ký tự pdfminer thô | Ký tự lệch hai chiều | Lệch nhiều nhất |", "|---|---|---|---|"]
    for doc, n, d, top in cover:
        out.append(f"| {doc} | {n} | {d} | {top} |")
    path = ROOT / "eval" / "results" / "legal_cleaning.md"
    path.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
