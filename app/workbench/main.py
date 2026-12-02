"""Injected HTTP contract. Concrete persistence and execution arrive in T4/T5."""

from typing import Annotated, Protocol
from uuid import UUID

from fastapi import FastAPI, Header, HTTPException, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.pii import mask_pii
from app.workbench.schemas import (
    ProcessRequest,
    QuestionCreate,
    QuestionSnapshot,
    RunSnapshot,
    RunState,
)
from app.workbench.settings import WorkbenchSettings


class IdempotencyConflict(Exception):
    """An existing request key has a different masked payload."""


class RunConflict(Exception):
    """An existing run belongs to another question."""


class StoreUnavailable(Exception):
    """Persistence is unavailable; never include credentials in its HTTP response."""


class RunStore(Protocol):
    def create_question(
        self, request_key: UUID, question_masked: str, corpus: str,
    ) -> tuple[QuestionSnapshot, bool]: ...

    def get_question(self, question_id: UUID) -> QuestionSnapshot | None: ...

    def get_run(self, run_id: UUID) -> RunSnapshot | None: ...

    def is_ready(self) -> bool:
        """Check DB/migration/active-snapshot readiness without a provider call."""
        ...


class RunProcessor(Protocol):
    def process(self, question_id: UUID, run_id: UUID) -> RunSnapshot:
        """Wait for a new run; return an existing processing/terminal run unchanged."""
        ...


def create_app(
    settings: WorkbenchSettings, store: RunStore, processor: RunProcessor,
) -> FastAPI:
    app = FastAPI(title="Trust-layer Review Workbench", version="0.1.0")
    app.state.settings = settings

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, error: RequestValidationError):
        # FastAPI's default includes the raw invalid input, which may contain PII.
        return JSONResponse(status_code=422, content={
            "detail": [
                {"loc": (["body", "[extra]"] if item["type"] == "extra_forbidden"
                         else list(item["loc"])),
                 "type": item["type"], "msg": item["msg"]}
                for item in error.errors()
            ],
        })

    @app.exception_handler(StoreUnavailable)
    async def unavailable(request, error: StoreUnavailable):
        return JSONResponse(status_code=503, content={"detail": "STORE_UNAVAILABLE"})

    @app.post("/v1/questions", response_model=QuestionSnapshot, status_code=201)
    def create_question(
        body: QuestionCreate, response: Response,
        request_key: Annotated[UUID, Header(alias="Idempotency-Key")],
    ) -> QuestionSnapshot:
        masked = mask_pii(body.question)
        try:
            question, created = store.create_question(request_key, masked.text, body.corpus)
        except IdempotencyConflict:
            raise HTTPException(status_code=409, detail="IDEMPOTENCY_CONFLICT") from None
        response.status_code = 201 if created else 200
        return question

    @app.get("/v1/questions/{question_id}", response_model=QuestionSnapshot)
    def get_question(question_id: UUID) -> QuestionSnapshot:
        question = store.get_question(question_id)
        if question is None:
            raise HTTPException(status_code=404, detail="QUESTION_NOT_FOUND")
        return question

    @app.post(
        "/v1/questions/{question_id}/process", response_model=RunSnapshot,
        responses={202: {"model": RunSnapshot, "description": "Run already processing"}},
    )
    def process_question(
        question_id: UUID, body: ProcessRequest, response: Response,
    ) -> RunSnapshot:
        if store.get_question(question_id) is None:
            raise HTTPException(status_code=404, detail="QUESTION_NOT_FOUND")
        try:
            run = processor.process(question_id, body.run_id)
        except RunConflict:
            raise HTTPException(status_code=409, detail="RUN_CONFLICT") from None
        response.status_code = 202 if run.state == RunState.PROCESSING else 200
        return run

    @app.get("/v1/runs/{run_id}", response_model=RunSnapshot)
    def get_run(run_id: UUID) -> RunSnapshot:
        run = store.get_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="RUN_NOT_FOUND")
        return run

    @app.get("/health/live")
    def live() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/health/ready")
    def ready() -> dict[str, str]:
        try:
            available = store.is_ready()
        except Exception:
            available = False
        if not available:
            raise HTTPException(status_code=503, detail="NOT_READY")
        return {"status": "ready"}

    return app

