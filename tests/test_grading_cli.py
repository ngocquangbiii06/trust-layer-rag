"""Reference generation must not publish a biased subset or overwrite review work."""

import json
import sys
from types import SimpleNamespace

import pytest

import eval.answer_eval as answer_eval
import eval.grading as grading
import eval.live as live


@pytest.fixture
def synthetic_replay(monkeypatch):
    answer = SimpleNamespace(question_masked="Câu hỏi giả lập?", answer="Nội dung.", citations=[])
    rows = [
        {"q": {"id": "SYN01", "kind": "plain"}, "answer": answer, "passages": ["Nguồn giả"]},
        {"q": {"id": "SYN02", "kind": "plain"}, "answer": answer, "passages": ["Nguồn giả"]},
    ]
    result = {"rows": rows, "cache": {"misses": 0}}
    stage = SimpleNamespace(
        prompt="legal", top_k=5, mode="bm25", note="", polarity=False,
        loader=lambda: ([], []), retriever=lambda chunks: object(),
    )
    monkeypatch.setattr(live, "STAGES", {"L1": stage})
    monkeypatch.setattr(answer_eval, "build_llm", lambda *args, **kwargs: object())
    monkeypatch.setattr(answer_eval, "run", lambda *args, **kwargs: result)
    return result


def invoke(monkeypatch, path, n=2):
    monkeypatch.setattr(sys, "argv", [
        "eval.grading", "build", "--stage", "L1", "--n", str(n), "--out", str(path),
    ])
    grading.main()


@pytest.mark.parametrize("has_existing_file", [False, True])
def test_incomplete_cache_does_not_publish_reference(
    synthetic_replay, monkeypatch, tmp_path, has_existing_file,
):
    path = tmp_path / "reference.jsonl"
    previous = b"previous review bytes\n"
    if has_existing_file:
        path.write_bytes(previous)
    synthetic_replay["rows"][1]["answer"] = None
    synthetic_replay["cache"]["misses"] = 1
    with pytest.raises(SystemExit, match="complete"):
        invoke(monkeypatch, path)
    assert path.read_bytes() == previous if has_existing_file else not path.exists()


def test_non_cache_replay_error_cannot_be_silently_dropped(
    synthetic_replay, monkeypatch, tmp_path,
):
    path = tmp_path / "reference.jsonl"
    synthetic_replay["rows"][1]["answer"] = None
    with pytest.raises(SystemExit, match="complete"):
        invoke(monkeypatch, path)
    assert not path.exists()


def test_requested_reference_size_cannot_be_silently_reduced(
    synthetic_replay, monkeypatch, tmp_path,
):
    path = tmp_path / "reference.jsonl"
    with pytest.raises(SystemExit, match="50"):
        invoke(monkeypatch, path, n=50)
    assert not path.exists()


def test_reference_generation_keeps_existing_opus_grades(
    synthetic_replay, monkeypatch, tmp_path,
):
    path = tmp_path / "reference.jsonl"
    previous = json.dumps({"id": "SYN01", "opus_faithful": True}).encode()
    path.write_bytes(previous)
    with pytest.raises(SystemExit, match="exists"):
        invoke(monkeypatch, path)
    assert path.read_bytes() == previous


def test_complete_replay_creates_requested_ungraded_reference(
    synthetic_replay, monkeypatch, tmp_path,
):
    path = tmp_path / "reference.jsonl"
    invoke(monkeypatch, path)
    entries = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert len(entries) == 2
    assert {row["id"] for row in entries} == {"SYN01", "SYN02"}
    assert all(row[column] is None for row in entries for column in grading.COLUMNS)
    assert all("expected_refs" not in row and "key_facts" not in row for row in entries)

