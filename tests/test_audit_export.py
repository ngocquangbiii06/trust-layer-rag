"""WP4.1: the audit log carries per-step timings, tokens and counts, and exports to CSV."""

import csv
import json

from app.answer import AnswerService
from app.audit import AuditLog
from app.chunking import Chunk
from app.llm import LLMReply
from app.retrieval import Hit
from app.verify import Claim
from eval.export_log import COLUMNS, export, flatten

CHUNK = Chunk("L91", "Điều 23. Thông báo vi phạm", "1. Phải thông báo chậm nhất là 72 giờ kể từ khi phát hiện.",
              "23", "1")


class OneHit:
    last_rerank_ms = 7

    def search(self, query, k=5, mode="hybrid"):
        return [Hit(0, CHUNK, 1.0, 1)]


class TwoClaims:
    name, prompt_version = "scripted", "legal-v1"

    def complete(self, question, passages):
        good = Claim("Phải thông báo chậm nhất là 72 giờ", 1, "Phải thông báo chậm nhất là 72 giờ kể từ khi phát hiện.")
        bad = Claim("Phải thông báo trong 24 giờ", 1, "Phải thông báo chậm nhất là 72 giờ kể từ khi phát hiện.")
        return LLMReply(True, [good, bad], {"prompt_tokens": 120, "completion_tokens": 30}, 250)


def ask(tmp_path, question="Email tran@example.com của tôi: phải thông báo trong bao lâu?"):
    log = tmp_path / "audit.jsonl"
    AnswerService(OneHit(), TwoClaims(), AuditLog(log), top_k=5, search_mode="bm25").ask(question)
    return log


def test_log_record_has_timings_tokens_counts_and_addresses(tmp_path):
    record = json.loads(ask(tmp_path).read_text(encoding="utf-8"))
    assert record["corpus"] == "legal" and record["search_mode"] == "bm25" and record["top_k"] == 5
    assert (record["n_claims"], record["n_kept"], record["n_dropped"]) == (2, 1, 1)
    assert record["dropped_claims"] == ["number_not_in_quote"]
    assert record["cited"] == ["Điều 23 khoản 1, Luật Bảo vệ dữ liệu cá nhân 91/2025/QH15"]
    assert (record["prompt_tokens"], record["completion_tokens"]) == (120, 30)
    assert record["prompt_version"] == "legal-v1" and record["verifier"] is True
    assert set(record["timings_ms"]) == {"mask_ms", "search_ms", "rerank_ms", "model_ms", "verify_ms"}
    assert record["timings_ms"]["rerank_ms"] == 7
    assert record["retrieved_refs"] == [["L91", "23", "1"]]


def test_the_log_still_holds_only_masked_text(tmp_path):
    text = ask(tmp_path).read_text(encoding="utf-8")
    assert "tran@example.com" not in text and "[EMAIL]" in text


def test_csv_export_has_one_row_per_question_and_the_masked_text_only(tmp_path):
    log = ask(tmp_path)
    out = tmp_path / "audit.csv"
    assert export(log, out) == 1
    raw = out.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")  # a BOM, for Excel and Power BI
    [row] = list(csv.DictReader(out.read_text(encoding="utf-8-sig").splitlines()))
    assert list(row) == COLUMNS
    assert row["n_dropped"] == "1" and row["dropped_reasons"] == "number_not_in_quote"
    assert row["prompt_tokens"] == "120" and row["rerank_ms"] == "7" and row["abstained"] == "False"
    assert "tran@example.com" not in out.read_text(encoding="utf-8-sig")


def test_an_old_log_line_without_the_new_fields_gives_empty_cells():
    row = flatten({"ts": "2026-10-04T10:00:00+00:00", "question": "Hạn mức?", "retrieved_docs": ["01"],
                   "abstained": False, "reason": "", "dropped_claims": [], "model": "m", "latency_ms": 5})
    assert row["n_retrieved"] == 1 and row["rerank_ms"] == "" and row["cited"] == "" and row["corpus"] == ""
    assert set(row) == set(COLUMNS)
