"""Writes eval/results/legal_rerank_curve.md: reranker latency against khoan@5 by candidate pool."""

from pathlib import Path

from eval.compare import compare, load_run, right

OUT = Path(__file__).resolve().parent.parent / "eval" / "results" / "legal_rerank_curve.md"
BASE = "legal_dev__multilingual-e5-large__hybrid"
POOLED = "legal_dev__multilingual-e5-large+jina-reranker-v2-base-multilingual__pool{n}__hybrid"


def count(run: dict, metric: str, k: int) -> int:
    return sum(right(q, metric, k) for q in run["questions"])


def mrr(run: dict) -> float:
    return sum(1 / q["rank_khoan"] for q in run["questions"] if q["rank_khoan"]) / len(run["questions"])


def main() -> None:
    base = load_run(BASE)
    lines = ["# WP2.4: bộ xếp hạng lại (e5-large + hybrid, 78 câu, bộ phát triển)", "",
             "Sinh bởi `python -m scripts.report_rerank`. Xếp hạng lại bằng `jinaai/jina-reranker-v2-base-multilingual` "
             "(CC BY-NC 4.0) trên CPU, lấy `pool` ứng viên mỗi danh sách (dense, BM25), hợp nhất RRF, cắt còn `pool` rồi xếp lại và giữ tối đa 10: ở pool 5, tập 5 đoạn do bước lấy ứng viên quyết định hoàn toàn, Jina chỉ đổi thứ tự. Độ trễ đo sau một lần tìm làm nóng, "
             "mỗi câu một lần tìm đã gồm nhúng câu hỏi. Khi pool nhỏ hơn 10 thì @10 bị chặn bởi pool.", "",
             "| cấu hình | khoan@1 | khoan@3 | khoan@5 | MRR | trễ trung vị (ms) | p95 (ms) | so với không xếp lại (p, chỉ A/chỉ B) |",
             "|---|---|---|---|---|---|---|---|",
             f"| e5-large hybrid, không xếp lại | {count(base, 'khoan', 1)} | {count(base, 'khoan', 3)} | "
             f"{count(base, 'khoan', 5)} | {mrr(base):.3f} | {base['latency_ms']['median']} | {base['latency_ms']['p95']} | |"]
    for n in (5, 10, 20):
        r = load_run(POOLED.format(n=n))
        c = compare(base, r)
        lines.append(f"| + jina, pool {n} | {count(r, 'khoan', 1)} | {count(r, 'khoan', 3)} | {count(r, 'khoan', 5)} | "
                     f"{mrr(r):.3f} | {r['latency_ms']['median']} | {r['latency_ms']['p95']} | "
                     f"{c['p']:.3f} ({len(c['only_a'])}/{len(c['only_b'])}) |")
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
