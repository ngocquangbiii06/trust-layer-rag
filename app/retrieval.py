"""Dense (Qdrant), sparse (BM25) and hybrid retrieval over chunks."""

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from fastembed import TextEmbedding
from fastembed.rerank.cross_encoder import TextCrossEncoder
from qdrant_client import QdrantClient, models

from app.bm25 import BM25
from app.chunking import Chunk
from app.fusion import rrf

Mode = Literal["dense", "bm25", "hybrid"]
DEFAULT_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
CACHE_DIR = Path(__file__).resolve().parent.parent / "models_cache"
_COLLECTION = "chunks"


@dataclass(frozen=True)
class Hit:
    index: int  # position in the chunk list
    chunk: Chunk
    score: float
    rank: int  # 1 = best


def embed_text(chunk: Chunk) -> str:
    """The heading (and, for a split legal clause, its lead-in) is part of the meaning, so it is
    embedded together with the body."""
    return chunk.index_text


class Retriever:
    def __init__(self, chunks: list[Chunk], model_name: str = DEFAULT_MODEL,
                 rerank_model: str | None = None, rerank_pool: int = 20,
                 hybrid_pool: int | None = None, eager: bool = True) -> None:
        """`eager=False` skips the embedding model and the vector index until a dense or hybrid
        search needs them, so a BM25-only run neither downloads nor loads a model."""
        self.chunks = chunks
        self.model_name = model_name
        self._model = None
        self._client = None
        # E5 models were trained with these prefixes; fastembed does not add them.
        self._query_prefix, self._passage_prefix = ("query: ", "passage: ") if "e5" in model_name else ("", "")
        self._reranker = TextCrossEncoder(rerank_model, cache_dir=str(CACHE_DIR)) if rerank_model else None
        self.rerank_pool = rerank_pool
        self.hybrid_pool = hybrid_pool  # candidates per list before fusion; default max(3k, 15)
        self.last_rerank_ms = 0  # time the cross-encoder took in the most recent search (0 without one)
        self._bm25 = BM25([embed_text(c) for c in chunks])
        if eager:
            self._ensure_dense()

    def _ensure_dense(self) -> None:
        if self._client is not None:
            return
        chunks = self.chunks
        self._model = TextEmbedding(self.model_name, cache_dir=str(CACHE_DIR))
        vectors = list(self._model.embed([self._passage_prefix + embed_text(c) for c in chunks]))
        self._client = QdrantClient(":memory:")
        self._client.create_collection(
            _COLLECTION,
            vectors_config=models.VectorParams(size=len(vectors[0]), distance=models.Distance.COSINE),
        )
        self._client.upsert(
            _COLLECTION,
            points=[
                models.PointStruct(id=i, vector=v.tolist(), payload={"doc_id": c.doc_id})
                for i, (c, v) in enumerate(zip(chunks, vectors, strict=True))
            ],
        )

    def _dense(self, query: str, k: int) -> list[tuple[int, float]]:
        self._ensure_dense()
        vector = next(iter(self._model.embed([self._query_prefix + query]))).tolist()
        response = self._client.query_points(_COLLECTION, query=vector, limit=k)
        return [(int(p.id), float(p.score)) for p in response.points]

    def _rerank(self, query: str, ids: list[int], k: int) -> list[tuple[int, float]]:
        """Score each (query, passage) pair with the cross-encoder and keep the best k."""
        scores = list(self._reranker.rerank(query, [embed_text(self.chunks[i]) for i in ids]))
        return sorted(zip(ids, map(float, scores), strict=True), key=lambda pair: -pair[1])[:k]

    def search(self, query: str, k: int = 5, mode: Mode = "hybrid") -> list[Hit]:
        self.last_rerank_ms = 0
        if self._reranker and mode == "hybrid":
            pool = max(self.rerank_pool, k)
            dense_ids = [i for i, _ in self._dense(query, pool)]
            sparse_ids = [i for i, _ in self._bm25.top(query, pool)]
            candidates = [i for i, _ in rrf([dense_ids, sparse_ids])[:pool]]
            started = time.perf_counter()
            ranked = self._rerank(query, candidates, k)
            self.last_rerank_ms = int((time.perf_counter() - started) * 1000)
        elif mode == "dense":
            ranked = self._dense(query, k)
        elif mode == "bm25":
            ranked = self._bm25.top(query, k)
        else:
            pool = self.hybrid_pool or max(k * 3, 15)
            dense_ids = [i for i, _ in self._dense(query, pool)]
            sparse_ids = [i for i, _ in self._bm25.top(query, pool)]
            ranked = rrf([dense_ids, sparse_ids])[:k]
        return [Hit(i, self.chunks[i], score, rank) for rank, (i, score) in enumerate(ranked, 1)]
