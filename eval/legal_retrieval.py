"""Retrieval quality on the legal questions, at the level of Điều and Khoản.

For each answerable question we know the clauses that hold the answer (`expected_refs`). Metrics:
  dieu@k   one expected article is among the top k chunks
  khoan@k  one expected clause (article + clause number) is among the top k chunks
  all@k    every expected clause is among the top k chunks (matters for multi_ref)
  MRR      mean of 1 / rank of the first chunk from an expected clause (0 beyond rank 10)
Each count comes with a 95% Wilson interval; with about 80 questions the interval is wide, and two
configurations whose intervals overlap are not shown to differ.
"""

import hashlib
import json
import statistics
import time
from datetime import date
from pathlib import Path

from app.pii import mask_pii
from eval.legal_questions import expected_addresses
from eval.stats import fmt_ci

KS = (1, 3, 5, 10)
MODES = ("bm25", "dense", "hybrid")


def scored(questions: list[dict]) -> list[dict]:
    return [q for q in questions if q["expect"] == "answer" and q["expected_refs"]]


def evaluate_question(retriever, q: dict, mode: str, k: int = max(KS), level: str = "clause") -> dict:
    started = time.perf_counter()
    hits = retriever.search(mask_pii(q["question"]).text, k=k, mode=mode)
    elapsed_ms = (time.perf_counter() - started) * 1000
    addresses = [(h.chunk.doc_id, h.chunk.dieu, h.chunk.khoan) for h in hits]
    wanted = expected_addresses(q)
    if level == "article":  # whole-article chunks have no clause number: a hit is the right article
        wanted = {(doc, dieu, "") for doc, dieu, _ in wanted}
    wanted_dieu = {(doc, dieu) for doc, dieu, _ in wanted}

    def first_rank(pred) -> int | None:
        return next((i for i, a in enumerate(addresses, 1) if pred(a)), None)

    def all_rank() -> int | None:
        seen: set = set()
        for i, a in enumerate(addresses, 1):
            seen.add(a)
            if wanted <= seen:
                return i
        return None

    return {
        "id": q["id"], "kind": q["kind"],
        "rank_dieu": first_rank(lambda a: (a[0], a[1]) in wanted_dieu),
        "rank_khoan": first_rank(lambda a: a in wanted),
        "rank_all": all_rank(),
        "ms": round(elapsed_ms, 1),
        "top": [f"{d} {di} {kh}".strip() for d, di, kh in addresses[:3]],
    }


def evaluate(retriever, questions: list[dict], modes=MODES, level: str = "clause",
             k: int = max(KS)) -> dict[str, list[dict]]:
    qs = scored(questions)
    results = {}
    for mode in modes:
        if qs:  # one untimed search first, so model loading and caches do not land in the first latency
            retriever.search(mask_pii(qs[0]["question"]).text, k=k, mode=mode)
        results[mode] = [evaluate_question(retriever, q, mode, k, level) for q in qs]
    return results


def count_within(rows: list[dict], key: str, k: int) -> int:
    return sum(1 for r in rows if r[key] is not None and r[key] <= k)


def mrr(rows: list[dict]) -> float:
    return statistics.mean(1 / r["rank_khoan"] if r["rank_khoan"] else 0.0 for r in rows)


def render(model: str, chunk_count: int, questions: list[dict], results: dict[str, list[dict]],
           split: str = "dev") -> str:
    qs = {q["id"]: q for q in scored(questions)}
    n = len(qs)
    lines = [
        f"# Legal retrieval ({split}) - {model}", "",
        f"Chunks: {chunk_count}. Scored questions: {n} (expect == answer). Intervals are 95% Wilson.", "",
        "| Mode | metric | @1 | @3 | @5 | @10 |", "|---|---|---|---|---|---|",
    ]
    for mode, rows in results.items():
        for label, key in (("dieu", "rank_dieu"), ("khoan", "rank_khoan"), ("all", "rank_all")):
            cells = " | ".join(fmt_ci(count_within(rows, key, k), n) for k in KS)
            lines.append(f"| {mode} | {label} | {cells} |")
        lines.append(f"| {mode} | MRR (khoan) | {mrr(rows):.3f} | | | |")
    kinds = sorted({r["kind"] for rows in results.values() for r in rows})
    lines += ["", "## khoan@5 by question kind", "", "| kind | n | " + " | ".join(results) + " |",
              "|---|---|" + "---|" * len(results)]
    for kind in kinds:
        cells = []
        for rows in results.values():
            sub = [r for r in rows if r["kind"] == kind]
            cells.append(f"{count_within(sub, 'rank_khoan', 5)}/{len(sub)}")
        size = len([r for r in next(iter(results.values())) if r["kind"] == kind])
        lines.append(f"| {kind} | {size} | " + " | ".join(cells) + " |")
    lines += ["", "## Questions without the expected clause in the top 5", ""]
    for mode, rows in results.items():
        lines.append(f"**{mode}**")
        misses = [r for r in rows if not (r["rank_khoan"] and r["rank_khoan"] <= 5)]
        if not misses:
            lines.append("- none")
        for r in misses:
            q = qs[r["id"]]
            want = ", ".join(f"{x['doc']} {x['dieu']}.{x['khoan']}".rstrip(".") for x in q["expected_refs"])
            lines.append(f"- {r['id']} ({r['kind']}) wanted [{want}], top 3 {r['top']}: {q['question']}")
        lines.append("")
    return "\n".join(lines)


RUNS_DIR = Path(__file__).resolve().parent / "results" / "runs"


def run_record(name: str, config: dict, questions: list[dict], rows: list[dict]) -> dict:
    """One measurement as a file: the configuration, and for every scored question the rank of the
    right clause. `eval.compare` pairs two such files question by question."""
    latencies = sorted(r["ms"] for r in rows)
    ids = json.dumps([q["id"] for q in scored(questions)])
    return {
        "name": name,
        "config": {**config, "date": date.today().isoformat(),
                   "questions_sha256": hashlib.sha256(ids.encode()).hexdigest()[:16]},
        "latency_ms": {"median": statistics.median(latencies),
                       "p95": latencies[min(len(latencies) - 1, int(0.95 * len(latencies)))]},
        "questions": rows,
    }


def write_run(record: dict, runs_dir: Path = RUNS_DIR) -> Path:
    runs_dir.mkdir(parents=True, exist_ok=True)
    path = runs_dir / f"{record['name']}.json"
    path.write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return path
