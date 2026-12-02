import json

import httpx
import pytest

from eval.grading import COLUMNS, reference_rows, stratified_sample
from eval.judge import Judge, grade_file, judge_key
from eval.judge_agreement import agreement, render


class FakeClient:
    def __init__(self, verdict):
        self.verdict, self.calls = verdict, 0

    def _post(self, body):
        self.calls += 1
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(self.verdict)}}]},
                              request=httpx.Request("POST", "http://x"))


def test_judge_needs_a_model_that_differs_from_the_answering_model(monkeypatch, tmp_path):
    monkeypatch.delenv("JUDGE_MODEL", raising=False)
    with pytest.raises(RuntimeError):
        Judge(cache_dir=tmp_path, client=FakeClient({}))
    monkeypatch.setenv("LLM_MODEL", "same-model")
    with pytest.raises(RuntimeError):
        Judge("same-model", tmp_path, FakeClient({}))


def test_verdicts_are_recorded_and_replayed_without_a_second_call(tmp_path):
    client = FakeClient({"faithful": True, "correct": False, "reason": "thiếu ý"})
    judge = Judge("other-model", tmp_path, client)
    first = judge.grade("Hỏi?", "Đáp [1]", ["Điều 1\n1. Nội dung."])
    again = judge.grade("Hỏi?", "Đáp [1]", ["Điều 1\n1. Nội dung."])
    assert first == again and (first.faithful, first.correct) == (True, False)
    assert client.calls == 1 and judge.hits == 1
    assert judge.cached("Hỏi?", "Đáp [1]", ["Điều 1\n1. Nội dung."]) and not judge.cached("Khác?", "x", [])
    stored = next(tmp_path.glob("*.json")).read_text(encoding="utf-8")
    assert "Bearer" not in stored and "api_key" not in stored


def test_the_key_depends_on_model_question_answer_and_passages():
    base = judge_key("m", "q", "a", ["p"])
    assert len({base, judge_key("m2", "q", "a", ["p"]), judge_key("m", "q2", "a", ["p"]),
                judge_key("m", "q", "a2", ["p"]), judge_key("m", "q", "a", ["p2"])}) == 5


def test_grade_file_returns_one_verdict_per_row(tmp_path):
    judge = Judge("other", tmp_path, FakeClient({"faithful": True, "correct": True, "reason": ""}))
    rows = [{"id": "A", "question": "q", "answer": "a", "passages": []}]
    assert grade_file(rows, judge) == [{"id": "A", "faithful": True, "correct": True, "reason": ""}]


def test_stratified_sample_is_proportional_seeded_and_exact():
    items = [{"id": f"{k}{i}", "kind": k} for k, n in (("a", 60), ("b", 30), ("c", 10)) for i in range(n)]
    pick = stratified_sample(items, 20, seed=1)
    assert len(pick) == 20 and pick == stratified_sample(items, 20, seed=1) != stratified_sample(items, 20, seed=2)
    counts = {k: sum(1 for p in pick if p["kind"] == k) for k in "abc"}
    assert counts == {"a": 12, "b": 6, "c": 2}
    assert len(stratified_sample(items[:5], 50, seed=1)) == 5
    tiny = [{"id": "x", "kind": "x"}] + [{"id": f"y{i}", "kind": "y"} for i in range(40)]
    assert any(p["kind"] == "x" for p in stratified_sample(tiny, 10, seed=1))  # a small group is not dropped


def test_reference_rows_hide_labels_and_leave_the_grading_columns_empty():
    class A:
        question_masked, answer, citations = "Hỏi [SDT]?", "Đáp [1]", []

    rows = [{"q": {"id": "LD001", "kind": "plain", "expected_refs": [1], "key_facts": ["x"]}, "answer": A,
             "passages": ["Điều 1"]}, {"q": {"id": "LD002", "kind": "plain"}, "answer": None, "passages": []}]
    [entry] = reference_rows(rows)
    assert set(COLUMNS) <= set(entry) and all(entry[c] is None for c in COLUMNS)
    assert "expected_refs" not in entry and "key_facts" not in entry and entry["question"] == "Hỏi [SDT]?"


def test_agreement_counts_only_rows_the_rater_filled():
    ref = [{"id": "1", "opus_faithful": True}, {"id": "2", "opus_faithful": False},
           {"id": "3", "opus_faithful": True}, {"id": "4", "opus_faithful": None}]
    judged = [{"id": "1", "faithful": True}, {"id": "2", "faithful": True}, {"id": "3", "faithful": True},
              {"id": "4", "faithful": False}]
    a = agreement(ref, judged, "opus", "faithful")
    assert a["n"] == 3 and a["agree"] == 2 and a["matrix"]["rater no, model yes"] == 1
    assert "the human column is empty" in render(ref, judged, "human")
