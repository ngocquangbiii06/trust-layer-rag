"""HTTP payloads for the workbench; no storage or model side effects."""

from datetime import datetime
from enum import StrEnum
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RunState(StrEnum):
    CREATED = "created"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    UNCERTAIN = "uncertain"


class Outcome(StrEnum):
    ANSWERED = "answered"
    ABSTAINED = "abstained"


class LLMMode(StrEnum):
    OFFLINE = "offline"
    REPLAY = "replay"
    LIVE = "live"


class ReviewVerdict(StrEnum):
    ACCEPT = "accept"
    REJECT = "reject"
    NEEDS_REVISION = "needs_revision"


class QuestionCreate(ContractModel):
    question: str = Field(min_length=3, max_length=1000)
    corpus: Literal["legal"]


class QuestionSnapshot(ContractModel):
    question_id: UUID
    question_masked: str
    corpus: Literal["legal"]
    created_at: datetime
    run_ids: list[UUID] = Field(default_factory=list)


class ProcessRequest(ContractModel):
    run_id: UUID


class ReviewCreate(ContractModel):
    review_id: UUID
    reviewer_alias: str = Field(min_length=1, max_length=100)
    verdict: ReviewVerdict
    reason_codes: list[str]
    note: str = Field(max_length=2000)


class RunCitation(ContractModel):
    id: int
    doc_id: str
    doc_title: str
    heading: str
    quote: str
    ref: str = ""
    source_url: str = ""
    amendments: list[str] = Field(default_factory=list)
    dieu: str = ""
    khoan: str = ""
    captured: str = ""


class RunResult(ContractModel):
    question_masked: str
    answer: str
    abstained: bool
    reason: str
    citations: list[RunCitation]
    pii_types: list[str] = Field(default_factory=list)
    retrieved_docs: list[str] = Field(default_factory=list)
    retrieved_refs: list[list[str]] = Field(default_factory=list)
    timings_ms: dict[str, int] = Field(default_factory=dict)
    n_claims: int = 0


class Usage(ContractModel):
    tokens_in: int | None = Field(default=None, ge=0)
    tokens_out: int | None = Field(default=None, ge=0)


class RunVersions(ContractModel):
    config_sha256: str
    prompt_version: str
    model: str | None = None


class RunTimestamps(ContractModel):
    created_at: datetime
    claimed_at: datetime | None = None
    deadline_at: datetime | None = None
    dispatched_at: datetime | None = None
    finished_at: datetime | None = None


class RunSnapshot(ContractModel):
    run_id: UUID
    question_id: UUID
    snapshot_id: str | None
    state: RunState
    outcome: Outcome | None = None
    result: RunResult | None = None
    error_code: str | None = None
    mode: LLMMode
    versions: RunVersions
    timestamps: RunTimestamps
    latency_ms: int | None = Field(default=None, ge=0)
    usage: Usage = Field(default_factory=Usage)

