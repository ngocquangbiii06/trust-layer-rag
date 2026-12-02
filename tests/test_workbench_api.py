"""Workbench HTTP contract; all storage/processing are in-memory fakes."""

from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient


def make_client(*, state="completed", outcome="answered", ready=True):
    from app.workbench.main import IdempotencyConflict, RunConflict, create_app
    from app.workbench.schemas import (
        QuestionSnapshot,
        RunResult,
        RunSnapshot,
        RunTimestamps,
        RunVersions,
    )
    from app.workbench.settings import WorkbenchSettings

    class MemoryStore:
        def __init__(self):
            self.questions = {}
            self.keys = {}
            self.runs = {}
            self.ready = ready

        def create_question(self, request_key, question_masked, corpus):
            if request_key in self.keys:
                previous = self.questions[self.keys[request_key]]
                if (previous.question_masked, previous.corpus) != (question_masked, corpus):
                    raise IdempotencyConflict
                return previous, False
            record = QuestionSnapshot(
                question_id=uuid4(), question_masked=question_masked, corpus=corpus,
                created_at=datetime.now(UTC), run_ids=[],
            )
            self.questions[record.question_id] = record
            self.keys[request_key] = record.question_id
            return record, True

        def get_question(self, question_id):
            return self.questions.get(question_id)

        def get_run(self, run_id):
            return self.runs.get(run_id)

        def is_ready(self):
            return self.ready

    store = MemoryStore()

    class FakeProcessor:
        calls = 0

        def process(self, question_id, run_id):
            if run_id in store.runs:
                previous = store.runs[run_id]
                if previous.question_id != question_id:
                    raise RunConflict
                return previous
            self.calls += 1
            question = store.get_question(question_id)
            result = None
            final_outcome = None
            error_code = None
            if state == "completed":
                final_outcome = outcome
                result = RunResult(
                    question_masked=question.question_masked,
                    answer="Nguồn giả lập." if outcome == "answered" else "",
                    abstained=outcome == "abstained", reason="synthetic",
                    citations=[],
                )
            elif state in {"failed", "uncertain"}:
                error_code = "CACHE_MISS" if state == "failed" else "PROCESS_INTERRUPTED"
            record = RunSnapshot(
                run_id=run_id, question_id=question_id, snapshot_id="synthetic-v0",
                state=state, outcome=final_outcome, result=result, error_code=error_code,
                mode="offline",
                versions=RunVersions(config_sha256="a" * 64, prompt_version="synthetic-v1"),
                timestamps=RunTimestamps(created_at=datetime.now(UTC)),
            )
            store.runs[run_id] = record
            question.run_ids.append(run_id)
            return record

    processor = FakeProcessor()
    settings = WorkbenchSettings.from_env({})
    app = create_app(settings=settings, store=store, processor=processor)
    return SimpleNamespace(
        client=TestClient(app), store=store, processor=processor, settings=settings,
    )


def intake(context, question="Câu hỏi giả lập?", key=None):
    return context.client.post(
        "/v1/questions",
        headers={"Idempotency-Key": str(key or uuid4())},
        json={"question": question, "corpus": "legal"},
    )


@pytest.mark.parametrize("length,status", [(2, 422), (3, 201), (1000, 201), (1001, 422)])
def test_question_length_boundaries(length, status):
    context = make_client()
    assert intake(context, "a" * length).status_code == status


def test_question_rejects_other_corpus():
    context = make_client()
    response = context.client.post(
        "/v1/questions", headers={"Idempotency-Key": str(uuid4())},
        json={"question": "Câu hỏi?", "corpus": "all"},
    )
    assert response.status_code == 422 and not context.store.questions


@pytest.mark.parametrize("headers", [{}, {"Idempotency-Key": "invalid"}])
def test_intake_requires_uuid_key(headers):
    context = make_client()
    response = context.client.post(
        "/v1/questions", headers=headers,
        json={"question": "Câu hỏi?", "corpus": "legal"},
    )
    assert response.status_code == 422 and not context.store.questions


def test_duplicate_intake_returns_original_id():
    context = make_client()
    key = uuid4()
    first = intake(context, key=key)
    again = intake(context, key=key)
    assert first.status_code == 201 and again.status_code == 200
    assert first.json()["question_id"] == again.json()["question_id"]
    assert len(context.store.questions) == 1 and context.processor.calls == 0


def test_changed_payload_same_key_conflicts():
    context = make_client()
    key = uuid4()
    first = intake(context, "SĐT 0912345678 hỏi nội dung A?", key)
    conflict = intake(context, "SĐT 0912345678 hỏi nội dung B?", key)
    saved = context.client.get("/v1/questions/" + first.json()["question_id"])
    assert conflict.status_code == 409
    assert saved.json()["question_masked"] == "SĐT [SDT] hỏi nội dung A?"
    assert len(context.store.questions) == 1


def test_idempotency_compares_after_masking():
    context = make_client()
    key = uuid4()
    first = intake(context, "SĐT 0912345678 hỏi nội dung A?", key)
    again = intake(context, "SĐT 0987654321 hỏi nội dung A?", key)
    assert again.status_code == 200
    assert first.json() == again.json()
    assert "0912345678" not in str(context.store.questions)
    assert "0987654321" not in str(context.store.questions)


@pytest.mark.parametrize("endpoint", ["questions", "runs"])
def test_unknown_id_returns_404(endpoint):
    context = make_client()
    response = context.client.get(f"/v1/{endpoint}/{uuid4()}")
    assert response.status_code == 404 and context.processor.calls == 0


def test_processing_unknown_question_does_not_create_a_run():
    context = make_client()
    response = context.client.post(
        f"/v1/questions/{uuid4()}/process", json={"run_id": str(uuid4())},
    )
    assert response.status_code == 404
    assert not context.store.runs and context.processor.calls == 0


def test_process_request_requires_uuid():
    context = make_client()
    question_id = intake(context).json()["question_id"]
    response = context.client.post(
        f"/v1/questions/{question_id}/process", json={"run_id": "invalid"},
    )
    assert response.status_code == 422 and context.processor.calls == 0


def test_duplicate_processing_run_returns_202():
    context = make_client(state="processing")
    question_id = intake(context).json()["question_id"]
    run_id = str(uuid4())
    url = f"/v1/questions/{question_id}/process"
    first = context.client.post(url, json={"run_id": run_id})
    again = context.client.post(url, json={"run_id": run_id})
    assert first.status_code == again.status_code == 202
    assert first.json() == again.json()
    assert first.json()["state"] == "processing" and context.processor.calls == 1


@pytest.mark.parametrize(
    "state,outcome", [
        ("completed", "answered"), ("completed", "abstained"),
        ("failed", None), ("uncertain", None),
    ],
)
def test_terminal_run_retries_and_gets_return_the_same_snapshot(state, outcome):
    context = make_client(state=state, outcome=outcome)
    question_id = intake(context, "SĐT 0912345678 có nội dung gì?").json()["question_id"]
    run_id = str(uuid4())
    url = f"/v1/questions/{question_id}/process"
    first = context.client.post(url, json={"run_id": run_id})
    again = context.client.post(url, json={"run_id": run_id})
    saved = context.client.get(f"/v1/runs/{run_id}")
    question = context.client.get(f"/v1/questions/{question_id}")
    assert first.status_code == again.status_code == saved.status_code == 200
    assert first.json() == again.json() == saved.json()
    body = saved.json()
    assert body["state"] == state and body["outcome"] == outcome
    assert body["snapshot_id"] == "synthetic-v0"
    assert body["versions"]["prompt_version"] == "synthetic-v1"
    assert body["timestamps"]["created_at"]
    assert question.json()["run_ids"] == [run_id]
    assert "0912345678" not in first.text + again.text + saved.text + question.text
    assert context.processor.calls == 1


def test_run_id_cannot_be_reused_for_another_question():
    context = make_client()
    first_id = intake(context, "Nội dung A?").json()["question_id"]
    second_id = intake(context, "Nội dung B?").json()["question_id"]
    run_id = str(uuid4())
    context.client.post(f"/v1/questions/{first_id}/process", json={"run_id": run_id})
    conflict = context.client.post(
        f"/v1/questions/{second_id}/process", json={"run_id": run_id},
    )
    assert conflict.status_code == 409 and context.processor.calls == 1


def test_validation_error_does_not_echo_unmasked_question(caplog):
    context = make_client()
    response = intake(context, "SĐT 0912345678 " + "a" * 1000)
    assert response.status_code == 422
    assert "0912345678" not in response.text + caplog.text


def test_present_key_does_not_enable_live_or_expose_secrets(monkeypatch, caplog):
    from app.workbench.settings import WorkbenchSettings

    secret = "synthetic-secret-value"
    monkeypatch.setenv("GROQ_API_KEY", secret)
    monkeypatch.setenv("LLM_API_KEY", secret)
    monkeypatch.delenv("WORKBENCH_LLM_MODE", raising=False)
    settings = WorkbenchSettings.from_env()
    assert settings.llm_mode == "offline" and settings.live_daily_limit == 0
    context = make_client()
    assert intake(context).status_code == 201
    private = WorkbenchSettings(
        llm_api_key=secret, admin_token=secret,
        database_url="postgresql://user:" + secret + "@localhost/test",
    )
    assert secret not in repr(private)
    assert secret not in str(private.model_dump())
    assert secret not in private.model_dump_json() + caplog.text
    assert context.processor.calls == 0


@pytest.mark.parametrize("ready,status", [(True, 200), (False, 503)])
def test_health_checks_storage_without_processing(ready, status):
    context = make_client(ready=ready)
    assert context.client.get("/health/live").status_code == 200
    assert context.client.get("/health/ready").status_code == status
    assert context.processor.calls == 0


def test_storage_error_is_unavailable_without_leaking_details(caplog):
    context = make_client()

    def broken():
        raise RuntimeError("synthetic-private-dsn")

    context.store.is_ready = broken
    response = context.client.get("/health/ready")
    assert response.status_code == 503
    assert "synthetic-private-dsn" not in response.text + caplog.text


def test_review_schema_has_uuid_and_supported_verdict():
    from pydantic import ValidationError

    from app.workbench.schemas import ReviewCreate

    payload = {
        "review_id": str(uuid4()), "reviewer_alias": "reviewer-a",
        "verdict": "needs_revision", "reason_codes": ["citation"], "note": "Thiếu nguồn",
    }
    assert ReviewCreate(**payload).verdict == "needs_revision"
    with pytest.raises(ValidationError):
        ReviewCreate(**(payload | {"verdict": "anything"}))


@pytest.mark.parametrize("extra_name", ["0912345678", "synthetic@example.test"])
def test_extra_field_validation_does_not_echo_personal_data_in_field_name(extra_name):
    context = make_client()
    response = context.client.post(
        "/v1/questions", headers={"Idempotency-Key": str(uuid4())},
        json={"question": "Câu hỏi giả lập?", "corpus": "legal", extra_name: "unused"},
    )
    assert response.status_code == 422
    assert extra_name not in response.text
    assert not context.store.questions and context.processor.calls == 0

