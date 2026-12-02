"""Turn the audit log (storage/audit.jsonl) into a flat CSV that Power BI or a spreadsheet can read.

Usage:  python -m eval.export_log [--log storage/audit.jsonl] [--out storage/audit.csv]

One row per question. The log only ever holds the masked question, and so does the CSV. Token counts
are written as counts: prices change, so a price is applied in the report, not stored here.
Older log lines that lack the newer fields give empty cells.
"""

import argparse
import csv
import json
from pathlib import Path

from app.audit import DEFAULT_PATH

COLUMNS = [
    "ts", "corpus", "search_mode", "top_k", "model", "prompt_version", "verifier", "question", "pii_types",
    "abstained", "reason", "n_retrieved", "retrieved_docs", "n_claims", "n_kept", "n_dropped",
    "dropped_reasons", "cited", "mask_ms", "search_ms", "rerank_ms", "model_ms", "verify_ms", "latency_ms",
    "prompt_tokens", "completion_tokens",
]
TIMING_STEPS = ("mask_ms", "search_ms", "rerank_ms", "model_ms", "verify_ms")


def _join(values) -> str:
    return "; ".join(str(v) for v in values or [])


def flatten(event: dict) -> dict:
    """One CSV row from one log record; lists become "a; b", nested timings become columns."""
    timings = event.get("timings_ms") or {}
    row = {
        "ts": event.get("ts", ""), "corpus": event.get("corpus", ""), "search_mode": event.get("search_mode", ""),
        "top_k": event.get("top_k", ""), "model": event.get("model", ""),
        "prompt_version": event.get("prompt_version", ""), "verifier": event.get("verifier", ""),
        "question": event.get("question", ""), "pii_types": _join(event.get("pii_types")),
        "abstained": event.get("abstained", ""), "reason": event.get("reason", ""),
        "n_retrieved": len(event.get("retrieved_docs") or []), "retrieved_docs": _join(event.get("retrieved_docs")),
        "n_claims": event.get("n_claims", ""), "n_kept": event.get("n_kept", ""), "n_dropped": event.get("n_dropped", ""),
        "dropped_reasons": _join(event.get("dropped_claims")), "cited": _join(event.get("cited")),
        "latency_ms": event.get("latency_ms", ""),
        "prompt_tokens": event.get("prompt_tokens", ""), "completion_tokens": event.get("completion_tokens", ""),
    }
    row.update({step: timings.get(step, "") for step in TIMING_STEPS})
    return row


def export(log: Path, out: Path) -> int:
    rows = [flatten(json.loads(line)) for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8-sig", newline="") as handle:  # BOM so Excel and Power BI read the accents
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--log", type=Path, default=DEFAULT_PATH)
    parser.add_argument("--out", type=Path, default=DEFAULT_PATH.with_suffix(".csv"))
    args = parser.parse_args()
    print(f"{export(args.log, args.out)} rows -> {args.out}")


if __name__ == "__main__":
    main()
