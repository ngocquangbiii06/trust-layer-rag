"""The frozen search configuration (eval/frozen_config.json) and what it means for a run.

Every legal evaluation that is reported reads its search settings from this file, so a report cannot
quietly use another configuration. The hash of the file is printed in the report.
"""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

PATH = Path(__file__).resolve().parent.parent / "eval" / "frozen_config.json"


@dataclass(frozen=True)
class Frozen:
    mode: str  # bm25 | dense | hybrid
    top_k: int
    chunk_variant: str
    chunk_max_chars: int
    embedding: str | None
    rerank: str | None
    sha256: str
    polarity: bool = False  # the verifier's negation check, off until measured (WP3.3)

    @property
    def needs_embedding(self) -> bool:
        return self.mode != "bm25" or self.rerank is not None


def load_frozen(path: Path = PATH) -> Frozen:
    raw = path.read_bytes()
    config = json.loads(raw.decode("utf-8"))
    retrieval, chunking = config["retrieval"], config["chunking"]
    verifier = config.get("verifier") or {}
    return Frozen(retrieval["mode"], config["top_k"], chunking["variant"], chunking["max_chars"],
                  retrieval.get("embedding"), retrieval.get("rerank"), hashlib.sha256(raw).hexdigest(),
                  bool(verifier.get("polarity", False)))
