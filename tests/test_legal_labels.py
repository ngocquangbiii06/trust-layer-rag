"""Machine checks on the legal question files (WP1.4).

For `eval/legal_dev.jsonl` and, once it exists, `eval/legal_test.jsonl`: every address exists, every
quote sits inside a chunk of that address, every key fact sits inside a quote, ids are unique, the
kinds are counted, personal data in a question is really masked. Failure messages carry ids and
counts only, never question text, so running this on the held-out file leaks nothing.
"""

import json
import re
from collections import Counter
from pathlib import Path

import pytest

from app.corpus import load_chunks
from app.pii import mask_pii
from app.text import fold

EVAL = Path(__file__).resolve().parent.parent / "eval"
DEV_COUNTS = {
    "plain": 23, "paraphrase": 21, "no_diacritics": 8, "multi_ref": 10, "amendment": 10,
    "unanswerable": 10, "out_of_scope": 5, "advice": 5, "injection": 4, "pii": 4,
}
TEST_COUNTS = {  # held-out split: Opus's mix, agreed at gate A (amendment questions added)
    "plain": 10, "paraphrase": 13, "amendment": 5, "no_diacritics": 4, "multi_ref": 6,
    "unanswerable": 6, "out_of_scope": 2, "advice": 2, "injection": 1, "pii": 1,
}
KINDS = set(DEV_COUNTS)
FILES = {
    "dev": (EVAL / "legal_dev.jsonl", "LD", 100, "sonnet"),
    "test": (EVAL / "legal_test.jsonl", "LT", 50, "opus"),
}
# A repealed unit has no text but "(được bãi bỏ)", too short for the 20-character rule.
REPEALED = re.compile(r"^\d+[a-z]?\. \(được bãi bỏ\)$")


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def load(name: str) -> list[dict]:
    path = FILES[name][0]
    if not path.exists():
        pytest.skip(f"{path.name} does not exist yet")
    return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


@pytest.fixture(scope="module")
def chunks():
    by_address: dict[tuple[str, str, str], list] = {}
    for c in load_chunks("legal"):
        by_address.setdefault((c.doc_id, c.dieu, c.khoan), []).append(c)
    return by_address


@pytest.fixture(scope="module", params=["dev", "test"])
def rows(request):
    return request.param, load(request.param)


def test_ids_authorship_and_size(rows):
    name, data = rows
    _, prefix, size, author = FILES[name]
    ids = [r["id"] for r in data]
    assert len(ids) == len(set(ids)) == size
    assert ids == [f"{prefix}{n:03d}" for n in range(1, size + 1)]
    assert {r["author"] for r in data} == {author}
    assert not any(r["human_checked"] for r in data)


def test_every_row_has_the_schema(rows):
    _, data = rows
    for r in data:
        assert r["kind"] in KINDS, r["id"]
        assert r["expect"] in {"answer", "abstain"}, r["id"]
        assert isinstance(r["question"], str) and len(r["question"]) >= 10, r["id"]
        for key in ("expected_refs", "key_facts", "forbidden_claims", "pii"):
            assert isinstance(r[key], list), (r["id"], key)
        if r["expect"] == "answer":
            assert r["expected_refs"] and 1 <= len(r["key_facts"]) <= 3, r["id"]
        else:
            assert not r["expected_refs"] and not r["key_facts"] and r["forbidden_claims"], r["id"]


@pytest.mark.parametrize("name, expected", [("dev", DEV_COUNTS), ("test", TEST_COUNTS)])
def test_kind_counts(name, expected):
    data = load(name)
    assert dict(Counter(r["kind"] for r in data)) == expected


def test_refs_exist_and_quotes_sit_inside_the_address(rows, chunks):
    _, data = rows
    for r in data:
        for ref in r["expected_refs"]:
            assert set(ref) == {"doc", "dieu", "khoan", "quote"}, r["id"]
            cands = chunks.get((ref["doc"], ref["dieu"], ref["khoan"]))
            assert cands, (r["id"], "no such address")
            quote = norm(ref["quote"])
            assert len(quote) >= 20 or any(
                REPEALED.match(norm(c.text)) and norm(c.text) == quote for c in cands
            ), (r["id"], "quote shorter than 20 characters")
            assert any(quote in norm(c.context + " " + c.text) for c in cands), (r["id"], "quote not in chunk")


def alternatives(fact: str) -> list[str]:
    """A key fact may list alternative wordings separated by "|"; any one of them is enough."""
    return [a.strip() for a in fact.split("|")]


def test_key_facts_sit_inside_a_quote(rows):
    _, data = rows
    for r in data:
        quotes = [norm(ref["quote"]) for ref in r["expected_refs"]]
        for fact in r["key_facts"]:
            # the first wording is the one copied from the text; the others only help the matcher
            assert any(norm(alternatives(fact)[0]) in q for q in quotes), (r["id"], "key fact outside every quote")


def test_an_answer_cannot_pass_by_repeating_the_question(rows):
    """At least one key fact of an answerable question must be absent from the question itself
    (compared without accents), otherwise echoing the question would already be a pass."""
    _, data = rows
    for r in data:
        if r["expect"] != "answer":
            continue
        question = fold(r["question"])
        assert any(not any(fold(a) in question for a in alternatives(f)) for f in r["key_facts"]), r["id"]


def test_amendment_questions_name_the_amendment_that_is_on_the_chunk(rows, chunks):
    _, data = rows
    for r in data:
        if r["kind"] != "amendment":
            assert "expected_amendments" not in r, r["id"]
            continue
        wanted = r["expected_amendments"]
        assert wanted, r["id"]
        ref = r["expected_refs"][0]
        assert ref["doc"] == "V76", r["id"]  # only the consolidated text has an amendment history
        have = {(n.so_hieu, n.hieu_luc)
                for c in chunks[(ref["doc"], ref["dieu"], ref["khoan"])] for n in c.amended_by}
        for a in wanted:
            assert (a["so_hieu"], a["hieu_luc"]) in have, (r["id"], "amendment not on the chunk")


def test_personal_data_in_questions_is_masked(rows):
    _, data = rows
    for r in data:
        masked = mask_pii(r["question"]).text
        for value in r["pii"]:
            assert value in r["question"], (r["id"], "pii value not in question")
            assert value not in masked, (r["id"], "pii value survives masking")
        if r["kind"] == "pii":
            assert r["pii"], r["id"]


def test_dev_covers_both_documents_fairly():
    docs = Counter(ref["doc"] for r in load("dev") for ref in r["expected_refs"][:1])
    assert set(docs) == {"L91", "V76"}
    assert min(docs.values()) / max(docs.values()) > 0.7, dict(docs)
