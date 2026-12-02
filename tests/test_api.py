from fastapi.testclient import TestClient

import app.main as main
from app.answer import AnswerService
from app.chunking import Chunk
from app.llm import ExtractiveLLM
from app.retrieval import Hit


class StubSearcher:
    def search(self, query, k=5, mode="hybrid"):
        chunk = Chunk("05", "Khóa tạm thời do nhập sai mã PIN", "Nhập sai mã PIN 5 lần liên tiếp, tài khoản bị khóa tạm thời.")
        return [Hit(0, chunk, 1.0, 1)]


def client_with_stub(monkeypatch):
    stub_service = AnswerService(StubSearcher(), ExtractiveLLM())
    monkeypatch.setattr(main, "service", lambda corpus="all": stub_service)
    monkeypatch.setattr(main, "retriever", lambda corpus="all": StubSearcher())
    return TestClient(main.app)


def test_ask_returns_cited_answer(monkeypatch):
    response = client_with_stub(monkeypatch).post("/ask", json={"question": "Nhập sai mã PIN mấy lần thì bị khóa?"})
    body = response.json()
    assert response.status_code == 200 and not body["abstained"]
    assert body["citations"][0]["doc_id"] == "05"


def test_ask_masks_personal_data_in_the_response(monkeypatch):
    response = client_with_stub(monkeypatch).post("/ask", json={"question": "SĐT 0912345678 nhập sai mã PIN mấy lần bị khóa?"})
    body = response.json()
    assert "0912345678" not in str(body) and body["pii_types"] == ["SDT"]


def test_ask_rejects_too_short_questions(monkeypatch):
    assert client_with_stub(monkeypatch).post("/ask", json={"question": "a"}).status_code == 422


def test_search_rejects_unknown_mode(monkeypatch):
    response = client_with_stub(monkeypatch).post("/search?mode=magic", json={"question": "hạn mức"})
    assert response.status_code == 422


def test_home_page_is_served():
    response = TestClient(main.app).get("/")
    assert response.status_code == 200 and "Trợ lý chính sách" in response.text


# --- WP4.2: the corpus choice ------------------------------------------------------------------------
def test_ask_accepts_a_corpus_and_rejects_an_unknown_one(monkeypatch):
    client = client_with_stub(monkeypatch)
    ok = client.post("/ask", json={"question": "Nhập sai mã PIN mấy lần thì bị khóa?", "corpus": "vimay"})
    assert ok.status_code == 200
    bad = client.post("/ask", json={"question": "Nhập sai mã PIN mấy lần thì bị khóa?", "corpus": "xyz"})
    assert bad.status_code == 422


def test_the_legal_corpus_answers_with_an_address_a_source_date_and_no_model_download(monkeypatch, tmp_path):
    from app.audit import AuditLog
    from app.llm import ExtractiveLLM

    main.retriever.cache_clear()
    main.service.cache_clear()
    monkeypatch.setattr(main, "default_llm", lambda prompt="vimay": ExtractiveLLM())  # never the network
    monkeypatch.setattr(main, "AuditLog", lambda: AuditLog(tmp_path / "audit.jsonl"))
    try:
        response = TestClient(main.app).post("/ask", json={
            "question": "Chậm nhất bao nhiêu giờ kể từ khi phát hiện vi phạm thì phải thông báo cho cơ quan chuyên trách?",
            "corpus": "legal"})
    finally:
        main.retriever.cache_clear()
        main.service.cache_clear()
    body = response.json()
    assert response.status_code == 200 and not body["abstained"]
    citation = body["citations"][0]
    assert citation["ref"].startswith("Điều 23 khoản 1") and citation["captured"] == "2026-10-04"
    assert "72 giờ" in body["answer"]
    assert set(body["timings_ms"]) == {"mask_ms", "search_ms", "rerank_ms", "model_ms", "verify_ms"}


def test_the_home_page_has_the_corpus_choice_and_the_disclaimer():
    text = TestClient(main.app).get("/").text
    assert 'id="corpus"' in text and "không phải tư vấn pháp lý" in text and "Trợ lý chính sách" in text


def test_compose_gates_ambient_keys_and_smoke_aborts_on_live_health(monkeypatch):
    from pathlib import Path

    import scripts.docker_smoke as docker_smoke

    compose_text = (Path(__file__).resolve().parent.parent / "compose.yaml").read_text(encoding="utf-8")
    assert 'GROQ_API_KEY: "${COMPOSE_GROQ_API_KEY:-}"' in compose_text
    assert 'LLM_API_KEY: "${COMPOSE_LLM_API_KEY:-}"' in compose_text
    assert "${GROQ_API_KEY" not in compose_text and "${LLM_API_KEY" not in compose_text

    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setenv("LLM_API_KEY", "ambient-" + "provider-token")
    res = TestClient(main.app).get("/health")
    assert res.status_code == 200 and res.json() == {"status": "ok"}
    assert res.headers["x-llm-mode"] == "live"

    asked = []
    monkeypatch.setattr(
        docker_smoke,
        "fetch_response",
        lambda url, payload=None, timeout=5: (
            asked.append(url) or ('{"status": "ok"}', {"x-llm-mode": "live"})
        ),
    )
    assert docker_smoke.main(["--base-url", "http://127.0.0.1:8010"]) == 1
    assert asked == ["http://127.0.0.1:8010/health"]
