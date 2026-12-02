"""Declarative legal ingestion verification and immutable snapshot pipeline."""

from pipeline.ingest import (
    SourceSpec,
    SourcesRegistry,
    VerificationError,
    load_sources,
    verify_sources,
)
from pipeline.snapshot import (
    SnapshotImmutabilityError,
    build_snapshot,
    verify_snapshot,
)

__all__ = [
    "SnapshotImmutabilityError",
    "SourceSpec",
    "SourcesRegistry",
    "VerificationError",
    "build_snapshot",
    "load_sources",
    "verify_snapshot",
    "verify_sources",
]
