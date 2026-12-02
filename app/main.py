"""FastAPI service: /ask, /search, /health and a small web page."""

from dataclasses import asdict
from functools import lru_cache
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.answer import AnswerService
from app.audit import AuditLog
from app.corpus import chunk_ref, load_chunks
from app.frozen import load_frozen
from app.llm import OpenAICompatLLM, default_llm
from app.pii import mask_pii
from app.retrieval import Retriever

app = FastAPI(title="Trust-layer RAG", version="0.1.0")
_STATIC = Path(__file__).resolve().parent / "static"


CorpusName = Literal["vimay", "legal", "all"]


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    corpus: CorpusName = "all"  # which documents to search: the fictional policies, the legal texts, or both


@lru_cache(maxsize=3)
def retriever(corpus: str = "all") -> Retriever:
    if corpus == "legal":  # the legal texts follow the frozen search configuration (BM25, no model needed)
        frozen = load_frozen()
        chunks = load_chunks("legal", legal_max_chars=frozen.chunk_max_chars, legal_variant=frozen.chunk_variant)
        return Retriever(chunks, frozen.embedding or "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
                         frozen.rerank, eager=frozen.needs_embedding)
    return Retriever(load_chunks(corpus))


@lru_cache(maxsize=3)
def service(corpus: str = "all") -> AnswerService:
    if corpus == "legal":
        frozen = load_frozen()
        return AnswerService(retriever(corpus), default_llm("legal"), AuditLog(), top_k=frozen.top_k,
                             search_mode=frozen.mode, polarity=frozen.polarity)
    return AnswerService(retriever(corpus), default_llm("vimay"), AuditLog())


@app.get("/health")
def health(response: Response) -> dict[str, str]:
    response.headers["X-LLM-Mode"] = "live" if OpenAICompatLLM.available() else "offline"
    return {"status": "ok"}


@app.get("/")
def index() -> FileResponse:
    return FileResponse(_STATIC / "index.html")


@app.post("/search")
def search(request: AskRequest, k: int = 5, mode: str | None = None) -> dict:
    if mode not in {None, "dense", "bm25", "hybrid"}:
        raise HTTPException(status_code=422, detail="mode must be dense, bm25 or hybrid")
    # without an explicit mode the legal texts use the frozen configuration, the rest hybrid search
    mode = mode or (load_frozen().mode if request.corpus == "legal" else "hybrid")
    masked = mask_pii(request.question)
    hits = retriever(request.corpus).search(masked.text, k=min(max(k, 1), 20), mode=mode)  # type: ignore[arg-type]
    return {
        "query": masked.text,
        "hits": [
            {"rank": h.rank, "score": round(h.score, 4), "doc_id": h.chunk.doc_id,
             "heading": h.chunk.heading, "ref": chunk_ref(h.chunk), "text": h.chunk.text}
            for h in hits
        ],
    }


@app.post("/ask")
def ask(request: AskRequest) -> dict:
    try:
        result = service(request.corpus).ask(request.question)
    except RuntimeError as error:  # e.g. no API key configured for a live model
        raise HTTPException(status_code=503, detail=str(error)) from error
    body = asdict(result)
    body["dropped"] = [{"text": v.claim.text, "reason": v.reason} for v in result.dropped]
    return body
