"""Làm sạch hai văn bản pháp luật trong `data/legal/raw/` thành file `.md` có cấu trúc.

Chỉ chạy trên máy này (cần nhóm `ingest`: pdfminer.six). Ứng dụng và test chỉ đọc file `.md` đã sạch.
Không dùng model: chữ đi từ PDF ra file bằng code, chỉ bỏ (tiêu đề trang, số trang, chữ ký, phụ lục) và
nối dòng. Chú thích sửa đổi của văn bản hợp nhất KHÔNG bị vứt: tách khỏi thân văn bản rồi gắn vào đúng
Điều/Khoản/Điểm bằng dòng bắt đầu bằng `@@ ` (xem `data/legal/SOURCES.md`).

Chạy:  .\\.venv\\Scripts\\python.exe scripts\\ingest_legal.py
"""

from __future__ import annotations

import hashlib
import random
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from pdf_lines import MARK_CLOSE, MARK_OPEN, Line, read_lines  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "legal" / "raw"
OUT = ROOT / "data" / "legal"
DOWNLOAD_DATE = "2026-10-04"

RE_CHUONG = re.compile(r"^Chương\s+([IVXLCDM]+)\b")
RE_MUC = re.compile(r"^Mục\s+(\d+)\b")
RE_DIEU = re.compile(r"^Điều\s+(\d+[a-zđ]?)\.\s+\S")
RE_KHOAN = re.compile(r"^(\d+[a-z]?)\.\s+\S")
RE_DIEM = re.compile(r"^([a-zđ])\)\s+\S")
RE_TIEU_DIEM = re.compile(r"^\(([ivx]+)\)\s+\S")
RE_GACH = re.compile(r"^-\s+\S")
RE_MARK = re.compile(re.escape(MARK_OPEN) + r"([\d,\s]+)" + re.escape(MARK_CLOSE))
RE_DATE_VN = re.compile(r"(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{4})")


@dataclass
class DocSpec:
    doc_id: str
    pdf: str
    slug: str
    top_cut: float  # dòng cao hơn mức này (y lớn hơn) là tiêu đề/số trang
    nguon_url: str
    so_hieu_fallback: str = ""


SPECS = [
    DocSpec(
        "L91",
        "L91_91-2025-QH15.pdf",
        "bao-ve-du-lieu-ca-nhan",
        780.0,
        "Công báo số 971+972 ngày 24-7-2025 (congbao.chinhphu.vn); URL tải chính xác không được "
        "ghi lại lúc tải",
    ),
    DocSpec(
        "V76",
        "V76_76-vbhn-nhnn.pdf",
        "trung-gian-thanh-toan",
        800.0,
        "https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/7/76-vbhn-nhnn.signed.pdf",
        "76/VBHN-NHNN",
    ),
]


def iso(d: str) -> str:
    m = RE_DATE_VN.search(d)
    assert m, d
    return f"{int(m[3]):04d}-{int(m[2]):02d}-{int(m[1]):02d}"


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


@dataclass
class Para:
    text: str
    marks: list[str] = field(default_factory=list)
    kind: str = "text"  # chuong | muc | dieu | khoan | diem | tieu_diem | gach | text
    page: int = 0


def classify(text: str) -> str:
    for kind, rx in (
        ("chuong", RE_CHUONG),
        ("muc", RE_MUC),
        ("dieu", RE_DIEU),
        ("khoan", RE_KHOAN),
        ("diem", RE_DIEM),
        ("tieu_diem", RE_TIEU_DIEM),
        ("gach", RE_GACH),
    ):
        if rx.match(text):
            return kind
    return "text"


def split_body_and_notes(lines: list[Line], spec: DocSpec) -> tuple[list[Line], list[Line]]:
    """Thân văn bản (cỡ chữ lớn) và dòng chú thích cuối trang (cỡ nhỏ hơn)."""
    body, notes = [], []
    for ln in lines:
        if ln.y > spec.top_cut or ln.text.isdigit():  # tiêu đề trang, số trang
            continue
        if ln.size >= 13.0 and not ln.lead_marker:
            body.append(ln)
        else:
            notes.append(ln)
    return body, notes


def cut_body(body: list[Line], spec: DocSpec) -> tuple[list[Line], list[Line]]:
    """Cắt từ dòng 'Chương I' tới trước phần kết (phụ lục, chữ ký). Trả (giữ lại, đã bỏ phía sau)."""
    start = next(i for i, ln in enumerate(body) if RE_CHUONG.match(ln.text))
    if spec.doc_id == "V76":
        end = next(i for i, ln in enumerate(body) if ln.text.startswith("Phụ lục số"))
    else:
        end = next(i for i, ln in enumerate(body) if ln.text.startswith("Luật này được Quốc hội"))
    return body[start:end], body[end:]


def build_paragraphs(body: list[Line]) -> list[Para]:
    """Gom dòng thành đoạn. Đoạn mới bắt đầu ở dòng có nhãn (Chương/Mục/Điều/khoản/điểm) hoặc dòng
    thụt vào so với lề trái; dòng sát lề là phần ngắt dòng của đoạn trước. Tên chương/mục ở dòng sau
    dòng 'Chương'/'Mục' được nối vào dòng đó."""
    margin = min(ln.x0 for ln in body)
    paras: list[Para] = []
    for ln in body:
        clean = tidy(RE_MARK.sub("", ln.text))  # nhận dạng sau khi bỏ dấu chú thích
        kind = classify(clean)
        marks = list(ln.marks)
        indented = ln.x0 - margin > 15
        # Ngay sau 'Chương'/'Mục' chỉ có thể là tên chương/mục (rồi tới 'Điều'), mọi dòng chữ là tên.
        centered_title = bool(paras) and paras[-1].kind in ("chuong", "muc")
        if kind == "text" and paras and (centered_title or not indented):
            paras[-1].text += " " + ln.text
            paras[-1].marks += marks
        else:
            paras.append(Para(ln.text, marks, kind, ln.page))
    for p in paras:
        p.text = tidy(RE_MARK.sub("", p.text))
    return paras


def tidy(s: str) -> str:
    s = unicodedata.normalize("NFC", s)
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"\s+([,;.:])", r"\1", s)  # "thanh toán ." do cắt chỉ số trên
    return s


def collect_footnotes(notes: list[Line]) -> dict[str, str]:
    notes_by_num: dict[str, str] = {}
    last = None
    for ln in notes:
        if ln.lead_marker:
            last = ln.lead_marker
            if last in notes_by_num:
                raise SystemExit(f"Chú thích trùng số {last}")
            notes_by_num[last] = ln.text
        elif last is not None and ln.size <= 12.5:
            notes_by_num[last] += " " + ln.text
    return {k: tidy(v) for k, v in notes_by_num.items()}


def parse_footnote(text: str) -> dict[str, str]:
    """kind, so hiệu văn bản sửa, ngày hiệu lực (ISO), vị trí trong văn bản sửa."""
    m = re.match(r"^(Điều|Khoản|Điểm) này được (sửa đổi|bổ sung|bãi bỏ) theo quy định tại (.+?) của "
                 r"Thông tư số", text)
    kind = m[2] if m else "ghi chú"
    where = m[3] if m else ""
    num = re.search(r"Thông tư số\s+(\d+/\d{4}/TT-\s*NHNN)", text)
    eff = re.search(r"có hiệu lực kể từ ngày (\d{1,2})/(\d{1,2})/(\d{4})", text)
    return {
        "kind": kind,
        "so_hieu": re.sub(r"\s+", "", num[1]) if num else "",
        "hieu_luc": f"{int(eff[3]):04d}-{int(eff[2]):02d}-{int(eff[1]):02d}" if eff else "",
        "where": where,
    }


def front_matter_l91(lines: list[Line], paras: list[Para], spec: DocSpec) -> dict[str, str]:
    texts = [ln.text for ln in lines[:40]]
    so = next(re.search(r"Luật số:\s*(\S+)", t)[1] for t in texts if "Luật số:" in t)
    title_i = texts.index("LUẬT")
    ten = "Luật " + texts[title_i + 1].capitalize()
    thong_qua = next(ln.text for ln in lines if ln.text.startswith("kỳ họp thứ"))
    eff_para = next(p for p in paras if p.kind == "dieu" and p.text.startswith("Điều 38."))
    idx = paras.index(eff_para)
    eff_text = " ".join(p.text for p in paras[idx : idx + 3])
    hieu_luc = re.search(r"có hiệu lực thi hành từ ngày\s+(\d+ tháng \d+ năm \d{4})", eff_text)
    assert hieu_luc, eff_text
    return {
        "doc_id": spec.doc_id,
        "so_hieu": so,
        "ten": ten,
        "loai": "luat",
        "ngay_thong_qua": iso(thong_qua),
        "ngay_hieu_luc": iso(hieu_luc[1]),
    }


def front_matter_v76(lines: list[Line], spec: DocSpec) -> tuple[dict[str, str], list[str]]:
    head = [ln for ln in lines if ln.page == 1 and ln.y < 800]
    text = " ".join(ln.text for ln in head)
    text = text.split("Căn cứ Luật")[0]
    goc = re.search(
        r"Thông tư số (\S+) ngày (\d+ tháng \d+ năm \d{4}).*?có hiệu lực kể từ ngày "
        r"(\d+ tháng \d+ năm \d{4}), được sửa đổi, bổ sung bởi",
        text,
    )
    assert goc, text[:500]
    ten = re.search(r"THÔNG TƯ (Quy định về .+?) Thông tư số", text)
    assert ten, text[:300]
    fm = {
        "doc_id": spec.doc_id,
        "so_hieu": spec.so_hieu_fallback,
        "ten": "Thông tư " + ten[1].strip().replace("Quy định", "quy định", 1)
        + " (văn bản hợp nhất)",
        "loai": "van_ban_hop_nhat",
        "so_hieu_goc": goc[1],
        "ngay_ban_hanh_goc": iso(goc[2]),
        "ngay_hieu_luc": iso(goc[3]),
    }
    amend = []
    for m in re.finditer(
        r"\d\.\s+Thông tư số (\S+) ngày (\d+ tháng \d+ năm \d{4}).*?có hiệu lực kể từ ngày "
        r"(\d+ tháng \d+ năm \d{4})",
        text.split("được sửa đổi, bổ sung bởi:")[1],
    ):
        amend.append(f"{m[1]} | {iso(m[2])} | {iso(m[3])}")
    assert len(amend) == 2, amend
    return fm, amend


def render(
    fm: dict[str, str],
    extra: list[str],
    paras: list[Para],
    notes: dict[str, str],
) -> tuple[str, dict[str, int]]:
    out = ["---"]
    out += [f"{k}: {v}" for k, v in fm.items()]
    out += extra
    out.append("---")
    stats = {"annotations": 0}
    used: set[str] = set()
    for p in paras:
        out.append(p.text)
        for mk in p.marks:
            for num in re.split(r"[,\s]+", mk.strip(",")):
                if num not in notes:
                    raise SystemExit(f"Dấu chú thích {num} không có chú thích tương ứng")
                info = parse_footnote(notes[num])
                out.append(
                    f"@@ {info['kind']} | {info['so_hieu']} | {info['hieu_luc']} | "
                    f"{info['where']} | {notes[num]}"
                )
                used.add(num)
                stats["annotations"] += 1
    stats["footnotes_used"] = len(used)
    return "\n".join(out) + "\n", stats


def check_structure(paras: list[Para], doc_id: str) -> list[str]:
    """Số Điều liên tục; khoản/điểm liên tục trong từng Điều/Khoản."""
    problems: list[str] = []
    last_dieu = 0
    last_khoan = 0
    last_diem = ""
    letters = "abcdđeghiklmnopqrstuvxy"  # bảng chữ cái tiếng Việt dùng cho điểm (bỏ f, j, w, z)
    for p in paras:
        if p.kind == "dieu":
            n = int(re.match(r"^Điều\s+(\d+)", p.text)[1])
            suffix = re.match(r"^Điều\s+\d+([a-zđ]?)\.", p.text)[1]
            if not suffix and n != last_dieu + 1:
                problems.append(f"Điều nhảy số: {last_dieu} -> {n}")
            if not suffix:
                last_dieu = n
            last_khoan, last_diem = 0, ""
        elif p.kind == "khoan":
            m = re.match(r"^(\d+)([a-z]?)\.", p.text)
            n, suf = int(m[1]), m[2]
            if not suf and n != last_khoan + 1:
                problems.append(f"Điều {last_dieu}: khoản nhảy số {last_khoan} -> {n}")
            if not suf:
                last_khoan = n
            last_diem = ""
        elif p.kind == "diem":
            c = p.text[0]
            if last_diem and c in letters and letters.index(c) != letters.index(last_diem) + 1:
                problems.append(f"Điều {last_dieu} khoản {last_khoan}: điểm {last_diem} -> {c}")
            if not last_diem and c != "a":
                problems.append(f"Điều {last_dieu} khoản {last_khoan}: điểm bắt đầu bằng {c})")
            last_diem = c
    return problems


def process(spec: DocSpec) -> dict:
    pdf = RAW / spec.pdf
    lines = read_lines(pdf)
    body, notes_lines = split_body_and_notes(lines, spec)
    kept, dropped_tail = cut_body(body, spec)
    paras = build_paragraphs(kept)
    # Chú thích chỉ lấy tới trang bắt đầu phần bị bỏ (phụ lục/chữ ký), nếu không bảng phụ lục cỡ chữ
    # nhỏ sẽ bị nối vào chú thích cuối cùng.
    cut_page = dropped_tail[0].page
    notes = collect_footnotes([ln for ln in notes_lines if ln.page < cut_page])
    extra: list[str] = []
    if spec.doc_id == "L91":
        fm = front_matter_l91(lines, paras, spec)
    else:
        fm, amend = front_matter_v76(lines, spec)
        extra += [f"sua_doi_boi: {a}" for a in amend]
    fm |= {
        "nguon_url": spec.nguon_url,
        "ngay_tai": DOWNLOAD_DATE,
        "sha256_goc": sha256(pdf),
    }
    text, stats = render(fm, extra, paras, notes)
    out = OUT / f"{spec.doc_id}_{spec.slug}.md"
    out.write_text(text, encoding="utf-8", newline="\n")
    return {
        "spec": spec,
        "out": out,
        "paras": paras,
        "problems": check_structure(paras, spec.doc_id),
        "stats": stats,
        "footnotes": notes,
        "dropped_tail": [ln.text for ln in dropped_tail[:6]],
        "kept_chars": nospace(RE_MARK.sub("", "".join(ln.text for ln in kept))),
        "dropped_notes": len(notes_lines),
        "pages": max(ln.page for ln in lines),
        "dieu": sum(1 for p in paras if p.kind == "dieu"),
        "chuong": sum(1 for p in paras if p.kind == "chuong"),
        "text": text,
    }


def nospace(s: str) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFC", s))


def check_invariants(r: dict) -> list[str]:
    """Bất biến của PLAN: bỏ hết khoảng trắng thì chữ trong thân văn bản trước và sau xử lý giống hệt
    từng ký tự; mọi chú thích nằm nguyên văn trong file; không còn dấu ⟦ ⟧."""
    problems: list[str] = []
    text = r["text"]
    body_part = text.split("\n---\n", 1)[1]
    body_lines = [x for x in body_part.split("\n") if x and not x.startswith("@@ ")]
    if nospace("".join(body_lines)) != r["kept_chars"]:
        problems.append("thân văn bản sau xử lý khác chữ trích ra từ PDF (sau khi bỏ khoảng trắng)")
    if MARK_OPEN in text or MARK_CLOSE in text:
        problems.append("còn dấu chú thích ⟦ ⟧ trong file")
    ann = nospace("".join(x for x in body_part.split("\n") if x.startswith("@@ ")))
    for num, note in r["footnotes"].items():
        if num in {m for p in r["paras"] for mk in p.marks for m in re.split(r"[,\s]+", mk)}:
            if nospace(note) not in ann:
                problems.append(f"chú thích {num} không nằm nguyên văn trong file")
    return problems


def audit_sample(results: list[dict], n: int = 40, seed: int = 20261008) -> str:
    """40 đoạn lấy ngẫu nhiên có hạt giống để Opus đối chiếu với PDF gốc ở cổng A."""
    rng = random.Random(seed)
    rows = []
    for r in results:
        for p in r["paras"]:
            if p.kind in ("khoan", "diem", "dieu", "text") and len(p.text) > 40:
                rows.append((r["spec"].doc_id, p.page, p.text))
    pick = sorted(rng.sample(rows, n), key=lambda x: (x[0], x[1]))
    return "\n".join(f"[{d} tr.{pg}] {t}" for d, pg, t in pick) + "\n"


def main() -> None:
    results = [process(s) for s in SPECS]
    for r in results:
        print(f"{r['spec'].doc_id}: {r['out'].name}")
        print(
            f"  trang PDF={r['pages']} chương={r['chuong']} điều={r['dieu']} "
            f"đoạn={len(r['paras'])} chú thích gắn={r['stats']['annotations']} "
            f"(số chú thích dùng={r['stats']['footnotes_used']}/{len(r['footnotes'])})"
        )
        print(f"  bỏ phía sau thân: {r['dropped_tail']}")
        for pr in r["problems"]:
            print("  CẢNH BÁO (cấu trúc):", pr)
        inv = check_invariants(r)
        print("  bất biến chữ:", "ĐẠT" if not inv else "KHÔNG ĐẠT")
        for pr in inv:
            print("  LỖI:", pr)
    (OUT / "audit_sample.txt").write_text(audit_sample(results), encoding="utf-8", newline="\n")
    print("Đã ghi data/legal/audit_sample.txt (40 đoạn, hạt giống 20261008)")


if __name__ == "__main__":
    main()
