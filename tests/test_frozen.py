"""The frozen configuration reaches the answer path (gate B, fix 2)."""

import hashlib

from app.answer import AnswerService
from app.chunking import Chunk
from app.llm import ExtractiveLLM
from app.retrieval import Hit, Retriever
from eval.frozen import PATH, load_frozen


class RecordingSearcher:
    def __init__(self):
        self.calls = []

    def search(self, query, k=5, mode="hybrid"):
        self.calls.append((k, mode))
        return [Hit(0, Chunk("L91", "Điều 1. X", "1. Nội dung điều một.", "1", "1"), 1.0, 1)]


def test_load_frozen_reads_the_file_and_hashes_its_bytes():
    frozen = load_frozen()
    assert frozen.sha256 == hashlib.sha256(PATH.read_bytes()).hexdigest()
    assert (frozen.mode, frozen.top_k, frozen.chunk_variant, frozen.chunk_max_chars) == ("bm25", 5, "clause", 1000)
    assert not frozen.needs_embedding


def test_answer_service_searches_with_the_requested_mode_and_k():
    searcher = RecordingSearcher()
    AnswerService(searcher, ExtractiveLLM(), top_k=5, search_mode="bm25").ask("Điều một nói gì về nội dung?")
    assert searcher.calls == [(5, "bm25")]


def test_stage_l1_follows_the_frozen_configuration():
    from eval.live import STAGES

    frozen, stage = load_frozen(), STAGES["L1"]
    assert (stage.mode, stage.top_k, stage.lazy) == (frozen.mode, frozen.top_k, True)
    assert frozen.sha256[:16] in stage.note


def test_a_lazy_retriever_does_not_touch_the_embedding_model(monkeypatch):
    import app.retrieval as retrieval

    def boom(*args, **kwargs):
        raise AssertionError("the embedding model must not be loaded for a BM25-only run")

    monkeypatch.setattr(retrieval, "TextEmbedding", boom)
    chunks = [Chunk("L91", "Điều 1. X", "Dữ liệu cá nhân là thông tin xác định một người."),
              Chunk("L91", "Điều 2. Y", "Mức phạt tiền tối đa là ba tỷ đồng.")]
    retriever = Retriever(chunks, eager=False)
    assert retriever.search("mức phạt tối đa", k=1, mode="bm25")[0].chunk is chunks[1]
