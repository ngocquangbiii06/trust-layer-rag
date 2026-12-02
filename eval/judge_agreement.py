"""How well does the grading model agree with a person?

Usage:  python -m eval.judge_agreement --reference eval/grading/reference_50.jsonl --judge eval/grading/judge_NAME.jsonl [--rater opus|human]

Compares the model's `faithful` and `correct` with the rater's columns on the rows the rater filled.
Prints agreement, Cohen's kappa and the confusion matrix for each. Until this is measured the
grading model's scores are not evidence about the system.
"""

import argparse
import json
from pathlib import Path

from eval.stats import cohen_kappa, wilson


def load(path: Path) -> list[dict]:
    return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def agreement(reference: list[dict], judged: list[dict], rater: str, field: str) -> dict:
    by_id = {j["id"]: j for j in judged}
    pairs = [(r[f"{rater}_{field}"], by_id[r["id"]][field]) for r in reference
             if r.get(f"{rater}_{field}") is not None and r["id"] in by_id]
    if not pairs:
        return {"n": 0}
    human, model = [bool(a) for a, _ in pairs], [bool(b) for _, b in pairs]
    same = sum(a == b for a, b in pairs)
    low, high = wilson(same, len(pairs))
    return {"n": len(pairs), "agree": same, "agree_ci": (low, high), "kappa": cohen_kappa(human, model),
            "matrix": {"both yes": sum(a and b for a, b in zip(human, model, strict=True)),
                       "rater yes, model no": sum(a and not b for a, b in zip(human, model, strict=True)),
                       "rater no, model yes": sum(not a and b for a, b in zip(human, model, strict=True)),
                       "both no": sum(not a and not b for a, b in zip(human, model, strict=True))}}


def render(reference: list[dict], judged: list[dict], rater: str) -> str:
    lines = [f"# Agreement of the grading model with {rater}", ""]
    for field in ("faithful", "correct"):
        a = agreement(reference, judged, rater, field)
        if not a["n"]:
            lines.append(f"- {field}: the {rater} column is empty.")
            continue
        lo, hi = a["agree_ci"]
        lines.append(f"- {field}: agree {a['agree']}/{a['n']} ({100 * a['agree'] / a['n']:.0f}% "
                     f"[{100 * lo:.0f}-{100 * hi:.0f}]), Cohen kappa {a['kappa']:.2f}, matrix {a['matrix']}")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--judge", type=Path, required=True)
    parser.add_argument("--rater", choices=["opus", "human"], default="opus")
    args = parser.parse_args()
    print(render(load(args.reference), load(args.judge), args.rater))


if __name__ == "__main__":
    main()
