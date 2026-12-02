"""CLI entrypoint for `python -m pipeline`."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from pipeline.ingest import REPO_ROOT, VerificationError, verify_sources
from pipeline.snapshot import SnapshotImmutabilityError, build_snapshot


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m pipeline",
        description="Declarative legal source verification and immutable snapshot builder.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_verify = sub.add_parser("verify", help="Verify legal sources declared in sources.json.")
    p_verify.add_argument("--root", type=Path, default=REPO_ROOT, help="Project root directory.")
    p_verify.add_argument(
        "--sources", type=Path, default=None, help="Path to sources.json registry."
    )
    p_verify.add_argument(
        "--md-only",
        action="store_true",
        help="Verify cleaned markdown structure and annotations without reading raw PDFs.",
    )

    p_snap = sub.add_parser(
        "build-snapshot",
        help="Verify sources and build an immutable SHA-256 corpus snapshot.",
    )
    p_snap.add_argument(
        "--snapshot-id",
        required=True,
        help="Immutable snapshot identifier (^[a-z0-9][a-z0-9._-]{0,63}$).",
    )
    p_snap.add_argument("--root", type=Path, default=REPO_ROOT, help="Project root directory.")
    p_snap.add_argument(
        "--sources", type=Path, default=None, help="Path to sources.json registry."
    )
    p_snap.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Parent directory for snapshots (default: <root>/storage/snapshots).",
    )
    p_snap.add_argument(
        "--frozen-config",
        type=Path,
        default=None,
        help="Path to frozen_config.json (default: <root>/eval/frozen_config.json).",
    )
    p_snap.add_argument(
        "--md-only",
        action="store_true",
        help="Skip raw PDF verification when building the snapshot.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    args = _build_parser().parse_args(argv)

    try:
        if args.command == "verify":
            result = verify_sources(
                root=args.root,
                sources_path=args.sources,
                verify_pdf=not args.md_only,
            )
        elif args.command == "build-snapshot":
            result = build_snapshot(
                snapshot_id=args.snapshot_id,
                root=args.root,
                sources_path=args.sources,
                out_dir=args.out_dir,
                frozen_path=args.frozen_config,
                verify_pdf=not args.md_only,
            )
        else:
            raise ValueError(f"Unknown command: {args.command}")
    except (VerificationError, SnapshotImmutabilityError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
