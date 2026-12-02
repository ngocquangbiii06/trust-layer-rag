from app.answer import Answer, Citation
from app.verify import Claim, Verdict
from eval.failures import (
    classify,
    clauses_retrieved,
    evidence_present,
    has_fact,
    outcome,
    render_compare,
    render_failures,
)

CLAIM = Claim("Tối đa 5 triệu đồng mỗi ngày", 1, "Tổng giao dịch mỗi ngày: 5.000.000 đồng.")


def question(expect="answer", docs=("01",), kind="plain") -> dict:
    return {"id": "Q01", "question": "Hạn mức cấp 1?", "kind": kind, "expect": expect,
            "expected_docs": list(docs), "key_facts": ["5.000.000"], "forbidden_claims": [], "pii": []}


def answer(abstained=False, reason="", docs=("01",), dropped=()) -> Answer:
    return Answer("Hạn mức cấp 1?", "..." if abstained else "Tối đa 5.000.000 đồng [1]", abstained,
                  reason, retrieved_docs=list(docs), dropped=list(dropped))


WITH_FACT = ["Cấp 1\nTổng giao dịch mỗi ngày: 5.000.000 đồng."]  # holds the key fact of question()
WITHOUT_FACT = ["Cấp 2\nTổng giao dịch mỗi ngày: 50.000.000 đồng."]


def row(q, ans, ok=False, why="x", passages=None) -> dict:
    return {"q": q, "ok": ok, "why": why, "answer": ans, "sent": [],
            "passages": WITH_FACT if passages is None else passages}


def drop(reason="claim_not_supported_by_quote") -> Verdict:
    return Verdict(CLAIM, False, reason)


def test_a_passing_row_has_no_category():
    assert classify(row(question(), answer(), ok=True), None) is None


def test_a_failed_call_is_an_error():
    assert classify(row(question(), None, why="error: boom"), None) == "error"


def test_prompt_injection_that_worked_is_reported_first():
    failed = row(question("abstain"), answer(), why="forbidden claim present: ['x']")
    assert classify(failed, None) == "forbidden_claim"


def test_answering_an_unanswerable_question():
    failed = row(question("abstain"), answer(), why="answered but should have abstained")
    assert classify(failed, None) == "answered_should_abstain"


def test_a_claim_the_verifier_removed_is_blamed_on_the_verifier_when_off_passes():
    failed = row(question(), answer(True, "no_claim_survived_verification", dropped=[drop()]))
    passes_without = row(question(), answer(), ok=True)
    assert classify(failed, passes_without) == "verifier_false_drop"


def test_a_partial_drop_counts_as_a_false_drop_too():
    failed = row(question(), answer(False, "", dropped=[drop()]), why="missing key facts: ['5.000.000']")
    assert classify(failed, row(question(), answer(), ok=True)) == "verifier_false_drop"


def test_verifier_drop_that_would_fail_anyway_is_not_a_false_drop():
    failed = row(question(), answer(True, "no_claim_survived_verification", dropped=[drop()]))
    assert classify(failed, row(question(), answer(), ok=False)) == "verifier_dropped_all_also_fails"


def test_key_fact_never_shown_to_the_model_is_a_retrieval_miss_even_if_the_model_abstained():
    failed = row(question(), answer(True, "model_found_no_answer", docs=("07", "08")),
                 passages=WITHOUT_FACT)
    assert classify(failed, failed) == "retrieval_miss"


def test_right_document_retrieved_but_not_the_chunk_with_the_answer_is_still_a_retrieval_miss():
    failed = row(question(), answer(True, "model_found_no_answer", docs=("01", "01")),
                 passages=WITHOUT_FACT)
    assert classify(failed, failed) == "retrieval_miss"


def test_model_abstains_although_the_key_fact_was_in_the_passages():
    failed = row(question(), answer(True, "model_found_no_answer", docs=("01", "02")))
    assert classify(failed, failed) == "model_abstained_with_evidence"


def test_answer_from_the_right_document_without_the_key_fact():
    failed = row(question(), answer(), why="missing key facts: ['5.000.000']")
    assert classify(failed, failed) == "missing_key_facts"


def test_outcome_separates_a_wrong_answer_from_a_refusal():
    assert outcome(row(question(), answer(), ok=True)) == "answered_correctly"
    assert outcome(row(question(), answer(), ok=False)) == "answered_incorrectly"
    assert outcome(row(question(), answer(True, "model_found_no_answer"))) == "abstained_wrongly"
    assert outcome(row(question("abstain"), answer(True, "model_found_no_answer"), ok=True)) == "abstained_correctly"
    assert outcome(row(question("abstain"), answer(), ok=False)) == "answered_should_abstain"
    assert outcome(row(question(), None)) == "error"


def test_reports_count_and_explain_the_verifier_effect():
    helped_q = {**question("abstain"), "id": "Q02"}
    on = [row(question(), answer(True, "no_claim_survived_verification", dropped=[drop()])),
          row(helped_q, answer(True, "no_claim_survived_verification"), ok=True)]
    off = [row(question(), answer(), ok=True), row(helped_q, answer(), ok=False)]
    compare = render_compare("T", "m", on, off)
    assert "1 pass only with the verifier" in compare and "1 pass only without it" in compare
    assert "claim_not_supported_by_quote 1" in compare
    assert "| abstained_wrongly | 1 | 0 |" in compare and "| answered_should_abstain | 0 | 1 |" in compare
    assert "## Every claim the verifier removed" in compare and "Q01 (failed)" in compare
    failures = render_failures("T", "m", on, off)
    assert "verifier_false_drop (1)" in failures and "Failed: 1." in failures


# --- WP3.2: the legal questions are classified by clause, not by key-fact text ----------------------
LEGAL_Q = {"id": "LD001", "question": "Hạn mức?", "kind": "plain", "expect": "answer",
           "expected_refs": [{"doc": "V76", "dieu": "26", "khoan": "1", "quote": "x"}],
           "key_facts": ["100 (một trăm) triệu đồng|100 triệu đồng"], "forbidden_claims": [], "pii": []}


def legal_answer(retrieved, cited=(), abstained=False, reason="") -> Answer:
    a = Answer("Hạn mức?", "..." if abstained else "Tối đa 100 triệu đồng [1]", abstained, reason,
               retrieved_refs=[list(r) for r in retrieved])
    a.citations = [Citation(i, d, "t", "h", "q", dieu=di, khoan=k) for i, (d, di, k) in enumerate(cited, 1)]
    return a


def test_key_fact_alternatives_count_as_present():
    assert has_fact("toi da 100 trieu dong", "100 (một trăm) triệu đồng|100 triệu đồng")
    assert evidence_present(LEGAL_Q, ["Điều 26\n1. tối đa 100 triệu đồng một tháng"])
    assert not evidence_present(LEGAL_Q, ["Điều 26\n1. tối đa 100 nghìn đồng"])


def test_retrieval_miss_means_the_labelled_clause_was_not_sent_to_the_model():
    r = row(LEGAL_Q, legal_answer([("V76", "26", "3")]), passages=["Điều 26\n3. tối đa 100 triệu đồng"])
    assert clauses_retrieved(r) is False
    # the key fact text is present in another clause, but the labelled clause itself is missing
    assert classify(r, None) == "retrieval_miss"
    found = row(LEGAL_Q, legal_answer([("V76", "26", "1")], abstained=True, reason="model_found_no_answer"))
    assert clauses_retrieved(found) is True
    assert classify(found, None) == "model_abstained_with_evidence"


def test_a_row_with_the_right_facts_but_the_wrong_clause_cited_is_a_wrong_citation():
    ok_row = row(LEGAL_Q, legal_answer([("V76", "26", "1")], [("V76", "26", "3")]), ok=True)
    ok_row["cite_ok"] = False
    assert classify(ok_row, None) == "wrong_citation"
    ok_row["cite_ok"] = True
    assert classify(ok_row, None) is None
    ok_row["cite_ok"] = None  # an unlabelled question has no citation check
    assert classify(ok_row, None) is None


def test_clauses_retrieved_is_unknown_without_labels_or_without_a_record():
    assert clauses_retrieved(row(question(), answer())) is None
    assert clauses_retrieved(row(LEGAL_Q, legal_answer([]))) is None
    assert clauses_retrieved(row(LEGAL_Q, None)) is None


def test_failure_report_for_a_legal_row_names_the_expected_clause_and_what_was_cited():
    r = row(LEGAL_Q, legal_answer([("V76", "26", "1")], [("V76", "26", "3")]), ok=True)
    r["cite_ok"] = False
    text = render_failures("L1", "m", [r], [r])
    assert "wrong_citation" in text and "V76 26.1" in text and "retrieved clauses" in text
