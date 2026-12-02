"""Switch off one part of the BM25 search at a time and see what the legal dev questions lose.

Usage:  python -m eval.ablation_bm25

Parts: bigrams, accent folding, term-frequency saturation and length normalisation (k1 = 0, b = 0),
and the heading and lead-in that are indexed together with each clause. Each variant is written as a
run file next to the others, so `python -m eval.compare` can pair any two of them.
"""

import re
from collections.abc import Callable
from pathlib import Path

from app.bm25 import BM25
from app.corpus import load_chunks
from app.retrieval import Hit
from app.text import terms, tokens
from eval import legal_retrieval
from eval.compare import compare, load_run, right
from eval.legal_questions import load_legal_questions

ROOT = Path(__file__).resolve().parent
MODEL = "bm25-lexical"


def lowercase_terms(text: str) -> list[str]:
    """Unigrams and bigrams without accent folding: "hạn mức" and "han muc" are different words."""
    words = re.findall(r"\w+", text.lower())
    return words + [f"{a}_{b}" for a, b in zip(words, words[1:], strict=False)]


def unigram_terms(text: str) -> list[str]:
    return tokens(text)


class LexicalSearcher:
    """BM25 over the chunks, shaped like Retriever.search so the legal evaluation can drive it."""

    def __init__(self, chunks, term_fn: Callable[[str], list[str]] = terms, k1: float = 1.5, b: float = 0.75,
                 text_of: Callable = lambda c: c.index_text) -> None:
        self.chunks = chunks
        self._bm25 = BM25([text_of(c) for c in chunks], k1, b, term_fn)

    def search(self, query: str, k: int = 5, mode: str = "bm25") -> list[Hit]:
        return [Hit(i, self.chunks[i], score, rank)
                for rank, (i, score) in enumerate(self._bm25.top(query, k), 1)]


def variants(chunks) -> dict[str, LexicalSearcher]:
    return {
        "full": LexicalSearcher(chunks),
        "no_bigram": LexicalSearcher(chunks, unigram_terms),
        "no_folding": LexicalSearcher(chunks, lowercase_terms),
        "k1_0_b_0": LexicalSearcher(chunks, k1=0.0, b=0.0),
        "text_only": LexicalSearcher(chunks, text_of=lambda c: c.text),
    }


def main() -> None:
    questions = load_legal_questions("dev")
    chunks = load_chunks("legal")
    names = []
    for name, searcher in variants(chunks).items():
        rows = legal_retrieval.evaluate(searcher, questions, ("bm25",))["bm25"]
        run_name = f"legal_dev__{MODEL}__{name}"
        legal_retrieval.write_run(legal_retrieval.run_record(
            run_name, {"corpus": "legal", "split": "dev", "model": MODEL, "mode": "bm25", "variant": name,
                       "chunks": len(chunks)}, questions, rows))
        names.append((name, run_name))
    base = load_run(names[0][1])
    lines = ["# WP2.5: thử bỏ từng phần của BM25 (78 câu, bộ phát triển)", "",
             "Sinh bởi `python -m eval.ablation_bm25`. So với BM25 đầy đủ (A).", "",
             "| bỏ | khoan@1 | khoan@5 | khoan@10 | chỉ A | chỉ B | p |", "|---|---|---|---|---|---|---|"]
    for name, run_name in names:
        r = load_run(run_name)
        c = compare(base, r)
        count = {k: sum(right(q, "khoan", k) for q in r["questions"]) for k in (1, 5, 10)}
        lines.append(f"| {name} | {count[1]} | {count[5]} | {count[10]} | {len(c['only_a'])} | "
                     f"{len(c['only_b'])} | {c['p']:.3f} |")
    out = ROOT / "results" / "legal_ablation_bm25.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
