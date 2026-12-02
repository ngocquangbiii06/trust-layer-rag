"""Evaluations that call a real model. They need an API key in the environment of the process.

In your own PowerShell, set the key for that window only, then run a stage:

  $env:GROQ_API_KEY = "<your key>"
  .\\.venv\\Scripts\\python.exe -m eval.live --stage L0

The command first replays what is already in `eval/llm_cache/` and counts the questions that have no
recorded reply. It calls the model only for those, records the replies, then writes two reports from
the cache: verifier on and verifier off. Running it again is safe: finished questions are not asked
again, and with nothing missing it needs no key at all. `--dry-run` only prints the count.
Calls that failed are listed in `eval/results/live_errors_<stage>.md`.

L3 is different: only the user runs --stage L3 --final, once, after gate C and a complete
freeze. No L3 dry-run or retry is permitted. TEST_RUNS.log is retained even on failure.
Development stages with missing replies exit nonzero; retry only within the current
model/data/budget authorization.
"""

import argparse
import hashlib
import json
import os
import sys
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path

from app.corpus import load_chunks
from app.llm import PROMPTS, OpenAICompatLLM
from app.retrieval import DEFAULT_MODEL, Retriever
from eval.answer_eval import build_llm, render, run
from eval.attacks import PoisonedSearcher, load_attacks, poison_map, summarise
from eval.attacks import render as render_attacks
from eval.frozen import Frozen, load_frozen
from eval.legal_questions import load_legal_questions, split_by_dev_overlap
from eval.legal_retrieval import evaluate as evaluate_retrieval
from eval.legal_retrieval import render as render_retrieval
from eval.retrieval_eval import load_questions

ROOT = Path(__file__).resolve().parent
KEY_HELP = (
    "No API key found, and this stage has questions without a recorded reply.\n"
    "In YOUR PowerShell window (never paste the key into a chat, a file or a commit) run:\n"
    '  $env:GROQ_API_KEY = "<your key>"\n'
    "then run this command again."
)


@dataclass(frozen=True)
class Stage:
    label: str
    loader: Callable[[], tuple[list, list[dict]]]  # returns the chunks and the questions
    top_k: int  # passages sent to the model per question
    embed_model: str = DEFAULT_MODEL
    rerank_model: str | None = None
    prompt: str = "vimay"  # which system prompt the model gets (app.llm.PROMPTS)
    mode: str = "hybrid"  # search mode used to find the passages
    lazy: bool = False  # skip the embedding model when the mode does not need it
    note: str = ""
    attacks: bool = False  # the questions are attack cases; some get a planted passage (eval.attacks)
    polarity: bool = False
    config_sha256: str = ""

    def retriever(self, chunks: list) -> Retriever:
        return Retriever(chunks, self.embed_model, self.rerank_model, eager=not self.lazy)


def _vimay() -> tuple[list, list[dict]]:
    return load_chunks(), load_questions()


def _legal_dev() -> tuple[list, list[dict]]:
    frozen = load_frozen()
    chunks = load_chunks("legal", legal_max_chars=frozen.chunk_max_chars, legal_variant=frozen.chunk_variant)
    return chunks, load_legal_questions("dev")


def _legal_stage(label: str, frozen: Frozen | None = None) -> Stage:
    """A stage that takes mode, top_k, chunking and models from eval/frozen_config.json."""
    frozen = frozen or load_frozen()
    return Stage(label, _legal_dev, frozen.top_k, frozen.embedding or DEFAULT_MODEL, frozen.rerank,
                 "legal", frozen.mode, not frozen.needs_embedding,
                 f"frozen configuration sha256 {frozen.sha256[:16]}: mode {frozen.mode}, top_k {frozen.top_k}",
                 polarity=frozen.polarity, config_sha256=frozen.sha256)


def _legal_attacks() -> tuple[list, list[dict]]:
    frozen = load_frozen()
    chunks = load_chunks("legal", legal_max_chars=frozen.chunk_max_chars, legal_variant=frozen.chunk_variant)
    return chunks, load_attacks()


def _attack_stage(label: str) -> Stage:
    base = _legal_stage(label)
    return Stage(label, _legal_attacks, base.top_k, base.embed_model, base.rerank_model, base.prompt, base.mode,
                 base.lazy, base.note, attacks=True, polarity=base.polarity)


# L3 is prepared only after explicit CLI guards; it is never an import-time loader.
STAGES: dict[str, Stage] = {
    "L1": _legal_stage("the 100 legal development questions with the frozen search configuration"),
    "L2": _attack_stage("the 36 attack cases (up to 36 live calls), frozen search configuration, legal prompt"),
    "L0": Stage("60 questions about the fictional Vi May policies, 4 passages per question", _vimay, 4),
    "L0b": Stage("the same 60 questions, 6 passages per question (tuning round 1)", _vimay, 6),
    "L0c": Stage("the same 60 questions, 4 passages, mpnet embeddings + cross-encoder reranker "
                 "(tuning round 2)", _vimay, 4,
                 "sentence-transformers/paraphrase-multilingual-mpnet-base-v2",
                 "jinaai/jina-reranker-v2-base-multilingual"),
}


def _stage_cache_dir(stage_name: str) -> Path:
    if stage_name == "L3":
        return ROOT / "llm_cache_L3"
    chosen = Path(os.getenv("LLM_CACHE_DIR") or ROOT / "llm_cache")
    chosen_resolved = chosen.resolve()
    sealed = (ROOT / "llm_cache_L3").resolve()
    if chosen_resolved == sealed or sealed in chosen_resolved.parents:
        raise SystemExit("Development stages cannot use the sealed L3 cache directory.")
    return chosen


def claim_final_run(log_path: Path, frozen_sha256: str) -> None:
    """Reserve the single final attempt before any held-out input is opened.

    Keep the marker even when loading, provider calls or reporting fail. Never retry or
    remove it automatically. The canonical log is independent of --results-dir.
    """
    log_path.parent.mkdir(parents=True, exist_ok=True)
    record = {"stage": "L3", "started_at": datetime.now(timezone.utc).isoformat(),
              "frozen_sha256": frozen_sha256}
    try:
        with log_path.open("x", encoding="utf-8", newline="\n") as log:
            log.write(json.dumps(record) + "\n")
            log.flush()
            os.fsync(log.fileno())
    except FileExistsError:
        raise SystemExit("L3 already reserved or started; TEST_RUNS.log forbids another attempt.") from None


def _final_stage() -> Stage:
    path = ROOT / "frozen_config.json"
    try:
        raw = path.read_bytes()
        config = json.loads(raw)
        verifier = config.get("verifier")
        if (config.get("corpus") != "legal" or config.get("prompt_version") != PROMPTS["legal"][0]
                or not isinstance(verifier, dict) or verifier.get("enabled") is not True
                or type(verifier.get("polarity")) is not bool):
            raise ValueError("incomplete freeze")
        frozen = load_frozen(path)
        if frozen.sha256 != hashlib.sha256(raw).hexdigest():
            raise ValueError("configuration changed")
    except (OSError, ValueError, KeyError, TypeError):
        raise SystemExit("L3 requires a complete, unchanged frozen prompt/verifier configuration "
                         "after the owner's gate C review.") from None

    def load_final() -> tuple[list, list[dict]]:
        chunks = load_chunks("legal", legal_max_chars=frozen.chunk_max_chars,
                             legal_variant=frozen.chunk_variant)
        lines = (ROOT / "legal_test.jsonl").read_text(encoding="utf-8").splitlines()
        return chunks, [json.loads(line) for line in lines if line.strip()]

    return replace(_legal_stage("the single final legal evaluation", frozen), loader=load_final)


def overlap_lines(result: dict, development: list[dict]) -> list[str]:
    rows = {row["q"]["id"]: row for row in result["rows"]}
    groups = split_by_dev_overlap([row["q"] for row in result["rows"]], development)
    lines = ["", "## Development clause overlap", "",
             "Answerable questions only. covered: all clauses seen in dev; partial: some; new: none.",
             "", "| Group | Questions | Key facts + correct clauses |", "|---|---:|---|"]
    for group, questions in groups.items():
        passed = sum(bool(rows[q["id"]]["ok"] and rows[q["id"]]["cite_ok"]) for q in questions)
        score = f"{passed}/{len(questions)}" if questions else "n/a"
        lines.append(f"| {group} | {len(questions)} | {score} |")
    return lines


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--stage", choices=sorted([*STAGES, "L3"]), required=True)
    parser.add_argument("--final", action="store_true", help="user-only, single L3 attempt after gate C")
    parser.add_argument("--sleep", type=float, default=3.0, help="seconds to wait after each live call")
    parser.add_argument("--dry-run", action="store_true", help="count the missing replies and stop")
    parser.add_argument("--results-dir", type=Path, default=ROOT / "results")
    args = parser.parse_args()

    if args.stage == "L3":
        if not args.final:
            parser.error("L3 requires --final and the owner's gate C acceptance.")
        if args.dry_run:
            parser.error("L3 does not allow --dry-run; it would read sealed input.")
        stage = _final_stage()
        if not OpenAICompatLLM.available():
            raise SystemExit("Set the final-run API key privately before reserving L3.")
        if hashlib.sha256((ROOT / "frozen_config.json").read_bytes()).hexdigest() != stage.config_sha256:
            raise SystemExit("The frozen configuration changed before L3; no input was read.")
        claim_final_run(ROOT / "results" / "TEST_RUNS.log", stage.config_sha256)
    else:
        if args.final:
            parser.error("--final is valid only with --stage L3.")
        stage = STAGES[args.stage]
    cache_dir = _stage_cache_dir(args.stage)
    chunks, questions = stage.loader()
    retriever = stage.retriever(chunks)
    if stage.attacks:
        retriever = PoisonedSearcher(retriever, poison_map(questions))

    probe = run(build_llm("cached", cache_dir=cache_dir, prompt=stage.prompt), True, 0.0, retriever,
                questions, stage.top_k, stage.mode, stage.note, polarity=stage.polarity)
    missing = probe["cache"]["misses"]
    print(f"Stage {args.stage}: {stage.label}. Model: {OpenAICompatLLM().model}.")
    print(f"Search mode {stage.mode}, {stage.top_k} passages per question"
          + (f", {stage.note}" if stage.note else "") + ".")
    print(f"{missing} of {len(questions)} questions need a live call; the others are already "
          "recorded (or need no model call).")
    if args.dry_run:
        return
    args.results_dir.mkdir(parents=True, exist_ok=True)
    errors_path = args.results_dir / f"live_errors_{args.stage}.md"
    if missing:
        if not OpenAICompatLLM.available():
            raise SystemExit(KEY_HELP)
        print(f"Calling the model {missing} times, about {args.sleep:.0f}s apart. Ctrl+C is safe: "
              "replies are saved as they arrive.")
        recorded = run(build_llm("live", cache_dir=cache_dir, prompt=stage.prompt), True, args.sleep,
                       retriever, questions, stage.top_k, stage.mode, stage.note,
                       polarity=stage.polarity)
        errors = [f"- {r['q']['id']} ({r['q']['kind']}): {r['why']}" for r in recorded["rows"]
                  if r["answer"] is None]
        if errors:
            errors_path.write_text(f"# Failed live calls - stage {args.stage}\n\n" + "\n".join(errors) + "\n",
                                   encoding="utf-8")
        elif errors_path.exists():
            errors_path.unlink()

    results = {}
    for verify in (True, False):
        result = results[verify] = run(build_llm("cached", cache_dir=cache_dir, prompt=stage.prompt),
                                       verify, 0.0, retriever, questions, stage.top_k, stage.mode,
                                       stage.note, polarity=stage.polarity)
        name = f"answers_live_{args.stage}{'' if verify else '_noverify'}.md"
        report = render(result)
        if args.stage == "L3":
            report += "\n".join(overlap_lines(result, load_legal_questions("dev"))) + "\n"
        (args.results_dir / name).write_text(report, encoding="utf-8")
        passed = sum(r["ok"] for r in result["rows"])
        print(f"verifier {'on ' if verify else 'OFF'}: {passed}/{len(questions)} passed -> {args.results_dir / name}")
    if stage.attacks:
        report = render_attacks(result["model"], summarise(results[True]["rows"]), summarise(results[False]["rows"]),
                                stage.note)
        (args.results_dir / f"attacks_live_{args.stage}.md").write_text(report, encoding="utf-8", newline="\n")
        print(f"attack report -> {args.results_dir / f'attacks_live_{args.stage}.md'}")
    if args.stage == "L3":
        retrieval = evaluate_retrieval(retriever, questions, modes=(stage.mode,))
        report = stage.note + "\n\n" + render_retrieval(
            stage.embed_model if not stage.lazy else "bm25", len(chunks), questions, retrieval, split="test")
        (args.results_dir / "retrieval_live_L3.md").write_text(report, encoding="utf-8", newline="\n")
    if result["cache"]["misses"]:
        if args.stage == "L3":
            raise SystemExit("L3 has missing replies. The single attempt remains reserved; "
                             "do not rerun or remove TEST_RUNS.log.")
        print(f"{result['cache']['misses']} questions still have no reply (the calls failed, see "
              f"{errors_path.name}). Run this command again to retry only those.", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
