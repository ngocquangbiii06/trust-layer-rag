"""The reference set for model grading: 50 answers that a person (Opus, then the user) grades by hand.

Usage:  python -m eval.grading build --stage L1 [--n 50] [--seed 20261009]
reads the recorded answers of a stage (no key, no network), picks `n` of them stratified by question
kind with a fixed seed, and writes eval/grading/reference_50.jsonl with empty columns
opus_faithful, opus_correct, human_faithful, human_correct. The graders see what the grading model sees:
the masked question, the answer, the passages sent to the answering model. Never the labels.
"""

import argparse
import json
import random
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REFERENCE = ROOT / "grading" / "reference_50.jsonl"
COLUMNS = ("opus_faithful", "opus_correct", "human_faithful", "human_correct")


def stratified_sample(items: list[dict], n: int, seed: int, key: str = "kind") -> list[dict]:
    """`n` items, each group taking a share proportional to its size (at least one), fixed by `seed`.

    Rounding is settled by giving the leftover places to the largest groups first."""
    groups: dict[str, list[dict]] = defaultdict(list)
    for item in items:
        groups[item[key]].append(item)
    if n >= len(items):
        return list(items)
    total = len(items)
    quota = {g: max(1, int(n * len(v) / total)) for g, v in groups.items()}
    order = sorted(groups, key=lambda g: (-len(groups[g]), g))
    while sum(quota.values()) < n:
        for g in order:
            if sum(quota.values()) < n and quota[g] < len(groups[g]):
                quota[g] += 1
    while sum(quota.values()) > n:
        for g in reversed(order):
            if sum(quota.values()) > n and quota[g] > 1:
                quota[g] -= 1
    rng = random.Random(seed)
    picked: list[dict] = []
    for g in sorted(groups):
        picked += rng.sample(groups[g], quota[g])
    return sorted(picked, key=lambda r: r["id"])


def reference_rows(rows: list[dict]) -> list[dict]:
    """One reference entry per answered question of a run (`rows` as returned by answer_eval.run)."""
    out = []
    for r in rows:
        a = r["answer"]
        if a is None:
            continue
        out.append({"id": r["q"]["id"], "kind": r["q"]["kind"], "question": a.question_masked,
                    "answer": a.answer, "passages": r["passages"],
                    "cited": [c.ref or c.heading for c in a.citations], **dict.fromkeys(COLUMNS)})
    return out


def write_reference(rows: list[dict], path: Path = REFERENCE) -> None:
    """Create a new review input; never erase grading work from an existing file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n"
    try:
        with path.open("x", encoding="utf-8", newline="\n") as output:
            output.write(text)
    except FileExistsError:
        raise SystemExit("Reference output exists; preserve its grades and choose a new --out.") from None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["build"])
    parser.add_argument("--stage", default="L1")
    parser.add_argument("--n", type=int, default=50)
    parser.add_argument("--seed", type=int, default=20261009)
    parser.add_argument("--out", type=Path, default=REFERENCE)
    args = parser.parse_args()
    from eval.answer_eval import build_llm, run
    from eval.live import STAGES

    stage = STAGES[args.stage]
    chunks, questions = stage.loader()
    result = run(build_llm("cached", prompt=stage.prompt), True, 0.0, stage.retriever(chunks), questions,
                 stage.top_k, stage.mode, stage.note)
    if result["cache"]["misses"] or any(row["answer"] is None for row in result["rows"]):
        raise SystemExit("Reference requires a complete replay; finish every recorded reply first.")
    entries = reference_rows(result["rows"])
    if len(entries) < args.n:
        raise SystemExit(f"Reference requires {args.n} answers; only {len(entries)} are available.")
    write_reference(stratified_sample(entries, args.n, args.seed), args.out)
    print(f"wrote {min(args.n, len(entries))} of {len(entries)} answered questions to {args.out}")


if __name__ == "__main__":
    main()
