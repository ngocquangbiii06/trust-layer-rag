"""Explicit configuration; an available API key never chooses live mode."""

import os
from collections.abc import Mapping
from datetime import date
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, SecretStr

from app.workbench.schemas import LLMMode


class WorkbenchSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    llm_mode: LLMMode = LLMMode.OFFLINE
    database_url: SecretStr | None = Field(default=None, repr=False, exclude=True)
    admin_token: SecretStr | None = Field(default=None, repr=False, exclude=True)
    llm_api_key: SecretStr | None = Field(default=None, repr=False, exclude=True)
    llm_model: str | None = None
    llm_base_url: str | None = None
    snapshot_dir: Path = Path("storage/snapshots")
    replay_cache_dir: Path = Path("eval/llm_cache")
    live_until: date | None = None
    live_daily_limit: int = Field(default=0, ge=0)
    process_deadline_s: int = Field(default=45, gt=0)

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "WorkbenchSettings":
        env = os.environ if environ is None else environ
        names = {
            "llm_mode": "WORKBENCH_LLM_MODE",
            "database_url": "WORKBENCH_DATABASE_URL",
            "admin_token": "WORKBENCH_ADMIN_TOKEN",
            "llm_model": "LLM_MODEL",
            "llm_base_url": "LLM_BASE_URL",
            "snapshot_dir": "WORKBENCH_SNAPSHOT_DIR",
            "replay_cache_dir": "WORKBENCH_REPLAY_CACHE_DIR",
            "live_until": "WORKBENCH_LIVE_UNTIL",
            "live_daily_limit": "WORKBENCH_LIVE_DAILY_LIMIT",
            "process_deadline_s": "WORKBENCH_PROCESS_DEADLINE_S",
        }
        values = {field: env[name] for field, name in names.items() if env.get(name)}
        key = env.get("LLM_API_KEY") or env.get("GROQ_API_KEY")
        if key:
            values["llm_api_key"] = key
        return cls(**values)

