"""Loading and addressing the legal question files."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SPLITS = {"dev": "legal_dev.jsonl"}


def load_legal_questions(split: str = "dev") -> list[dict]:
    """The development questions. The held-out file is deliberately not loadable from here: it is
    read once, by the final stage of `eval.live`."""
    if split not in SPLITS:
        raise SystemExit(f"split must be one of {sorted(SPLITS)}; the held-out file is not available "
                         "to this command")
    lines = (ROOT / SPLITS[split]).read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def expected_addresses(question: dict) -> set[tuple[str, str, str]]:
    return {(r["doc"], r["dieu"], r["khoan"]) for r in question["expected_refs"]}


def split_by_dev_overlap(rows: list[dict], dev_rows: list[dict]) -> dict[str, list[dict]]:
    """Split answerable rows by whether their answer clauses also occur in the development set.

    The development set was used to choose the configuration, so a held-out question whose clauses
    the development questions already covered is a weaker test. "covered" means every clause is in the
    development set, "partial" some of them, "new" none. Questions with no clauses are left out.
    Takes the rows as arguments: the held-out file is read by the caller, never here."""
    seen = set().union(*(expected_addresses(q) for q in dev_rows if q["expected_refs"]))
    groups: dict[str, list[dict]] = {"covered": [], "partial": [], "new": []}
    for row in rows:
        if not row["expected_refs"]:
            continue
        wanted = expected_addresses(row)
        key = "covered" if wanted <= seen else "partial" if wanted & seen else "new"
        groups[key].append(row)
    return groups
