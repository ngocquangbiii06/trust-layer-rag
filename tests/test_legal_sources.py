"""Kiểm file pháp luật đã làm sạch (WP1.1): chỉ đọc `.md` và hash của PDF gốc, không cần pdfminer."""

import hashlib
import re
from pathlib import Path

import pytest

LEGAL = Path(__file__).resolve().parent.parent / "data" / "legal"
FILES = {"L91": next(LEGAL.glob("L91_*.md")), "V76": next(LEGAL.glob("V76_*.md"))}


def read(doc_id: str) -> tuple[dict[str, list[str]], list[str]]:
    head, body = FILES[doc_id].read_text(encoding="utf-8").split("\n---\n", 1)
    meta: dict[str, list[str]] = {}
    for line in head.removeprefix("---\n").splitlines():
        key, value = line.split(": ", 1)
        meta.setdefault(key, []).append(value)
    return meta, body.splitlines()


@pytest.mark.parametrize("doc_id", ["L91", "V76"])
def test_header_fields_and_raw_hash(doc_id):
    meta, _ = read(doc_id)
    for key in ("doc_id", "so_hieu", "ten", "ngay_hieu_luc", "nguon_url", "ngay_tai", "sha256_goc"):
        assert key in meta, key
    assert meta["doc_id"] == [doc_id]
    raw = next((LEGAL / "raw").glob(f"{doc_id}_*.pdf"))
    assert hashlib.sha256(raw.read_bytes()).hexdigest() == meta["sha256_goc"][0]
    for key, values in meta.items():
        if key.startswith("ngay_") and key != "ngay_tai":
            assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", values[0]), key


def dieu_numbers(lines: list[str]) -> list[int]:
    return [int(m[1]) for ln in lines if (m := re.match(r"^Điều (\d+)\.", ln))]


def test_l91_has_5_chapters_and_39_articles():
    _, lines = read("L91")
    assert sum(1 for ln in lines if re.match(r"^Chương [IVX]+\b", ln)) == 5
    assert dieu_numbers(lines) == list(range(1, 40))


def test_v76_articles_are_continuous():
    _, lines = read("V76")
    assert sum(1 for ln in lines if re.match(r"^Chương [IVX]+\b", ln)) == 5
    assert dieu_numbers(lines) == list(range(1, 55))


@pytest.mark.parametrize("doc_id", ["L91", "V76"])
def test_khoan_numbers_are_continuous_within_each_article(doc_id):
    _, lines = read(doc_id)
    last = 0
    for ln in lines:
        if ln.startswith("Điều "):
            last = 0
        elif m := re.match(r"^(\d+)\. ", ln):
            assert int(m[1]) == last + 1, ln[:80]
            last = int(m[1])


@pytest.mark.parametrize("doc_id", ["L91", "V76"])
def test_no_page_furniture_or_footnote_marks_left(doc_id):
    _, lines = read(doc_id)
    text = "\n".join(lines)
    assert "⟦" not in text and "⟧" not in text
    assert "CÔNG BÁO/Số" not in text
    assert not any(ln.strip().isdigit() for ln in lines)
    assert not any(ln.startswith(("Phụ lục số", "Nơi nhận")) for ln in lines)


def test_v76_amendment_notes_follow_the_unit_they_amend():
    meta, lines = read("V76")
    assert meta["sua_doi_boi"] == [
        "41/2025/TT-NHNN | 2025-11-05 | 2025-11-05",
        "22/2026/TT-NHNN | 2026-05-19 | 2026-05-19",
    ]
    notes = [i for i, ln in enumerate(lines) if ln.startswith("@@ ")]
    assert len(notes) == 49
    for i in notes:
        kind, so_hieu, hieu_luc, where, text = lines[i][3:].split(" | ", 4)
        assert kind in {"sửa đổi", "bổ sung", "bãi bỏ", "ghi chú"}
        assert re.fullmatch(r"\d+/\d{4}/TT-NHNN", so_hieu)
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", hieu_luc)
        assert text.endswith((".", "./.”")), text[-40:]
    # Điều 41 được sửa toàn bộ bởi TT 22/2026: dòng chú thích đứng ngay dưới tiêu đề Điều.
    i41 = next(i for i, ln in enumerate(lines) if ln.startswith("Điều 41."))
    assert lines[i41 + 1].startswith("@@ sửa đổi | 22/2026/TT-NHNN | 2026-05-19 | Điều 1 |")
    # Khoản bị bãi bỏ vẫn còn dòng chữ "(được bãi bỏ)" và dòng chú thích ngay sau.
    repealed = [i for i, ln in enumerate(lines) if ln.endswith("(được bãi bỏ)")]
    assert repealed
    for i in repealed:
        assert lines[i + 1].startswith("@@ bãi bỏ | 41/2025/TT-NHNN")


def test_l91_has_no_amendment_notes():
    _, lines = read("L91")
    assert not any(ln.startswith("@@ ") for ln in lines)
