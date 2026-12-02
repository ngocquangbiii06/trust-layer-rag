"""Deterministic, immutable corpus snapshot builder with SHA-256 manifest verification."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import uuid
from pathlib import Path
from typing import Any

from app.chunking import Chunk
from app.frozen import load_frozen
from app.legal_chunking import chunk_legal
from pipeline.ingest import VerificationError, verify_sources

MANIFEST_SCHEMA_VERSION = 1
RE_SNAPSHOT_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
RE_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class SnapshotImmutabilityError(RuntimeError):
    """Raised when an existing snapshot was tampered on disk or would be overwritten."""


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _validate_snapshot_id(snapshot_id: str) -> None:
    if not isinstance(snapshot_id, str) or not RE_SNAPSHOT_ID.fullmatch(snapshot_id):
        raise ValueError(
            f"Invalid snapshot_id {snapshot_id!r}: must match ^[a-z0-9][a-z0-9._-]{{0,63}}$"
        )


def _compute_manifest_sha256(payload: dict[str, Any]) -> str:
    canonical = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return _sha256_bytes(canonical)


def _serialize_chunk(chunk: Chunk) -> dict[str, Any]:
    return {
        "amended_by": [
            {
                "hieu_luc": note.hieu_luc,
                "kind": note.kind,
                "so_hieu": note.so_hieu,
                "text": note.text,
                "where": note.where,
            }
            for note in chunk.amended_by
        ],
        "context": chunk.context,
        "diem": list(chunk.diem),
        "dieu": chunk.dieu,
        "doc_id": chunk.doc_id,
        "heading": chunk.heading,
        "khoan": chunk.khoan,
        "part": chunk.part,
        "text": chunk.text,
    }


def _chunks_to_jsonl_bytes(chunks: list[Chunk]) -> bytes:
    lines = [
        json.dumps(_serialize_chunk(chunk), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        for chunk in chunks
    ]
    return ("\n".join(lines) + "\n").encode("utf-8")


def _run_bm25_smoke(chunks: list[Chunk], top_k: int) -> None:
    """Confirm chunks index and retrieve with positive BM25 scores without loading embeddings."""
    if not chunks:
        raise VerificationError("Cannot run BM25 smoke search on 0 chunks")

    from app.retrieval import Retriever

    retriever = Retriever(chunks, eager=False)
    k = min(max(1, top_k), len(chunks))

    seen_docs: set[str] = set()
    for chunk in chunks:
        if chunk.doc_id in seen_docs:
            continue
        seen_docs.add(chunk.doc_id)
        query = chunk.heading or chunk.text[:80]
        hits = retriever.search(query, k=k, mode="bm25")
        if not hits or hits[0].score <= 0:
            raise VerificationError(
                f"Offline BM25 smoke search failed for doc {chunk.doc_id!r} with query {query!r}"
            )


def verify_snapshot(snapshot_dir: Path) -> dict[str, Any]:
    """Verify an on-disk snapshot directory against its own `manifest.json` hashes."""
    if snapshot_dir.is_symlink() or not snapshot_dir.is_dir():
        raise SnapshotImmutabilityError(
            f"Snapshot directory missing or invalid at {snapshot_dir}"
        )
    manifest_path = snapshot_dir / "manifest.json"
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise SnapshotImmutabilityError(f"Snapshot manifest missing at {manifest_path}")

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SnapshotImmutabilityError(
            f"Corrupted snapshot manifest at {manifest_path}: {exc}"
        ) from exc

    if not isinstance(manifest, dict):
        raise SnapshotImmutabilityError(f"Snapshot manifest at {manifest_path} must be a JSON object")

    stored_hash = manifest.get("manifest_sha256")
    if not isinstance(stored_hash, str) or not RE_SHA256.fullmatch(stored_hash):
        raise SnapshotImmutabilityError(
            f"Snapshot manifest at {manifest_path} has missing or invalid manifest_sha256"
        )

    payload = {k: v for k, v in manifest.items() if k != "manifest_sha256"}
    recomputed_hash = _compute_manifest_sha256(payload)
    if recomputed_hash != stored_hash:
        raise SnapshotImmutabilityError(
            f"Snapshot manifest tampered at {manifest_path}: "
            f"stored={stored_hash}, recomputed={recomputed_hash}"
        )

    artifacts = manifest.get("artifacts")
    if not isinstance(artifacts, dict) or not artifacts:
        raise SnapshotImmutabilityError(
            f"Snapshot manifest at {manifest_path} has invalid or empty artifacts map"
        )

    for rel_path, meta in artifacts.items():
        if (
            not isinstance(rel_path, str)
            or "\\" in rel_path
            or Path(rel_path).is_absolute()
            or ".." in Path(rel_path).parts
        ):
            raise SnapshotImmutabilityError(
                f"Invalid artifact path {rel_path!r} in snapshot manifest {manifest_path}"
            )
        if not isinstance(meta, dict):
            raise SnapshotImmutabilityError(
                f"Invalid artifact metadata for {rel_path!r} in {manifest_path}"
            )
        if not isinstance(meta.get("sha256"), str) or not RE_SHA256.fullmatch(meta["sha256"]):
            raise SnapshotImmutabilityError(
                f"Invalid artifact sha256 for {rel_path!r} in {manifest_path}"
            )
        if not isinstance(meta.get("bytes"), int) or isinstance(meta.get("bytes"), bool):
            raise SnapshotImmutabilityError(
                f"Invalid artifact byte length for {rel_path!r} in {manifest_path}"
            )

    on_disk: set[str] = set()
    on_disk_dirs: set[str] = set()
    for p in snapshot_dir.rglob("*"):
        if p.is_symlink():
            raise SnapshotImmutabilityError(
                f"Snapshot directory {snapshot_dir} contains unexpected symlink "
                f"{p.relative_to(snapshot_dir).as_posix()!r}"
            )
        rel = p.relative_to(snapshot_dir).as_posix()
        if p.is_dir():
            on_disk_dirs.add(rel)
        elif p.is_file():
            on_disk.add(rel)
    on_disk.discard("manifest.json")

    expected_paths = set(artifacts.keys())
    if on_disk != expected_paths:
        missing = sorted(expected_paths - on_disk)
        extra = sorted(on_disk - expected_paths)
        raise SnapshotImmutabilityError(
            f"Snapshot directory {snapshot_dir} files do not match manifest "
            f"(missing={missing}, extra={extra})"
        )

    expected_dirs = {
        parent.as_posix()
        for rel_path in expected_paths
        for parent in Path(rel_path).parents
        if parent != Path(".")
    }
    extra_dirs = sorted(on_disk_dirs - expected_dirs)
    if extra_dirs:
        raise SnapshotImmutabilityError(
            f"Snapshot directory {snapshot_dir} contains unexpected subdirectories: {extra_dirs}"
        )

    for rel_path in sorted(expected_paths):
        file_path = snapshot_dir / rel_path
        data = file_path.read_bytes()
        expected = artifacts[rel_path]
        actual_sha = _sha256_bytes(data)
        if len(data) != expected["bytes"] or actual_sha != expected["sha256"]:
            raise SnapshotImmutabilityError(
                f"Snapshot artifact tampered on disk ({rel_path}): "
                f"actual_sha={actual_sha} ({len(data)} bytes), "
                f"expected_sha={expected['sha256']} ({expected['bytes']} bytes)"
            )

    return manifest


def _verify_existing_target(
    target_dir: Path,
    snapshot_id: str,
    manifest_sha256: str,
    artifacts_meta: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    if target_dir.is_symlink() or not target_dir.is_dir():
        raise SnapshotImmutabilityError(
            f"Snapshot path {target_dir} exists and is not a directory; refusing to overwrite"
        )
    manifest_path = target_dir / "manifest.json"
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise SnapshotImmutabilityError(
            f"Snapshot directory {target_dir} already exists without manifest.json "
            "(possible leftover partial build); refusing to overwrite"
        )
    existing = verify_snapshot(target_dir)
    if (
        existing.get("manifest_sha256") == manifest_sha256
        and existing.get("artifacts") == artifacts_meta
    ):
        return {**existing, "status": "unchanged", "snapshot_dir": str(target_dir)}
    raise SnapshotImmutabilityError(
        f"Snapshot {snapshot_id!r} already exists at {target_dir} with different content "
        f"(existing={existing.get('manifest_sha256')}, new={manifest_sha256}); "
        "refusing to overwrite an immutable snapshot"
    )


def build_snapshot(
    snapshot_id: str,
    root: Path,
    sources_path: Path | None = None,
    out_dir: Path | None = None,
    frozen_path: Path | None = None,
    verify_pdf: bool = True,
) -> dict[str, Any]:
    """Verify sources, chunk with frozen config, run offline BM25 smoke test, and emit snapshot."""
    _validate_snapshot_id(snapshot_id)

    resolved_root = Path(root).resolve()
    resolved_sources = (
        Path(sources_path).resolve()
        if sources_path is not None
        else resolved_root / "pipeline" / "sources.json"
    )
    resolved_frozen = (
        Path(frozen_path).resolve()
        if frozen_path is not None
        else resolved_root / "eval" / "frozen_config.json"
    )
    resolved_out_root = (
        Path(out_dir).resolve()
        if out_dir is not None
        else resolved_root / "storage" / "snapshots"
    )
    target_dir = resolved_out_root / snapshot_id

    verification = verify_sources(
        resolved_root,
        sources_path=resolved_sources,
        verify_pdf=verify_pdf,
    )

    if not resolved_frozen.is_file():
        raise VerificationError(f"Frozen config not found at {resolved_frozen}")
    frozen = load_frozen(resolved_frozen)

    artifact_bytes: dict[str, bytes] = {}
    all_chunks: list[Chunk] = []
    doc_entries: list[dict[str, Any]] = []

    for doc in verification["documents"]:
        md_path = Path(doc["clean_md_path"])
        md_bytes = md_path.read_bytes()
        md_text = md_bytes.decode("utf-8")

        corpus_rel = f"corpus/{md_path.name}"
        if corpus_rel in artifact_bytes:
            raise VerificationError(f"Duplicate clean_md filename in snapshot: {md_path.name!r}")
        artifact_bytes[corpus_rel] = md_bytes

        doc_chunks = chunk_legal(
            doc["doc_id"],
            md_text,
            max_chars=frozen.chunk_max_chars,
            variant=frozen.chunk_variant,
        )
        all_chunks.extend(doc_chunks)
        doc_entries.append(
            {
                "doc_id": doc["doc_id"],
                "so_hieu": doc["so_hieu"],
                "loai": doc["loai"],
                "clean_md": corpus_rel,
                "sha256": doc["clean_md_sha256"],
                "raw_sha256": doc["raw_sha256"],
                "chunk_count": len(doc_chunks),
                "amendment_notes_count": doc["amendment_notes"],
            }
        )

    _run_bm25_smoke(all_chunks, frozen.top_k)

    artifact_bytes["chunks.jsonl"] = _chunks_to_jsonl_bytes(all_chunks)
    artifact_bytes["frozen_config.json"] = resolved_frozen.read_bytes()
    artifact_bytes["sources.json"] = resolved_sources.read_bytes()

    artifacts_meta = {
        rel_path: {
            "bytes": len(data),
            "sha256": _sha256_bytes(data),
        }
        for rel_path, data in sorted(artifact_bytes.items())
    }

    manifest_payload: dict[str, Any] = {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "snapshot_id": snapshot_id,
        "parser_version": verification["parser_version"],
        "frozen_config_sha256": frozen.sha256,
        "chunk_variant": frozen.chunk_variant,
        "chunk_max_chars": frozen.chunk_max_chars,
        "retrieval_mode": frozen.mode,
        "top_k": frozen.top_k,
        "document_count": len(doc_entries),
        "chunk_count": len(all_chunks),
        "bm25_smoke_ok": True,
        "documents": doc_entries,
        "artifacts": artifacts_meta,
    }
    manifest_sha256 = _compute_manifest_sha256(manifest_payload)
    manifest = {**manifest_payload, "manifest_sha256": manifest_sha256}
    manifest_bytes = (
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")

    # Immutability enforcement: verify existing snapshot before staging a new build.
    if target_dir.exists() or target_dir.is_symlink():
        return _verify_existing_target(target_dir, snapshot_id, manifest_sha256, artifacts_meta)

    resolved_out_root.mkdir(parents=True, exist_ok=True)
    staging_dir = (
        resolved_out_root / f".building-{snapshot_id}-{os.getpid()}-{uuid.uuid4().hex}"
    )
    try:
        staging_dir.mkdir(parents=False, exist_ok=False)
        for rel_path, data in sorted(artifact_bytes.items()):
            dest = staging_dir / rel_path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        (staging_dir / "manifest.json").write_bytes(manifest_bytes)
        verify_snapshot(staging_dir)

        try:
            os.replace(staging_dir, target_dir)
        except OSError:
            if target_dir.exists() or target_dir.is_symlink():
                return _verify_existing_target(
                    target_dir, snapshot_id, manifest_sha256, artifacts_meta
                )
            raise
    finally:
        if staging_dir.exists():
            shutil.rmtree(staging_dir, ignore_errors=True)

    return {**manifest, "status": "created", "snapshot_dir": str(target_dir)}
