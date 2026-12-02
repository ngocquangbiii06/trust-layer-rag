"""How much of a question's wording is copied from the clause that answers it?

A high overlap means keyword search alone can find the answer, so retrieval numbers for that kind
of question flatter the system. `paraphrase` questions are written to have low overlap.

Usage:  python -m eval.label_stats [--file eval/legal_dev.jsonl] [--out eval/results/legal_dev_overlap.md]
"""

import argparse
import json
import statistics
from collections import defaultdict
from pathlib import Path

from app.corpus import load_chunks
from app.text import fold
from app.verify import _content_words

ROOT = Path(__file__).resolve().parent


def overlap(question: str, clause_text: str) -> float:
    """Share of the question's content words (accent-folded) that also occur in the clause."""
    asked = _content_words(fold(question))
    return len(asked & _content_words(fold(clause_text))) / len(asked) if asked else 0.0


def table(rows: list[dict], chunks) -> list[tuple[str, int, float, float, float]]:
    by_address = defaultdict(list)
    for c in chunks:
        by_address[(c.doc_id, c.dieu, c.khoan)].append(c.index_text)
    per_kind: dict[str, list[float]] = defaultdict(list)
    for r in rows:
        if r["expect"] != "answer":
            continue
        clause = " ".join(t for ref in r["expected_refs"]
                          for t in by_address[(ref["doc"], ref["dieu"], ref["khoan"])])
        per_kind[r["kind"]].append(overlap(r["question"], clause))
    return [(kind, len(v), statistics.mean(v), min(v), max(v)) for kind, v in sorted(per_kind.items())]


def render(path: Path, result) -> str:
    lines = [f"# Độ trùng từ giữa câu hỏi và khoản đáp án ({path.name})", "",
             "Tỷ lệ từ nội dung của câu hỏi (đã bỏ dấu, bỏ từ dừng) cũng xuất hiện trong khoản đáp án. "
             "Sinh bởi `python -m eval.label_stats`.", "",
             "| kind | số câu | trung bình | thấp nhất | cao nhất |", "|---|---|---|---|---|"]
    lines += [f"| {k} | {n} | {m:.2f} | {lo:.2f} | {hi:.2f} |" for k, n, m, lo, hi in result]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", default=str(ROOT / "legal_dev.jsonl"))
    parser.add_argument("--out", default=str(ROOT / "results" / "legal_dev_overlap.md"))
    args = parser.parse_args()
    path = Path(args.file)
    rows = [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    report = render(path, table(rows, load_chunks("legal")))
    Path(args.out).write_text(report, encoding="utf-8", newline="\n")
    print(report)


if __name__ == "__main__":
    main()
