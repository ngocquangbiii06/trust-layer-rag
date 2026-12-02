"""Behaviour of chunk_legal on small synthetic texts and on the two real documents."""

import re
from pathlib import Path

import pytest

from app.chunking import Chunk
from app.legal_chunking import chunk_legal, chunk_stats

LEGAL = Path(__file__).resolve().parent.parent / "data" / "legal"
SAMPLE = """---
doc_id: X
---
Chương I QUY ĐỊNH CHUNG
Điều 1. Phạm vi
Luật này áp dụng đối với mọi người.
Điều 2. Giải thích từ ngữ
Trong Luật này, các từ ngữ sau đây được hiểu như sau:
1. Dữ liệu là A.
2. Chủ thể là B.
@@ sửa đổi | 41/2025/TT-NHNN | 2025-11-05 | khoản 1 Điều 1 | Khoản này được sửa đổi theo ...
Điều 3. Quyền
@@ sửa đổi | 22/2026/TT-NHNN | 2026-05-19 | Điều 1 | Điều này được sửa đổi theo ...
1. Chủ thể có các quyền sau đây:
a) Quyền được biết về việc xử lý dữ liệu của mình trong mọi trường hợp;
b) Quyền đồng ý hoặc không đồng ý cho phép xử lý dữ liệu cá nhân của mình;
@@ bãi bỏ | 41/2025/TT-NHNN | 2025-11-05 | khoản 2 Điều 1 | Điểm này được bãi bỏ theo ...
c) Quyền truy cập, chỉnh sửa hoặc yêu cầu chỉnh sửa dữ liệu cá nhân của mình.
2. (được bãi bỏ)
Điều 4. Có đoạn dẫn không phải câu dẫn
Việc kiểm tra được thực hiện theo quy định của Chính phủ.
1. Bộ Công an chủ trì kiểm tra.
"""


def by_dieu(chunks: list[Chunk], dieu: str) -> list[Chunk]:
    return [c for c in chunks if c.dieu == dieu]


def test_article_without_clauses_is_one_chunk():
    [c] = by_dieu(chunk_legal("X", SAMPLE), "1")
    assert (c.khoan, c.diem, c.context, c.amended_by) == ("", (), "", ())
    assert c.heading == "Điều 1. Phạm vi"
    assert c.text == "Luật này áp dụng đối với mọi người."


def test_clauses_are_chunks_and_lead_in_is_context_not_a_chunk():
    chunks = by_dieu(chunk_legal("X", SAMPLE), "2")
    assert [c.khoan for c in chunks] == ["1", "2"]
    assert all(c.context.startswith("Trong Luật này") for c in chunks)
    assert chunks[0].text == "1. Dữ liệu là A."
    assert chunks[0].index_text.splitlines()[:2] == ["Điều 2. Giải thích từ ngữ", chunks[0].context]


def test_a_full_paragraph_before_the_clauses_is_its_own_chunk():
    chunks = by_dieu(chunk_legal("X", SAMPLE), "4")
    assert [(c.khoan, c.context) for c in chunks] == [("", ""), ("1", "")]
    assert chunks[0].text.startswith("Việc kiểm tra")


def test_note_after_a_clause_marks_only_that_clause():
    chunks = by_dieu(chunk_legal("X", SAMPLE), "2")
    assert chunks[0].amended_by == ()
    [note] = chunks[1].amended_by
    assert (note.kind, note.so_hieu, note.hieu_luc) == ("sửa đổi", "41/2025/TT-NHNN", "2025-11-05")


def test_note_under_the_heading_marks_every_chunk_of_the_article():
    chunks = by_dieu(chunk_legal("X", SAMPLE), "3")
    assert len(chunks) == 2  # clause 1 fits in one chunk, clause 2 is the repealed one
    assert all(any(n.so_hieu == "22/2026/TT-NHNN" for n in c.amended_by) for c in chunks)
    # the point-level note travels with the clause that contains the point
    assert any(n.kind == "bãi bỏ" for n in chunks[0].amended_by)
    assert chunks[1].text == "2. (được bãi bỏ)"


def test_long_clause_is_cut_between_points_and_every_piece_has_the_lead_in():
    chunks = by_dieu(chunk_legal("X", SAMPLE, max_chars=100), "3")
    pieces = [c for c in chunks if c.khoan == "1"]
    assert len(pieces) == 3
    assert [c.diem for c in pieces] == [("a",), ("b",), ("c",)]
    assert all(c.context == "1. Chủ thể có các quyền sau đây:" for c in pieces)
    assert all(len(c.text) <= 100 for c in pieces)
    # the point-level note belongs to the piece holding point b, not to the others
    assert [bool([n for n in c.amended_by if n.kind == "bãi bỏ"]) for c in pieces] == [False, True, False]
    # the article-level note is on all of them
    assert all(any(n.so_hieu == "22/2026/TT-NHNN" for n in c.amended_by) for c in pieces)


def test_a_point_longer_than_the_limit_is_cut_by_sentence_with_distinct_part_numbers():
    long_point = " ".join(f"Câu số {i} nói về quyền của chủ thể dữ liệu." for i in range(12))
    text = f"Điều 9. Dài\n1. Gồm:\na) {long_point}\nb) Ngắn."
    chunks = chunk_legal("X", text, max_chars=150)
    assert all(len(c.text) <= 150 for c in chunks)
    keys = [(c.dieu, c.khoan, c.diem, c.part) for c in chunks]
    assert len(keys) == len(set(keys))
    assert max(c.part for c in chunks) >= 1
    assert chunks[-1].diem == ("b",)


def test_text_before_the_first_article_is_an_error():
    with pytest.raises(ValueError):
        chunk_legal("X", "Chương I\nlạc đề\n")


def nospace(s: str) -> str:
    return re.sub(r"\s+", "", s)


@pytest.fixture(scope="module", params=["L91", "V76"])
def doc(request):
    path = next(LEGAL.glob(f"{request.param}_*.md"))
    return request.param, path.read_text(encoding="utf-8")


@pytest.mark.parametrize("max_chars", [400, 1000])
def test_real_documents_invariants(doc, max_chars):
    doc_id, text = doc
    chunks = chunk_legal(doc_id, text, max_chars)
    assert chunks
    assert all(c.dieu and c.text.strip() for c in chunks)
    assert all(len(c.text) <= max_chars for c in chunks)
    keys = [(c.doc_id, c.dieu, c.khoan, c.diem, c.part) for c in chunks]
    assert len(keys) == len(set(keys))
    split = {(c.dieu, c.khoan) for c in chunks if c.diem or c.part}
    for c in chunks:
        if (c.dieu, c.khoan) in split and c.diem:  # a clause cut between points keeps its lead-in
            assert c.context, (c.dieu, c.khoan, c.diem)


@pytest.mark.parametrize("max_chars", [400, 1000])
def test_real_documents_lose_no_character(doc, max_chars):
    doc_id, text = doc
    chunks = chunk_legal(doc_id, text, max_chars)
    body = text.split("\n---\n", 1)[1].splitlines()
    wanted = [ln for ln in body if ln.strip() and not re.match(r"^(Chương|Mục)\b", ln)
              and not ln.startswith("@@ ")]
    headings = nospace("".join(dict.fromkeys(c.heading for c in chunks)))
    contexts = nospace("".join(c.context for c in chunks))
    texts = nospace("".join(c.text for c in chunks))
    missing = [ln[:60] for ln in wanted
               if nospace(ln) not in texts and nospace(ln) not in headings and nospace(ln) not in contexts]
    assert not missing, missing[:5]
    # nothing is made up either: every chunk text is built only from document lines
    document = nospace("".join(wanted))
    assert all(nospace(c.text) in document for c in chunks)


def test_every_amendment_note_reaches_a_chunk():
    text = next(LEGAL.glob("V76_*.md")).read_text(encoding="utf-8")
    notes = {ln for ln in text.splitlines() if ln.startswith("@@ ")}
    chunks = chunk_legal("V76", text)
    attached = {n.text for c in chunks for n in c.amended_by}
    # chú thích 50 và 51 (Điều 52) đứng sau một khoản có hiệu lực, vẫn phải được gắn
    texts = {ln.split(" | ", 4)[4] for ln in notes}
    assert texts == attached


def test_amendments_on_real_text():
    text = next(LEGAL.glob("V76_*.md")).read_text(encoding="utf-8")
    chunks = chunk_legal("V76", text)
    art41 = by_dieu(chunks, "41")
    assert art41 and all(
        any(n.so_hieu == "22/2026/TT-NHNN" and n.hieu_luc == "2026-05-19" for n in c.amended_by)
        for c in art41
    )
    repealed = [c for c in chunks if c.text.endswith("(được bãi bỏ)")]
    assert repealed and all(any(n.kind == "bãi bỏ" for n in c.amended_by) for c in repealed)
    assert all(n.so_hieu in {"41/2025/TT-NHNN", "22/2026/TT-NHNN"} for c in chunks for n in c.amended_by)
    law = chunk_legal("L91", next(LEGAL.glob("L91_*.md")).read_text(encoding="utf-8"))
    assert not any(c.amended_by for c in law)


def test_stats_are_reported():
    law = chunk_legal("L91", next(LEGAL.glob("L91_*.md")).read_text(encoding="utf-8"))
    stats = chunk_stats(law)
    assert stats["chunks"] == len(law) and stats["max_chars"] <= 1000 and stats["amended_chunks"] == 0


def test_notes_under_a_chapter_heading_go_to_the_first_article_of_the_chapter_only():
    text = next(LEGAL.glob("V76_*.md")).read_text(encoding="utf-8")
    chunks = chunk_legal("V76", text)
    chapter_v = {"41/2025/TT-NHNN", "22/2026/TT-NHNN"}
    on_52 = {n.so_hieu for c in by_dieu(chunks, "52") for n in c.amended_by if n.kind == "ghi chú"}
    assert on_52 == chapter_v
    for dieu in ("51", "53", "54"):
        assert not any(n.kind == "ghi chú" for c in by_dieu(chunks, dieu) for n in c.amended_by)


def test_heading_note_in_a_synthetic_text():
    text = "Chương II TÊN\n@@ ghi chú | 1/2026/TT | 2026-01-01 |  | Chú thích của chương\nĐiều 5. A\nNội dung điều năm.\nĐiều 6. B\nNội dung điều sáu."
    chunks = chunk_legal("X", text)
    assert [bool(c.amended_by) for c in chunks] == [True, False]


def test_variants_clause_nocontext_and_article():
    plain = chunk_legal("X", SAMPLE)
    bare = chunk_legal("X", SAMPLE, variant="clause_nocontext")
    assert [c.text for c in bare] == [c.text for c in plain] and not any(c.context for c in bare)
    assert any(c.context for c in plain)
    whole = chunk_legal("X", SAMPLE, variant="article")
    assert [c.dieu for c in whole] == ["1", "2", "3", "4"] and all(c.khoan == "" for c in whole)
    art2 = whole[1]
    assert "Trong Luật này" in art2.text and "1. Dữ liệu là A." in art2.text and "2. Chủ thể là B." in art2.text
    assert any(n.so_hieu == "41/2025/TT-NHNN" for n in art2.amended_by)  # clause note travels up
    with pytest.raises(ValueError):
        chunk_legal("X", SAMPLE, variant="nope")


def test_article_variant_loses_no_character_of_the_real_documents(doc):
    doc_id, text = doc
    whole = chunk_legal(doc_id, text, variant="article")
    body = text.split("\n---\n", 1)[1].splitlines()
    wanted = [ln for ln in body if ln.strip() and not re.match(r"^(Chương|Mục)\b", ln)
              and not ln.startswith("@@ ")]
    covered = nospace("".join(c.heading + c.text for c in whole))
    assert all(nospace(ln) in covered for ln in wanted)
