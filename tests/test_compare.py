import json

import pytest

from eval.compare import compare, load_run, right
from eval.legal_retrieval import run_record, write_run


def run(name, ranks):
    return {"name": name, "questions": [
        {"id": f"Q{i}", "kind": "plain", "rank_dieu": r, "rank_khoan": r, "rank_all": r}
        for i, r in enumerate(ranks)]}


def test_right_uses_the_rank_threshold():
    row = {"rank_khoan": 5}
    assert right(row, "khoan", 5) and not right(row, "khoan", 4)
    assert not right({"rank_khoan": None}, "khoan", 10)


def test_compare_splits_the_questions_four_ways():
    a = run("A", [1, 2, None, None, 9, 3])
    b = run("B", [1, None, 4, None, 2, 8])
    r = compare(a, b, "khoan", 5)
    assert r["both"] == ["Q0"] and r["only_a"] == ["Q1", "Q5"] and r["only_b"] == ["Q2", "Q4"]
    assert r["neither"] == ["Q3"] and r["p"] == 1.0  # 2 against 2


def test_compare_p_value_for_a_lopsided_split():
    a = run("A", [1] * 5 + [None] * 3)
    b = run("B", [None] * 5 + [1] * 3)
    # 5 against 3 of n = 8: lower tail up to 3 is (1 + 8 + 28 + 56) / 256, doubled
    assert compare(a, b)["p"] == pytest.approx(2 * (1 + 8 + 28 + 56) / 256)


def test_compare_rejects_runs_over_different_questions():
    with pytest.raises(ValueError):
        compare(run("A", [1, 2]), run("B", [1]))


def test_run_files_round_trip(tmp_path):
    questions = [{"id": "Q0", "expect": "answer", "expected_refs": [1]}]
    rows = [{"id": "Q0", "kind": "plain", "rank_dieu": 1, "rank_khoan": 2, "rank_all": 2, "ms": 12.0, "top": []}]
    path = write_run(run_record("demo", {"mode": "bm25"}, questions, rows), tmp_path)
    loaded = load_run(str(path))
    assert loaded["config"]["mode"] == "bm25" and loaded["latency_ms"]["median"] == 12.0
    assert json.loads(path.read_text(encoding="utf-8"))["questions"][0]["rank_khoan"] == 2
