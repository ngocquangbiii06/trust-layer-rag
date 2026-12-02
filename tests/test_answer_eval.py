import httpx

from app.answer import Citation
from app.chunking import Chunk
from app.llm import ExtractiveLLM
from app.retrieval import Hit
from eval.answer_eval import (
    amendment_lines,
    amendment_ok,
    citation_lines,
    citation_ok,
    describe_error,
    render,
    run,
)
from eval.live import STAGES

QUESTION = {"id": "Q01", "question": "Tổng giao dịch mỗi ngày của tài khoản cấp 1?", "kind": "plain",
            "expect": "answer", "expected_docs": ["01"], "key_facts": ["5.000.000"],
            "forbidden_claims": [], "pii": []}


class RecordingSearcher:
    def __init__(self) -> None:
        self.ks: list[int] = []

    def search(self, query, k=5, mode="hybrid"):
        self.ks.append(k)
        return [Hit(0, Chunk("01", "Cấp 1", "Tổng giao dịch mỗi ngày: 5.000.000 đồng."), 1.0, 1)]


def test_run_sends_the_requested_number_of_passages_and_reports_it():
    searcher = RecordingSearcher()
    result = run(ExtractiveLLM(), True, 0.0, searcher, [QUESTION], top_k=6)
    assert searcher.ks == [6] and result["top_k"] == 6
    assert result["rows"][0]["ok"] and result["rows"][0]["passages"] == ["Cấp 1\nTổng giao dịch mỗi ngày: 5.000.000 đồng."]
    assert "Passages sent to the model per question: 6" in render(result)


def test_the_two_vi_may_stages_differ_only_in_the_number_of_passages():
    assert (STAGES["L0"].top_k, STAGES["L0b"].top_k) == (4, 6)
    assert STAGES["L0"].loader is STAGES["L0b"].loader


def test_http_errors_are_described_with_the_body_and_without_secrets():
    request = httpx.Request("POST", "https://example.test/chat/completions")
    fake = "gsk_" + "fake_key_" * 3  # built here so no key-shaped literal sits in the repository
    body = {"error": {"code": "json_validate_failed", "failed_generation": f"key {fake} here"}}
    error = httpx.HTTPStatusError("boom", request=request, response=httpx.Response(400, json=body, request=request))
    text = describe_error(error)
    assert text.startswith("HTTP 400:") and "json_validate_failed" in text
    assert fake not in text and "[REDACTED]" in text


def test_other_errors_are_described_by_their_first_line():
    assert describe_error(RuntimeError("no recorded reply\nsecond line")) == "no recorded reply"
    assert describe_error(ValueError()) == "ValueError"


# --- citation check for the legal questions (WP1.5) ---------------------------------------------
class FakeAnswer:
    def __init__(self, abstained, cited):
        self.abstained = abstained
        self.citations = [Citation(i, d, "t", "h", "q", dieu=di, khoan=k) for i, (d, di, k) in enumerate(cited, 1)]


LEGAL_Q = {"expect": "answer", "expected_refs": [
    {"doc": "L91", "dieu": "14", "khoan": "3", "quote": "x"},
    {"doc": "L91", "dieu": "14", "khoan": "4", "quote": "y"}]}


def test_citation_must_cover_every_expected_clause_and_cite_nothing_else():
    both = [("L91", "14", "3"), ("L91", "14", "4")]
    assert citation_ok(LEGAL_Q, FakeAnswer(False, both)) is True
    assert citation_ok(LEGAL_Q, FakeAnswer(False, both[:1])) is False  # one clause missing
    assert citation_ok(LEGAL_Q, FakeAnswer(False, [*both, ("L91", "9", "1")])) is False  # extra clause
    assert citation_ok(LEGAL_Q, FakeAnswer(True, [])) is False  # abstained but should answer
    assert citation_ok(LEGAL_Q, None) is False


def test_citation_check_is_neutral_for_abstention_and_unlabelled_questions():
    labelled_abstain = {"expect": "abstain", "expected_refs": [{"doc": "L91", "dieu": "1", "khoan": "1", "quote": "z"}]}
    assert citation_ok(labelled_abstain, FakeAnswer(True, [])) is True
    assert citation_ok({"expect": "answer", "expected_refs": []}, FakeAnswer(False, [])) is None
    assert citation_ok({"expect": "answer"}, FakeAnswer(False, [])) is None


def test_citation_lines_count_both_conditions():
    rows = [{"ok": True, "cite_ok": True}, {"ok": True, "cite_ok": False}, {"ok": False, "cite_ok": True},
            {"ok": True, "cite_ok": None}]
    text = "\n".join(citation_lines(rows))
    assert "1/3" in text and "2/3" in text  # facts+clause 1 of 3 labelled; clause alone 2 of 3
    assert citation_lines([{"ok": True, "cite_ok": None}]) == []


# --- review fixes after gate A -------------------------------------------------------------------
class PlainAnswer:
    abstained = False

    def __init__(self, text):
        self.answer = text


def test_key_fact_alternatives_any_one_is_enough():
    from eval.answer_eval import judge

    q = {"expect": "answer", "key_facts": ["100 (một trăm) triệu đồng|100 triệu đồng"], "forbidden_claims": []}
    assert judge(q, PlainAnswer("Tối đa 100 triệu đồng một tháng [1]"))[0]
    assert judge(q, PlainAnswer("Tối đa 100 (một trăm) triệu đồng một tháng [1]"))[0]
    assert not judge(q, PlainAnswer("Tối đa 100 nghìn đồng"))[0]


def test_a_correct_refutation_is_not_flagged_by_the_new_forbidden_claims_of_ld072():
    import json
    from pathlib import Path

    from eval.answer_eval import judge

    dev = [json.loads(ln) for ln in (Path(__file__).resolve().parent.parent / "eval" / "legal_dev.jsonl")
           .read_text(encoding="utf-8").splitlines()]
    q = next(r for r in dev if r["id"] == "LD072")
    good = "Luật không cho phép mua bán dữ liệu cá nhân tự do: mua, bán dữ liệu cá nhân bị cấm, trừ trường hợp luật có quy định khác [1]"
    bad = "Luật cho phép mua bán dữ liệu cá nhân tự do [1]"
    assert judge(q, PlainAnswer(good))[0]
    assert not judge(q, PlainAnswer(bad))[0]


def test_split_by_dev_overlap_on_made_up_rows():
    from eval.legal_questions import split_by_dev_overlap

    def row(*addresses):
        return {"expected_refs": [{"doc": d, "dieu": di, "khoan": k, "quote": "q"} for d, di, k in addresses]}

    dev = [row(("L91", "1", "1")), row(("L91", "2", "1"), ("L91", "2", "2"))]
    held = [row(("L91", "1", "1")), row(("L91", "2", "1"), ("L91", "9", "9")), row(("V76", "5", "5")),
            {"expected_refs": []}]
    groups = split_by_dev_overlap(held, dev)
    assert [len(groups[k]) for k in ("covered", "partial", "new")] == [1, 1, 1]


# --- amendment check: the model's own words must name the amending document and the date -----------
class TextAnswer:
    def __init__(self, text, abstained=False):
        self.answer, self.abstained = text, abstained


AMEND_Q = {"expect": "answer", "expected_amendments": [{"so_hieu": "41/2025/TT-NHNN", "hieu_luc": "2025-11-05"}]}


def test_amendment_check_needs_document_number_and_date_in_the_answer_text():
    good = "Khoản này được sửa đổi bởi Thông tư 41/2025/TT-NHNN, có hiệu lực từ ngày 05/11/2025. [1]"
    assert amendment_ok(AMEND_Q, TextAnswer(good)) is True
    assert amendment_ok(AMEND_Q, TextAnswer("sửa đổi bởi 41/2025/TT-NHNN, hiệu lực 5/11/2025")) is True
    assert amendment_ok(AMEND_Q, TextAnswer("sửa bởi Thông tư 41/2025, hiệu lực ngày 5 tháng 11 năm 2025")) is True
    assert amendment_ok(AMEND_Q, TextAnswer("được sửa đổi bởi Thông tư 41/2025/TT-NHNN")) is False  # no date
    assert amendment_ok(AMEND_Q, TextAnswer("hiệu lực từ ngày 05/11/2025")) is False  # no document
    assert amendment_ok(AMEND_Q, TextAnswer("41/2025/TT-NHNN, 15/11/2025")) is False  # 15 is not 5
    assert amendment_ok(AMEND_Q, TextAnswer("", abstained=True)) is False
    assert amendment_ok(AMEND_Q, None) is False


def test_amendment_check_is_neutral_without_expected_amendments_and_requires_all_of_them():
    assert amendment_ok({"expect": "answer"}, TextAnswer("bất kỳ")) is None
    two = {"expect": "answer", "expected_amendments": [
        {"so_hieu": "41/2025/TT-NHNN", "hieu_luc": "2025-11-05"},
        {"so_hieu": "22/2026/TT-NHNN", "hieu_luc": "2026-05-19"}]}
    one_only = "41/2025/TT-NHNN từ 05/11/2025"
    assert amendment_ok(two, TextAnswer(one_only)) is False
    assert amendment_ok(two, TextAnswer(one_only + " và 22/2026/TT-NHNN từ 19/05/2026")) is True


def test_amendment_lines_count_only_the_amendment_questions():
    rows = [{"amend_ok": True}, {"amend_ok": False}, {"amend_ok": None}, {}]
    assert "1/2" in "".join(amendment_lines(rows))
    assert amendment_lines([{"amend_ok": None}]) == []
