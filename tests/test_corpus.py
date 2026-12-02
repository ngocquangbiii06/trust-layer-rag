"""Corpus loading, legal metadata and readable references (WP1.3)."""

import pytest

from app.answer import AnswerService
from app.chunking import Amendment, Chunk
from app.corpus import (
    amendment_phrase,
    chunk_amendments,
    chunk_ref,
    doc_meta,
    doc_title,
    load_chunks,
    source_url,
    unit_label,
    vn_date,
)
from app.llm import ExtractiveLLM, LLMReply
from app.retrieval import Hit
from app.verify import Claim


def test_default_corpus_is_the_policy_documents_and_unchanged():
    chunks = load_chunks()
    assert len(chunks) == 49 and not any(c.dieu for c in chunks)
    assert chunks == load_chunks("vimay")
    assert {c.doc_id for c in chunks} == {f"{i:02d}" for i in range(1, 13)}


def test_legal_and_all_corpora():
    legal, both = load_chunks("legal"), load_chunks("all")
    assert {c.doc_id for c in legal} == {"L91", "V76"} and all(c.dieu for c in legal)
    assert both == load_chunks("vimay") + legal


def test_unknown_corpus_is_rejected():
    with pytest.raises(ValueError):
        load_chunks("nope")  # type: ignore[arg-type]


def test_legal_metadata_comes_from_the_front_matter():
    law, circular = doc_meta("L91"), doc_meta("V76")
    assert (law.so_hieu, law.ngay_hieu_luc) == ("91/2025/QH15", "2026-01-01")
    assert circular.so_hieu == "76/VBHN-NHNN" and len(circular.amended_by) == 2
    assert doc_meta("05") is None
    assert doc_title("L91") == "Luật Bảo vệ dữ liệu cá nhân"
    assert doc_title("05") not in ("", "05")  # a policy title still comes from its first line


def test_unit_label_and_reference():
    chunk = Chunk("L91", "Điều 9. X", "a) ...", "9", "2", ("a", "b"))
    assert unit_label(chunk) == "Điều 9 khoản 2 điểm a, b"
    assert chunk_ref(chunk) == "Điều 9 khoản 2 điểm a, b, Luật Bảo vệ dữ liệu cá nhân 91/2025/QH15"
    assert unit_label(Chunk("L91", "Điều 9. X", "t", "9")) == "Điều 9"
    sub = Chunk("V76", "Điều 37. X", "t", "37", "1", ("i", "(vi)"))
    assert unit_label(sub) == "Điều 37 khoản 1 điểm i"  # sub-points do not appear in the address
    assert chunk_ref(sub).endswith("Thông tư quy định về hoạt động cung ứng dịch vụ trung gian thanh "
                                   "toán 76/VBHN-NHNN")


def test_policy_chunk_reference_is_its_heading_and_has_no_source_url():
    chunk = load_chunks()[0]
    assert chunk_ref(chunk) == chunk.heading and source_url(chunk) == ""


def test_source_url_only_for_web_addresses():
    assert source_url(Chunk("V76", "h", "t", "1")).startswith("https://datafiles.chinhphu.vn/")
    assert source_url(Chunk("L91", "h", "t", "1")) == ""  # the law's exact address was not recorded


def test_amendment_phrases():
    edited = Amendment("sửa đổi", "41/2025/TT-NHNN", "2025-11-05", "khoản 2 Điều 1", "...")
    assert amendment_phrase(edited) == (
        "đã được sửa đổi bởi 41/2025/TT-NHNN (theo khoản 2 Điều 1 của văn bản đó), hiệu lực từ 05/11/2025")
    repealed = Amendment("bãi bỏ", "41/2025/TT-NHNN", "2025-11-05", "", "...")
    assert amendment_phrase(repealed) == "đã được bãi bỏ bởi 41/2025/TT-NHNN, hiệu lực từ 05/11/2025"
    note = Amendment("ghi chú", "22/2026/TT-NHNN", "2026-05-19", "", "...")
    assert amendment_phrase(note).startswith("có chú thích về hiệu lực của 22/2026/TT-NHNN")
    assert vn_date("2026-05-19") == "19/05/2026" and vn_date("không rõ") == "không rõ"
    assert chunk_amendments(Chunk("V76", "h", "t", "1", amended_by=(edited,))) == [amendment_phrase(edited)]


class FixedSearcher:
    def __init__(self, chunk: Chunk) -> None:
        self.chunk = chunk

    def search(self, query, k=5, mode="hybrid"):
        return [Hit(0, self.chunk, 1.0, 1)]


class ScriptedLLM:
    name = "scripted"

    def __init__(self) -> None:
        self.passages: list[str] = []

    def complete(self, question, passages):
        self.passages = passages
        text = passages[0].splitlines()[-1]
        return LLMReply(True, [Claim(text, 1, text)])


def test_legal_citation_carries_address_source_and_amendments():
    chunk = next(c for c in load_chunks("legal") if c.doc_id == "V76" and c.dieu == "41"
                 and c.khoan == "1")
    llm = ScriptedLLM()
    result = AnswerService(FixedSearcher(chunk), llm).ask("Hồ sơ không đầy đủ thì xử lý thế nào?")
    [citation] = result.citations
    # heading, lead-in, body and the amendment footnote go to the model; search never saw the footnote
    assert llm.passages[0] == chunk.model_text
    assert llm.passages[0].startswith(chunk.index_text) and chunk.amended_by[0].text in llm.passages[0]
    assert chunk.amended_by[0].text not in chunk.index_text
    assert citation.ref.startswith("Điều 41 khoản 1, Thông tư")
    assert citation.source_url.startswith("https://datafiles.chinhphu.vn/")
    assert citation.amendments == ["đã được sửa đổi bởi 22/2026/TT-NHNN (theo Điều 1 của văn bản đó), hiệu lực từ 19/05/2026"]


def test_policy_citation_is_unchanged():
    chunk = load_chunks()[0]
    result = AnswerService(FixedSearcher(chunk), ExtractiveLLM()).ask(chunk.text.split(".")[0])
    if not result.abstained:
        assert result.citations[0].ref == chunk.heading and result.citations[0].amendments == []


def test_frozen_config_is_valid_and_names_the_chosen_search():
    import json
    from pathlib import Path

    config = json.loads((Path(__file__).resolve().parent.parent / "eval" / "frozen_config.json")
                        .read_text(encoding="utf-8"))
    assert config["corpus"] == "legal" and config["top_k"] == 5
    assert config["retrieval"]["mode"] in {"bm25", "dense", "hybrid"}
    assert config["chunking"]["variant"] in {"clause", "clause_nocontext", "article"}


def test_model_text_adds_footnotes_only_to_amended_chunks():
    chunks = load_chunks("legal")
    amended = next(c for c in chunks if c.amended_by)
    plain = next(c for c in chunks if not c.amended_by)
    assert plain.model_text == plain.index_text
    notes = [line for line in amended.model_text.splitlines() if line.startswith("Chú thích: ")]
    assert len(notes) == len(amended.amended_by)
    assert amended.model_text.startswith(amended.index_text)
