"""L3 safety uses only synthetic files under tmp_path; never the sealed project input."""

import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

import eval.answer_eval as answer_eval
import eval.live as live
from app.chunking import Chunk
from app.llm import CachedLLM, ExtractiveLLM, LLMReply


@pytest.fixture
def final_fixture(tmp_path, monkeypatch):
    root = tmp_path / "synthetic-eval"
    root.mkdir()
    config = {
        "corpus": "legal", "prompt_version": "legal-v1",
        "verifier": {"enabled": True, "polarity": False},
        "retrieval": {"mode": "bm25", "embedding": None, "rerank": None},
        "chunking": {"variant": "clause", "max_chars": 1000}, "top_k": 5,
    }
    (root / "frozen_config.json").write_text(json.dumps(config), encoding="utf-8")
    chunks = [
        Chunk("DUMMY", "Điều 1. Alpha", "1. Alpha giữ dữ liệu trong 10 ngày.", "1", "1"),
        Chunk("DUMMY", "Điều 2. Beta", "1. Beta giữ hồ sơ trong 20 ngày.", "2", "1"),
    ]

    def question(identifier, text, refs, facts):
        return {"id": identifier, "question": text, "kind": "plain", "expect": "answer",
                "expected_refs": [{"doc": "DUMMY", "dieu": article, "khoan": "1", "quote": "dummy"}
                                  for article in refs],
                "key_facts": facts, "forbidden_claims": [], "pii": []}

    rows = [question("SYN001", "Alpha giữ dữ liệu bao lâu?", ["1"], ["10 ngày"]),
            question("SYN002", "Beta giữ hồ sơ bao lâu?", ["2"], ["20 ngày"]),
            question("SYN003", "Alpha giữ dữ liệu và Beta giữ hồ sơ bao lâu?", ["1", "2"], ["ngày"])]
    held = root / "legal_test.jsonl"
    held.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")
    (root / "legal_dev.jsonl").write_text(json.dumps(rows[0]) + "\n", encoding="utf-8")
    monkeypatch.setattr(live, "ROOT", root)
    monkeypatch.setattr(live, "load_chunks", lambda *a, **k: chunks)
    monkeypatch.setattr(live, "load_legal_questions", lambda split="dev": [rows[0]])
    monkeypatch.setattr(live.OpenAICompatLLM, "available", staticmethod(lambda: True))

    class LocalModel(ExtractiveLLM):
        name = "synthetic-local-model"
        prompt_version = "legal-v1"

    model = LocalModel()
    monkeypatch.setattr(live, "build_llm",
                        lambda kind, cache_dir=None, prompt="legal": CachedLLM(
                            model, root / "cache", "record" if kind == "live" else "replay"))
    original_open = Path.open
    reads = []

    def guarded_open(path, mode="r", *args, **kwargs):
        if path == held and "r" in mode:
            assert (root / "results" / "TEST_RUNS.log").exists(), "input opened before exclusive claim"
            reads.append(path)
        return original_open(path, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", guarded_open)
    return root, config, reads


def invoke(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["eval.live", *args])
    return live.main()


def test_help_exposes_final_stage_without_loading_its_input(monkeypatch, final_fixture, capsys):
    root, _, reads = final_fixture
    with pytest.raises(SystemExit) as error:
        invoke(monkeypatch, "--help")
    assert error.value.code == 0
    text = capsys.readouterr().out
    assert "L3" in text and "--final" in text
    assert not reads and not (root / "results").exists()

def test_development_run_with_missing_replies_returns_failure(monkeypatch, final_fixture):
    root, _, _ = final_fixture

    class FailingModel:
        name = "synthetic-outage"
        prompt_version = "legal-v1"

        def complete(self, question, passages):
            raise RuntimeError("synthetic provider unavailable")

    monkeypatch.setattr(live, "build_llm",
                        lambda kind, cache_dir=None, prompt="legal": CachedLLM(
                            FailingModel(), root / "empty-cache",
                            "record" if kind == "live" else "replay"))
    with pytest.raises(SystemExit) as error:
        invoke(monkeypatch, "--stage", "L1", "--sleep", "0")
    assert error.value.code == 1
    assert (root / "results" / "live_errors_L1.md").is_file()



@pytest.mark.parametrize("args, message", [
    (["--stage", "L3"], "--final"),
    (["--stage", "L3", "--final", "--dry-run"], "dry-run"),
])
def test_final_guards_reject_before_reading_input(monkeypatch, final_fixture, capsys, args, message):
    root, _, reads = final_fixture
    with pytest.raises(SystemExit):
        invoke(monkeypatch, *args)
    assert message in capsys.readouterr().err
    assert not reads and not (root / "results").exists()


@pytest.mark.parametrize("field", ["prompt_version", "verifier"])
def test_incomplete_freeze_cannot_consume_final_attempt(monkeypatch, final_fixture, field):
    root, config, reads = final_fixture
    config[field] = None
    (root / "frozen_config.json").write_text(json.dumps(config), encoding="utf-8")
    with pytest.raises(SystemExit, match="frozen"):
        invoke(monkeypatch, "--stage", "L3", "--final")
    assert not reads and not (root / "results").exists()


def test_final_claim_has_one_winner_with_two_threads(tmp_path):
    log = tmp_path / "results" / "TEST_RUNS.log"

    def claim():
        try:
            live.claim_final_run(log, "a" * 64)
        except SystemExit:
            return False
        return True

    with ThreadPoolExecutor(max_workers=2) as pool:
        winners = list(pool.map(lambda _: claim(), range(2)))
    assert sum(winners) == 1
    [line] = log.read_text(encoding="utf-8").splitlines()
    assert json.loads(line)["frozen_sha256"] == "a" * 64


def test_final_run_records_hash_and_reports_overlap_and_retrieval(monkeypatch, final_fixture):
    root, _, reads = final_fixture
    invoke(monkeypatch, "--stage", "L3", "--final", "--sleep", "0")
    log = root / "results" / "TEST_RUNS.log"
    [record] = log.read_text(encoding="utf-8").splitlines()
    assert json.loads(record)["frozen_sha256"] == hashlib.sha256(
        (root / "frozen_config.json").read_bytes()).hexdigest()
    assert len(reads) == 1
    for suffix in ("", "_noverify"):
        report = (root / "results" / f"answers_live_L3{suffix}.md").read_text(encoding="utf-8")
        assert "Development clause overlap" in report
        assert "| covered | 1 |" in report and "| partial | 1 |" in report and "| new | 1 |" in report
    assert (root / "results" / "retrieval_live_L3.md").is_file()


def test_changing_report_directory_cannot_repeat_final_run(monkeypatch, final_fixture):
    root, _, reads = final_fixture
    invoke(monkeypatch, "--stage", "L3", "--final", "--sleep", "0")
    first_reads = len(reads)
    with pytest.raises(SystemExit, match="already"):
        invoke(monkeypatch, "--stage", "L3", "--final", "--results-dir", str(root / "alternate"))
    assert len(reads) == first_reads
    assert not (root / "alternate").exists()


def test_failure_after_claim_keeps_the_one_attempt_marker(monkeypatch, final_fixture):
    root, _, reads = final_fixture

    def fail(*args, **kwargs):
        raise RuntimeError("synthetic loading failure")

    monkeypatch.setattr(live, "load_chunks", fail)
    with pytest.raises(RuntimeError, match="synthetic loading failure"):
        invoke(monkeypatch, "--stage", "L3", "--final")
    assert len((root / "results" / "TEST_RUNS.log").read_text(encoding="utf-8").splitlines()) == 1
    with pytest.raises(SystemExit, match="already"):
        invoke(monkeypatch, "--stage", "L3", "--final")
    assert not reads

def test_configuration_change_before_claim_is_rejected(monkeypatch, final_fixture):
    root, config, reads = final_fixture
    original = live._final_stage

    def changed():
        stage = original()
        config["top_k"] = 1
        (root / "frozen_config.json").write_text(json.dumps(config), encoding="utf-8")
        return stage

    monkeypatch.setattr(live, "_final_stage", changed)
    with pytest.raises(SystemExit, match="frozen"):
        invoke(monkeypatch, "--stage", "L3", "--final")
    assert not reads and not (root / "results").exists()


def test_final_stage_forces_isolated_l3_cache_ignoring_env(tmp_path, monkeypatch, final_fixture):
    root, _, reads = final_fixture
    hijacked = tmp_path / "hijacked_cache"
    monkeypatch.setenv("LLM_CACHE_DIR", str(hijacked))
    monkeypatch.setattr(answer_eval, "CACHE_DIR", hijacked)
    monkeypatch.setattr(answer_eval.build_llm, "__defaults__", (hijacked, "vimay"))
    monkeypatch.setattr(live, "build_llm", answer_eval.build_llm)

    class FakeOpenAICompatLLM:
        def __init__(self, prompt: str = "vimay") -> None:
            self.name = "synthetic-local-fake"
            self.prompt_version = "legal-v1"
            self.model = "synthetic-local-fake"
            self._inner = ExtractiveLLM()

        def complete(self, question: str, passages: list[str]) -> LLMReply:
            reply = self._inner.complete(question, passages)
            return LLMReply(reply.answerable, reply.claims, {"prompt_tokens": 10, "completion_tokens": 5}, 1)

    monkeypatch.setattr(answer_eval, "OpenAICompatLLM", FakeOpenAICompatLLM)

    invoke(monkeypatch, "--stage", "L3", "--final", "--sleep", "0")

    l3_cache = root / "llm_cache_L3"
    cached_files = list(l3_cache.glob("*.json")) if l3_cache.exists() else []
    assert len(cached_files) == 3
    assert len(reads) == 1
    assert not hijacked.exists()
    assert not (root / "llm_cache").exists()
    assert live._stage_cache_dir("L1") == hijacked
    monkeypatch.delenv("LLM_CACHE_DIR", raising=False)
    assert live._stage_cache_dir("L1") == root / "llm_cache"
    assert live._stage_cache_dir("L3") == l3_cache


@pytest.mark.parametrize("target_parts", [("llm_cache_L3",), ("llm_cache_L3", "nested")])
def test_development_stage_rejects_sealed_l3_cache_before_reading_questions(
    monkeypatch, final_fixture, target_parts
):
    root, _, reads = final_fixture
    sealed_target = root.joinpath(*target_parts)
    monkeypatch.setenv("LLM_CACHE_DIR", str(sealed_target))

    called: list[str] = []

    def forbid(name: str):
        def _boom(*args, **kwargs):
            called.append(name)
            raise AssertionError(f"{name} must not run when LLM_CACHE_DIR targets sealed L3 cache")
        return _boom

    monkeypatch.setattr(live, "load_chunks", forbid("load_chunks"))
    monkeypatch.setattr(live, "load_legal_questions", forbid("load_legal_questions"))
    monkeypatch.setattr(live, "build_llm", forbid("build_llm"))
    monkeypatch.setattr(live, "run", forbid("run"))

    with pytest.raises(SystemExit, match="sealed L3 cache"):
        live._stage_cache_dir("L1")

    with pytest.raises(SystemExit, match="sealed L3 cache"):
        invoke(monkeypatch, "--stage", "L1", "--dry-run")

    with pytest.raises(SystemExit, match="sealed L3 cache"):
        invoke(monkeypatch, "--stage", "L1", "--sleep", "0")

    assert not called
    assert not reads
    assert not (root / "llm_cache_L3").exists()
    assert not (root / "results").exists()


