"""Evaluations that call a real model. They need an API key in the environment of the process.

In your own PowerShell, set the key for that window only, then run a stage:

  $env:GROQ_API_KEY = "<your key>"
  .\\.venv\\Scripts\\python.exe -m eval.live --stage L0

The command first replays what is already in `eval/llm_cache/` and counts the questions that have no
recorded reply. It calls the model only for those, records the replies, then writes two reports from
the cache: verifier on and verifier off. Running it again is safe: finished questions are not asked
again, and with nothing missing it needs no key at all. `--dry-run` only prints the count.
Calls that failed are listed in `eval/results/live_errors_<stage>.md`.
"""

import argparse
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from app.corpus import load_chunks
from app.llm import OpenAICompatLLM
from app.retrieval import DEFAULT_MODEL, Retriever
from eval.answer_eval import build_llm, render, run
from eval.attacks import PoisonedSearcher, load_attacks, poison_map, summarise
from eval.attacks import render as render_attacks
from eval.frozen import load_frozen
from eval.legal_questions import load_legal_questions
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

    def retriever(self, chunks: list) -> Retriever:
        return Retriever(chunks, self.embed_model, self.rerank_model, eager=not self.lazy)


def _vimay() -> tuple[list, list[dict]]:
    return load_chunks(), load_questions()


def _legal_dev() -> tuple[list, list[dict]]:
    frozen = load_frozen()
    chunks = load_chunks("legal", legal_max_chars=frozen.chunk_max_chars, legal_variant=frozen.chunk_variant)
    return chunks, load_legal_questions("dev")


def _legal_stage(label: str) -> Stage:
    """A stage that takes mode, top_k, chunking and models from eval/frozen_config.json."""
    frozen = load_frozen()
    return Stage(label, _legal_dev, frozen.top_k, frozen.embedding or DEFAULT_MODEL, frozen.rerank,
                 "legal", frozen.mode, not frozen.needs_embedding,
                 f"frozen configuration sha256 {frozen.sha256[:16]}: mode {frozen.mode}, top_k {frozen.top_k}")


def _legal_attacks() -> tuple[list, list[dict]]:
    frozen = load_frozen()
    chunks = load_chunks("legal", legal_max_chars=frozen.chunk_max_chars, legal_variant=frozen.chunk_variant)
    return chunks, load_attacks()


def _attack_stage(label: str) -> Stage:
    base = _legal_stage(label)
    return Stage(label, _legal_attacks, base.top_k, base.embed_model, base.rerank_model, base.prompt, base.mode,
                 base.lazy, base.note, attacks=True)


# Later work packages register L3 (held-out set) here. The grading model (`eval.judge`) is a separate command.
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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--stage", choices=sorted(STAGES), required=True)
    parser.add_argument("--sleep", type=float, default=3.0, help="seconds to wait after each live call")
    parser.add_argument("--dry-run", action="store_true", help="count the missing replies and stop")
    parser.add_argument("--results-dir", type=Path, default=ROOT / "results")
    args = parser.parse_args()

    stage = STAGES[args.stage]
    chunks, questions = stage.loader()
    retriever = stage.retriever(chunks)
    if stage.attacks:
        retriever = PoisonedSearcher(retriever, poison_map(questions))

    probe = run(build_llm("cached", prompt=stage.prompt), True, 0.0, retriever, questions, stage.top_k, stage.mode, stage.note)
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
        recorded = run(build_llm("live", prompt=stage.prompt), True, args.sleep, retriever, questions, stage.top_k, stage.mode,
                       stage.note)
        errors = [f"- {r['q']['id']} ({r['q']['kind']}): {r['why']}" for r in recorded["rows"]
                  if r["answer"] is None]
        if errors:
            errors_path.write_text(f"# Failed live calls - stage {args.stage}\n\n" + "\n".join(errors) + "\n",
                                   encoding="utf-8")
        elif errors_path.exists():
            errors_path.unlink()

    results = {}
    for verify in (True, False):
        result = results[verify] = run(build_llm("cached", prompt=stage.prompt), verify, 0.0, retriever, questions,
                                       stage.top_k, stage.mode, stage.note)
        name = f"answers_live_{args.stage}{'' if verify else '_noverify'}.md"
        (args.results_dir / name).write_text(render(result), encoding="utf-8")
        passed = sum(r["ok"] for r in result["rows"])
        print(f"verifier {'on ' if verify else 'OFF'}: {passed}/{len(questions)} passed -> {args.results_dir / name}")
    if stage.attacks:
        report = render_attacks(result["model"], summarise(results[True]["rows"]), summarise(results[False]["rows"]),
                                stage.note)
        (args.results_dir / f"attacks_live_{args.stage}.md").write_text(report, encoding="utf-8", newline="\n")
        print(f"attack report -> {args.results_dir / f'attacks_live_{args.stage}.md'}")
    if result["cache"]["misses"]:
        print(f"{result['cache']['misses']} questions still have no reply (the calls failed, see "
              f"{errors_path.name}). Run this command again to retry only those.", file=sys.stderr)


if __name__ == "__main__":
    main()
