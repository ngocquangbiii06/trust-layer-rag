"""Writes eval/results/legal_embedding_compare.md from the run files of WP2.3."""

from pathlib import Path

from eval.compare import compare, load_run, right

RUNS = Path(__file__).resolve().parent.parent / "eval" / "results" / "runs"
OUT = RUNS.parent / "legal_embedding_compare.md"
EMBEDDINGS = [("MiniLM-L12 (0,22 GB)", "paraphrase-multilingual-MiniLM-L12-v2"),
              ("mpnet-base (1 GB)", "paraphrase-multilingual-mpnet-base-v2"),
              ("e5-large (2,2 GB)", "multilingual-e5-large")]


def run(slug: str, mode: str) -> dict:
    return load_run(f"legal_dev__{slug}__{mode}")


def hits(r: dict) -> int:
    return sum(right(q, "khoan", 5) for q in r["questions"])


def main() -> None:
    lines = ["# WP2.3: so ba embedding (78 câu, bộ phát triển, khoan@5)", "",
             "Sinh bởi `python -m scripts.report_embeddings` từ `eval/results/runs/`. Thời gian lập chỉ mục "
             "là nạp model và nhúng 434 đoạn trên CPU; độ trễ là một lần tìm (nhúng câu hỏi, tìm, hợp nhất).",
             "", "| Embedding | lập chỉ mục (giây) | dense khoan@5 | hybrid khoan@5 | trễ trung vị hybrid (ms) | p95 (ms) |",
             "|---|---|---|---|---|---|"]
    for label, slug in EMBEDDINGS:
        d, h = run(slug, "dense"), run(slug, "hybrid")
        lines.append(f"| {label} | {d['config'].get('index_seconds')} | {hits(d)}/78 | {hits(h)}/78 | "
                     f"{h['latency_ms']['median']} | {h['latency_ms']['p95']} |")
    bm25 = run(EMBEDDINGS[0][1], "bm25")
    lines += ["", f"BM25 (không embedding): khoan@5 {hits(bm25)}/78.", "",
              "## So cặp theo McNemar chính xác (khoan@5)", "",
              "| A | B | cả hai đúng | chỉ A | chỉ B | cả hai sai | p |", "|---|---|---|---|---|---|---|"]
    m, p, e = (EMBEDDINGS[i][1] for i in range(3))
    pairs = [(f"hybrid {m}", run(m, "hybrid"), f"hybrid {e}", run(e, "hybrid")),
             (f"hybrid {p}", run(p, "hybrid"), f"hybrid {e}", run(e, "hybrid")),
             (f"hybrid {m}", run(m, "hybrid"), f"hybrid {p}", run(p, "hybrid")),
             ("BM25", bm25, f"hybrid {e}", run(e, "hybrid")),
             (f"dense {m}", run(m, "dense"), f"dense {e}", run(e, "dense")),
             (f"dense {p}", run(p, "dense"), f"dense {e}", run(e, "dense"))]
    for name_a, a, name_b, b in pairs:
        r = compare(a, b)
        lines.append(f"| {name_a} | {name_b} | {len(r['both'])} | {len(r['only_a'])} | {len(r['only_b'])} | "
                     f"{len(r['neither'])} | {r['p']:.4f} |")
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
