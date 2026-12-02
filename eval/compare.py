"""Pair two retrieval runs question by question.

Usage:  python -m eval.compare A.json B.json [--metric khoan|dieu|all] [--k 5]

A question counts as right in a run when the metric's rank is within k. The table says how many
questions both runs get right, only A, only B, neither, and the exact McNemar p-value for "only A"
against "only B": it is small only when the two runs disagree in a lopsided way. A large p-value
means the data cannot tell the runs apart, not that they are equal.
"""

import argparse
import json
from pathlib import Path

from eval.stats import mcnemar_exact

RUNS = Path(__file__).resolve().parent / "results" / "runs"


def load_run(spec: str) -> dict:
    path = Path(spec)
    if not path.exists():
        path = RUNS / (spec if spec.endswith(".json") else spec + ".json")
    return json.loads(path.read_text(encoding="utf-8"))


def right(row: dict, metric: str, k: int) -> bool:
    rank = row[f"rank_{metric}"]
    return rank is not None and rank <= k


def compare(a: dict, b: dict, metric: str = "khoan", k: int = 5) -> dict:
    rows_a = {r["id"]: r for r in a["questions"]}
    rows_b = {r["id"]: r for r in b["questions"]}
    if rows_a.keys() != rows_b.keys():
        raise ValueError("the two runs scored different questions")
    both, only_a, only_b, neither = [], [], [], []
    for qid in rows_a:
        ra, rb = right(rows_a[qid], metric, k), right(rows_b[qid], metric, k)
        (both if ra and rb else only_a if ra else only_b if rb else neither).append(qid)
    return {"both": both, "only_a": only_a, "only_b": only_b, "neither": neither,
            "p": mcnemar_exact(len(only_a), len(only_b)), "n": len(rows_a)}


def render(a: dict, b: dict, result: dict, metric: str, k: int) -> str:
    lines = [f"A = {a['name']}", f"B = {b['name']}", f"metric {metric}@{k} over {result['n']} questions", "",
             f"both right   {len(result['both'])}", f"only A       {len(result['only_a'])}",
             f"only B       {len(result['only_b'])}", f"both wrong   {len(result['neither'])}",
             f"McNemar exact p = {result['p']:.4f}"]
    for label, key in (("only A", "only_a"), ("only B", "only_b")):
        if result[key]:
            lines.append(f"{label}: {', '.join(result[key])}")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("a")
    parser.add_argument("b")
    parser.add_argument("--metric", choices=["khoan", "dieu", "all"], default="khoan")
    parser.add_argument("--k", type=int, default=5)
    args = parser.parse_args()
    a, b = load_run(args.a), load_run(args.b)
    print(render(a, b, compare(a, b, args.metric, args.k), args.metric, args.k))


if __name__ == "__main__":
    main()
