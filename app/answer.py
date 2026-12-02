"""The question-answering pipeline: mask, retrieve, generate, verify, abstain, audit."""

import time
from dataclasses import dataclass, field
from typing import Protocol

from app.audit import AuditLog
from app.chunking import Chunk
from app.corpus import chunk_amendments, chunk_ref, doc_meta, doc_title, source_url
from app.llm import LLM
from app.pii import mask_pii
from app.retrieval import Hit
from app.verify import Verdict, verify_claims

ABSTAIN_MESSAGE = "Mình chưa tìm thấy căn cứ trong tài liệu chính sách để trả lời câu hỏi này."
DEFAULT_TOP_K = 4  # passages sent to the model for one question


class Searcher(Protocol):
    def search(self, query: str, k: int = 5, mode: str = "hybrid") -> list[Hit]: ...


@dataclass
class Citation:
    id: int
    doc_id: str
    doc_title: str
    heading: str
    quote: str
    ref: str = ""  # readable address: "Điều 9 khoản 2, Luật ... 91/2025/QH15"; the heading for policy docs
    source_url: str = ""  # where the document text was taken from, when it is a web address
    amendments: list[str] = field(default_factory=list)  # "đã được sửa đổi bởi ... hiệu lực từ ..."
    dieu: str = ""  # address of the cited chunk, empty for policy documents
    khoan: str = ""
    captured: str = ""  # day the document text was captured (legal documents), ISO date


@dataclass
class Answer:
    question_masked: str
    answer: str
    abstained: bool
    reason: str  # why it abstained, "" otherwise
    citations: list[Citation] = field(default_factory=list)
    dropped: list[Verdict] = field(default_factory=list)  # claims removed by the verifier
    pii_types: tuple[str, ...] = ()
    retrieved_docs: list[str] = field(default_factory=list)
    retrieved_refs: list[list[str]] = field(default_factory=list)  # [doc, dieu, khoan] of each passage sent
    latency_ms: int = 0
    model: str = ""
    timings_ms: dict[str, int] = field(default_factory=dict)  # mask, search, rerank, model, verify
    usage: dict[str, int] = field(default_factory=dict)  # token counts the model API reported
    n_claims: int = 0  # claims the model produced
    corpus: str = ""  # vimay, legal or mixed: which documents the passages came from


class AnswerService:
    def __init__(
        self,
        searcher: Searcher,
        llm: LLM,
        audit: AuditLog | None = None,
        top_k: int = DEFAULT_TOP_K,
        verify: bool = True,
        search_mode: str = "hybrid",
        polarity: bool = False,
    ) -> None:
        self.searcher, self.llm = searcher, llm
        self.audit = audit or AuditLog(None)
        self.top_k, self.verify, self.search_mode = top_k, verify, search_mode
        self.polarity = polarity

    @staticmethod
    def _citation(number: int, chunk: Chunk, quote: str) -> Citation:
        return Citation(number, chunk.doc_id, doc_title(chunk.doc_id), chunk.heading, quote,
                        chunk_ref(chunk), source_url(chunk), chunk_amendments(chunk), chunk.dieu, chunk.khoan,
                        (doc_meta(chunk.doc_id).ngay_tai if doc_meta(chunk.doc_id) else ""))

    def ask(self, question: str) -> Answer:
        started = time.perf_counter()
        timings: dict[str, int] = {}

        def lap(name: str, since: float) -> float:
            now = time.perf_counter()
            timings[name] = int((now - since) * 1000)
            return now

        masked = mask_pii(question)  # nothing below ever sees the raw question
        mark = lap("mask_ms", started)
        hits = self.searcher.search(masked.text, k=self.top_k, mode=self.search_mode)
        mark = lap("search_ms", mark)
        timings["rerank_ms"] = int(getattr(self.searcher, "last_rerank_ms", 0))
        passages = [h.chunk.model_text for h in hits]
        kinds = {"legal" if h.chunk.dieu else "vimay" for h in hits}
        result = Answer(
            question_masked=masked.text,
            answer=ABSTAIN_MESSAGE,
            abstained=True,
            reason="",
            pii_types=masked.types,
            retrieved_docs=[h.chunk.doc_id for h in hits],
            retrieved_refs=[[h.chunk.doc_id, h.chunk.dieu, h.chunk.khoan] for h in hits],
            model=self.llm.name,
            corpus=kinds.pop() if len(kinds) == 1 else ("mixed" if kinds else ""),
        )
        if not hits:
            result.reason = "no_passages"
        else:
            reply = self.llm.complete(masked.text, passages)
            mark = lap("model_ms", mark)
            result.usage, result.n_claims = dict(reply.usage), len(reply.claims)
            if not reply.answerable or not reply.claims:
                result.reason = "model_found_no_answer"
            else:
                verdicts = verify_claims(reply.claims, passages, masked.text, self.polarity) if self.verify else [
                    Verdict(c, True, "") for c in reply.claims
                ]
                lap("verify_ms", mark)
                kept = [v.claim for v in verdicts if v.ok]
                result.dropped = [v for v in verdicts if not v.ok]
                if not kept:
                    result.reason = "no_claim_survived_verification"
                else:
                    result.abstained, result.reason = False, ""
                    result.answer = " ".join(f"{c.text} [{i}]" for i, c in enumerate(kept, 1))
                    result.citations = [self._citation(i, hits[c.source - 1].chunk, c.quote)
                                        for i, c in enumerate(kept, 1)]
        result.latency_ms = int((time.perf_counter() - started) * 1000)
        result.timings_ms = {name: timings.get(name, 0)
                             for name in ("mask_ms", "search_ms", "rerank_ms", "model_ms", "verify_ms")}
        self.audit.write(
            {
                "question": result.question_masked,
                "pii_types": list(result.pii_types),
                "corpus": result.corpus,
                "search_mode": self.search_mode,
                "top_k": self.top_k,
                "retrieved_docs": result.retrieved_docs,
                "retrieved_refs": result.retrieved_refs,
                "abstained": result.abstained,
                "reason": result.reason,
                "n_claims": result.n_claims,
                "n_kept": len(result.citations),
                "n_dropped": len(result.dropped),
                "dropped_claims": [v.reason for v in result.dropped],
                "cited": [c.ref or c.heading for c in result.citations],
                "model": result.model,
                "prompt_version": getattr(self.llm, "prompt_version", ""),
                "verifier": self.verify,
                "timings_ms": result.timings_ms,
                "prompt_tokens": result.usage.get("prompt_tokens", 0),
                "completion_tokens": result.usage.get("completion_tokens", 0),
                "latency_ms": result.latency_ms,
            }
        )
        return result
