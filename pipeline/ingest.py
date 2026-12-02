"""Declarative legal source registry and ingestion verification.

Loads `pipeline/sources.json` using stdlib `json` only. PDF extraction helpers from
`scripts/pdf_lines.py` and `scripts/ingest_legal.py` are imported lazily only when
`verify_pdf=True`, so importing `pipeline` never requires `pdfminer.six`.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import unicodedata
from collections import Counter
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Callable

from app.legal_chunking import chunk_legal

REPO_ROOT = Path(__file__).resolve().parent.parent
MARK_OPEN, MARK_CLOSE = "\u27e6", "\u27e7"
RE_MARK = re.compile(re.escape(MARK_OPEN) + r"([\d,\s]+)" + re.escape(MARK_CLOSE))
RE_CHUONG = re.compile(r"^Chương\s+([IVXLCDM]+)\b")
RE_MUC = re.compile(r"^Mục\s+(\d+)\b")
RE_DIEU = re.compile(r"^Điều\s+(\d+)([a-zđ]?)\.\s+\S")
RE_KHOAN = re.compile(r"^(\d+)([a-z]?)\.\s+\S")
RE_DIEM = re.compile(r"^([a-zđ])\)\s+\S")
RE_SHA256 = re.compile(r"^[0-9a-f]{64}$")
RE_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

VN_DIEM_LETTERS = "abcdđeghiklmnopqrstuvxy"
REQUIRED_META_KEYS = (
    "doc_id",
    "so_hieu",
    "ten",
    "ngay_hieu_luc",
    "nguon_url",
    "ngay_tai",
    "sha256_goc",
)
VALID_ANNOTATION_KINDS = frozenset({"sửa đổi", "bổ sung", "bãi bỏ", "ghi chú"})


class VerificationError(RuntimeError):
    """Raised when a legal source fails schema, PDF, structure, or annotation verification."""


@dataclass(frozen=True)
class SourceSpec:
    doc_id: str
    so_hieu: str
    loai: str
    slug: str
    raw_pdf: str | None
    clean_md: str
    expected_raw_sha256: str | None
    top_cut: float
    tail_marker: str | None
    expect_chapters: int | None
    expect_articles: int | None
    expect_amendment_notes: bool | int | tuple[str, ...] | None
    allow_diem_gaps: tuple[dict[str, str], ...] = ()


@dataclass(frozen=True)
class SourcesRegistry:
    schema_version: int
    parser_version: str
    sources: tuple[SourceSpec, ...]


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _nospace(text: str) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFC", text))


def _resolve_path(root: Path, raw: str) -> Path:
    path = Path(raw)
    return path if path.is_absolute() else root / path


def _is_strict_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _validate_iso_date(value: str, label: str, problems: list[str]) -> None:
    if not RE_ISO_DATE.fullmatch(value):
        problems.append(f"{label}: invalid ISO date format {value!r} (expected YYYY-MM-DD)")
        return
    try:
        date.fromisoformat(value)
    except ValueError:
        problems.append(f"{label}: invalid calendar date {value!r}")


def _parse_diem_gaps(raw_gaps: Any, doc_id: str) -> tuple[dict[str, str], ...]:
    if raw_gaps is None:
        return ()
    if not isinstance(raw_gaps, list):
        raise VerificationError(f"{doc_id}: allow_diem_gaps must be a list")
    parsed: list[dict[str, str]] = []
    for idx, item in enumerate(raw_gaps):
        if not isinstance(item, dict):
            raise VerificationError(f"{doc_id}: allow_diem_gaps[{idx}] must be an object")
        gap: dict[str, str] = {}
        for key in ("dieu", "khoan", "from", "to"):
            val = item.get(key)
            if not isinstance(val, str):
                raise VerificationError(
                    f"{doc_id}: allow_diem_gaps[{idx}].{key} must be a string"
                )
            gap[key] = val
        if not gap["dieu"] or not gap["to"]:
            raise VerificationError(
                f"{doc_id}: allow_diem_gaps[{idx}] requires non-empty 'dieu' and 'to'"
            )
        parsed.append(gap)
    return tuple(parsed)


def load_sources(sources_path: Path) -> SourcesRegistry:
    """Load and validate a declarative `sources.json` registry using stdlib json."""
    try:
        raw_text = sources_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise VerificationError(f"Cannot read sources registry {sources_path}: {exc}") from exc

    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise VerificationError(f"Invalid JSON in {sources_path}: {exc}") from exc

    if not isinstance(data, dict):
        raise VerificationError(f"{sources_path}: root JSON value must be an object")

    schema_version = data.get("schema_version")
    if not _is_strict_int(schema_version) or schema_version != 1:
        raise VerificationError(f"{sources_path}: schema_version must be 1, got {schema_version!r}")

    parser_version = data.get("parser_version")
    if not isinstance(parser_version, str) or not parser_version.strip():
        raise VerificationError(f"{sources_path}: parser_version must be a non-empty string")

    raw_sources = data.get("sources")
    if not isinstance(raw_sources, list) or not raw_sources:
        raise VerificationError(f"{sources_path}: sources must be a non-empty list")

    seen_ids: set[str] = set()
    specs: list[SourceSpec] = []
    for idx, entry in enumerate(raw_sources):
        if not isinstance(entry, dict):
            raise VerificationError(f"{sources_path}: sources[{idx}] must be an object")

        required_strings = ("doc_id", "so_hieu", "loai", "slug", "clean_md")
        for key in required_strings:
            val = entry.get(key)
            if not isinstance(val, str) or not val.strip():
                raise VerificationError(
                    f"{sources_path}: sources[{idx}].{key} must be a non-empty string"
                )

        doc_id = entry["doc_id"]
        if doc_id in seen_ids:
            raise VerificationError(f"{sources_path}: duplicate doc_id {doc_id!r}")
        seen_ids.add(doc_id)

        raw_pdf = entry.get("raw_pdf")
        if raw_pdf is not None and (not isinstance(raw_pdf, str) or not raw_pdf.strip()):
            raise VerificationError(f"{doc_id}: raw_pdf must be a non-empty string or null")

        expected_sha = entry.get("expected_raw_sha256")
        if expected_sha is not None:
            if not isinstance(expected_sha, str) or not RE_SHA256.fullmatch(expected_sha):
                raise VerificationError(
                    f"{doc_id}: expected_raw_sha256 must be a 64-char lowercase hex SHA-256 or null"
                )

        top_cut_raw = entry.get("top_cut", 800.0)
        if isinstance(top_cut_raw, bool) or not isinstance(top_cut_raw, (int, float)):
            raise VerificationError(f"{doc_id}: top_cut must be numeric")
        top_cut = float(top_cut_raw)

        tail_marker = entry.get("tail_marker")
        if tail_marker is not None and not isinstance(tail_marker, str):
            raise VerificationError(f"{doc_id}: tail_marker must be a string or null")

        expect_chapters = entry.get("expect_chapters")
        if expect_chapters is not None and (not _is_strict_int(expect_chapters) or expect_chapters < 0):
            raise VerificationError(f"{doc_id}: expect_chapters must be a non-negative integer or null")

        expect_articles = entry.get("expect_articles")
        if expect_articles is not None and (not _is_strict_int(expect_articles) or expect_articles < 0):
            raise VerificationError(f"{doc_id}: expect_articles must be a non-negative integer or null")

        expect_notes_raw = entry.get("expect_amendment_notes")
        expect_notes: bool | int | tuple[str, ...] | None
        if expect_notes_raw is None or isinstance(expect_notes_raw, bool):
            expect_notes = expect_notes_raw
        elif _is_strict_int(expect_notes_raw) and expect_notes_raw >= 0:
            expect_notes = expect_notes_raw
        elif isinstance(expect_notes_raw, list) and all(isinstance(x, str) for x in expect_notes_raw):
            expect_notes = tuple(expect_notes_raw)
        else:
            raise VerificationError(
                f"{doc_id}: expect_amendment_notes must be bool, non-negative int, list[str], or null"
            )

        allow_gaps = _parse_diem_gaps(entry.get("allow_diem_gaps"), doc_id)
        specs.append(
            SourceSpec(
                doc_id=doc_id,
                so_hieu=entry["so_hieu"],
                loai=entry["loai"],
                slug=entry["slug"],
                raw_pdf=raw_pdf,
                clean_md=entry["clean_md"],
                expected_raw_sha256=expected_sha,
                top_cut=top_cut,
                tail_marker=tail_marker,
                expect_chapters=expect_chapters,
                expect_articles=expect_articles,
                expect_amendment_notes=expect_notes,
                allow_diem_gaps=allow_gaps,
            )
        )

    return SourcesRegistry(
        schema_version=schema_version,
        parser_version=parser_version,
        sources=tuple(specs),
    )


def _load_pdf_helpers(
    root: Path,
) -> tuple[
    Callable[[Path], list[Any]],
    Callable[[list[Any], Any], tuple[list[Any], list[Any]]],
    Callable[[list[Any]], dict[str, str]],
    Callable[[list[Any]], list[Any]],
    Callable[[str], dict[str, str]],
]:
    """Lazily import PDF helpers from `scripts/` so `pdfminer` is only needed when `verify_pdf=True`."""
    candidates = [root / "scripts", REPO_ROOT / "scripts"]
    scripts_dir = next(
        (d for d in candidates if (d / "pdf_lines.py").is_file() and (d / "ingest_legal.py").is_file()),
        None,
    )
    if scripts_dir is None:
        raise VerificationError(
            "PDF verification requires scripts/pdf_lines.py and scripts/ingest_legal.py; "
            "pass --md-only when raw PDFs or scripts are unavailable"
        )

    scripts_str = str(scripts_dir)
    if scripts_str not in sys.path:
        sys.path.insert(0, scripts_str)
    try:
        import ingest_legal  # type: ignore[import-not-found]
        import pdf_lines  # type: ignore[import-not-found]
    except ModuleNotFoundError as exc:
        raise VerificationError(
            f"PDF verification requires pdfminer.six (ingest extra) or --md-only: {exc}"
        ) from exc

    return (
        pdf_lines.read_lines,
        ingest_legal.split_body_and_notes,
        ingest_legal.collect_footnotes,
        ingest_legal.build_paragraphs,
        ingest_legal.parse_footnote,
    )


def cut_body_by_marker(
    body: list[Any], tail_marker: str | None, doc_id: str
) -> tuple[list[Any], list[Any]]:
    """Declaratively slice PDF body from first Chương/Điều to `tail_marker` (no hardcoded doc_id)."""
    start = next((i for i, ln in enumerate(body) if RE_CHUONG.match(ln.text)), None)
    if start is None:
        start = next((i for i, ln in enumerate(body) if RE_DIEU.match(ln.text)), None)
    if start is None:
        raise VerificationError(f"{doc_id}: could not locate start of legal body (Chương/Điều) in PDF")

    if not tail_marker:
        return body[start:], []

    end = next(
        (i for i in range(start, len(body)) if body[i].text.startswith(tail_marker)),
        None,
    )
    if end is None:
        raise VerificationError(
            f"{doc_id}: tail_marker {tail_marker!r} not found in extracted PDF body"
        )
    return body[start:end], body[end:]


def _parse_front_matter(
    spec: SourceSpec, md_text: str, md_path: Path
) -> tuple[dict[str, list[str]], list[str]]:
    if not md_text.startswith("---\n") or "\n---\n" not in md_text:
        raise VerificationError(f"{spec.doc_id} ({md_path}): missing YAML-style front-matter block")

    head, body = md_text.split("\n---\n", 1)
    meta: dict[str, list[str]] = {}
    problems: list[str] = []

    for lineno, line in enumerate(head.removeprefix("---\n").splitlines(), start=2):
        if ": " not in line:
            problems.append(f"front-matter line {lineno}: expected 'key: value', got {line!r}")
            continue
        key, value = line.split(": ", 1)
        if not key.strip() or not value.strip():
            problems.append(f"front-matter line {lineno}: empty key or value in {line!r}")
            continue
        meta.setdefault(key.strip(), []).append(value.strip())

    for key in REQUIRED_META_KEYS:
        if key not in meta or not meta[key][0]:
            problems.append(f"missing required front-matter key {key!r}")

    if meta.get("doc_id") != [spec.doc_id]:
        problems.append(
            f"front-matter doc_id {meta.get('doc_id')!r} does not match registry doc_id {spec.doc_id!r}"
        )
    if meta.get("so_hieu") != [spec.so_hieu]:
        problems.append(
            f"front-matter so_hieu {meta.get('so_hieu')!r} does not match registry so_hieu {spec.so_hieu!r}"
        )
    if "loai" in meta and meta["loai"] != [spec.loai]:
        problems.append(
            f"front-matter loai {meta['loai']!r} does not match registry loai {spec.loai!r}"
        )

    for key, values in meta.items():
        if key.startswith("ngay_"):
            for value in values:
                _validate_iso_date(value, f"front-matter {key}", problems)

    if "sha256_goc" in meta:
        if len(meta["sha256_goc"]) != 1:
            problems.append("front-matter sha256_goc must appear exactly once")
        elif spec.expected_raw_sha256 is not None:
            if meta["sha256_goc"][0] != spec.expected_raw_sha256:
                problems.append(
                    f"front-matter sha256_goc {meta['sha256_goc'][0]!r} does not match "
                    f"expected_raw_sha256 {spec.expected_raw_sha256!r}"
                )

    if problems:
        raise VerificationError(f"{spec.doc_id} ({md_path}): " + "; ".join(problems))

    return meta, body.splitlines()


def _validate_structure_and_annotations(
    spec: SourceSpec, md_text: str, body_lines: list[str], md_path: Path
) -> dict[str, Any]:
    problems: list[str] = []

    if MARK_OPEN in md_text or MARK_CLOSE in md_text:
        problems.append(f"leftover footnote marker ({MARK_OPEN}/{MARK_CLOSE}) found in clean markdown")

    body_joined = "\n".join(body_lines)
    if "CÔNG BÁO/Số" in body_joined:
        problems.append("leftover page furniture ('CÔNG BÁO/Số') found in body")

    allowed_gaps = {
        (g["dieu"], g["khoan"], g["from"], g["to"]) for g in spec.allow_diem_gaps
    }

    chapters = 0
    articles = 0
    last_dieu_num = 0
    current_dieu = ""
    seen_dieu_suffixes: set[str] = set()
    last_khoan_num = 0
    current_khoan = ""
    seen_khoan_suffixes: set[str] = set()
    last_diem = ""
    parsed_annotations: list[dict[str, str]] = []

    for idx, line in enumerate(body_lines):
        stripped = line.strip()
        if not stripped:
            continue

        if stripped.isdigit():
            problems.append(f"body line {idx + 1}: leftover standalone page number furniture {stripped!r}")
            continue
        if stripped.startswith(("Phụ lục số", "Nơi nhận")):
            problems.append(f"body line {idx + 1}: leftover tail/page furniture {stripped[:40]!r}")
        if spec.tail_marker and stripped.startswith(spec.tail_marker):
            problems.append(
                f"body line {idx + 1}: tail_marker {spec.tail_marker!r} leaked into clean markdown"
            )

        if line.startswith("@@"):
            if not line.startswith("@@ "):
                problems.append(f"body line {idx + 1}: malformed @@ annotation missing space: {line[:50]!r}")
                continue
            parts = line[3:].split(" | ", 4)
            if len(parts) != 5:
                problems.append(
                    f"body line {idx + 1}: @@ annotation must have 5 pipe-separated fields, got {len(parts)}"
                )
                continue
            kind, so_hieu, hieu_luc, where, note_text = parts
            if kind not in VALID_ANNOTATION_KINDS:
                problems.append(
                    f"body line {idx + 1}: invalid @@ annotation kind {kind!r} "
                    f"(expected one of {sorted(VALID_ANNOTATION_KINDS)})"
                )
            if not so_hieu.strip():
                problems.append(f"body line {idx + 1}: empty so_hieu in @@ annotation")
            if hieu_luc:
                _validate_iso_date(hieu_luc, f"body line {idx + 1} @@ hieu_luc", problems)
            if not note_text.strip():
                problems.append(f"body line {idx + 1}: empty footnote text in @@ annotation")
            parsed_annotations.append(
                {
                    "kind": kind,
                    "so_hieu": so_hieu,
                    "hieu_luc": hieu_luc,
                    "where": where,
                    "text": note_text,
                }
            )
            continue

        if "(được bãi bỏ)" in stripped:
            # Must be immediately followed by an @@ bãi bỏ annotation line.
            j = idx + 1
            found_bai_bo = False
            while j < len(body_lines) and body_lines[j].startswith("@@ "):
                if body_lines[j].startswith("@@ bãi bỏ | "):
                    found_bai_bo = True
                    break
                j += 1
            if not found_bai_bo:
                problems.append(
                    f"body line {idx + 1}: repealed line {stripped[:50]!r} is not followed by '@@ bãi bỏ'"
                )

        if RE_CHUONG.match(line):
            chapters += 1
            continue
        if RE_MUC.match(line):
            continue

        if m := RE_DIEU.match(line):
            articles += 1
            num, suffix = int(m.group(1)), m.group(2)
            if not suffix:
                if num != last_dieu_num + 1:
                    problems.append(f"Điều nhảy số: {last_dieu_num} -> {num}")
                last_dieu_num = num
                seen_dieu_suffixes = set()
            else:
                if num != last_dieu_num:
                    problems.append(f"Điều bổ sung sai vị trí: Điều {num}{suffix} sau Điều {last_dieu_num}")
                elif suffix in seen_dieu_suffixes:
                    problems.append(f"Điều bổ sung bị trùng: Điều {num}{suffix}")
                seen_dieu_suffixes.add(suffix)
            current_dieu = f"{num}{suffix}"
            last_khoan_num = 0
            current_khoan = ""
            seen_khoan_suffixes = set()
            last_diem = ""
            continue

        if m := RE_KHOAN.match(line):
            if not current_dieu:
                problems.append(f"body line {idx + 1}: khoản {m.group(0)!r} appears before any Điều")
            num, suffix = int(m.group(1)), m.group(2)
            if not suffix:
                if num != last_khoan_num + 1:
                    problems.append(f"Điều {current_dieu}: khoản nhảy số {last_khoan_num} -> {num}")
                last_khoan_num = num
                seen_khoan_suffixes = set()
            else:
                if num != last_khoan_num:
                    problems.append(
                        f"Điều {current_dieu}: khoản bổ sung sai vị trí {num}{suffix} sau khoản {last_khoan_num}"
                    )
                elif suffix in seen_khoan_suffixes:
                    problems.append(f"Điều {current_dieu}: khoản bổ sung bị trùng {num}{suffix}")
                seen_khoan_suffixes.add(suffix)
            current_khoan = f"{num}{suffix}"
            last_diem = ""
            continue

        if m := RE_DIEM.match(line):
            if not current_dieu:
                problems.append(f"body line {idx + 1}: điểm {m.group(1)}) appears before any Điều")
            letter = m.group(1)
            if letter not in VN_DIEM_LETTERS:
                problems.append(
                    f"Điều {current_dieu} khoản {current_khoan}: điểm không hợp lệ {letter})"
                )
            elif not last_diem:
                if letter != "a" and (current_dieu, current_khoan, "", letter) not in allowed_gaps:
                    problems.append(
                        f"Điều {current_dieu} khoản {current_khoan}: điểm bắt đầu bằng {letter})"
                    )
            else:
                expected_idx = VN_DIEM_LETTERS.index(last_diem) + 1
                actual_idx = VN_DIEM_LETTERS.index(letter)
                if actual_idx != expected_idx:
                    if (current_dieu, current_khoan, last_diem, letter) not in allowed_gaps:
                        problems.append(
                            f"Điều {current_dieu} khoản {current_khoan}: điểm nhảy {last_diem}) -> {letter})"
                        )
            last_diem = letter

    if articles == 0:
        problems.append("no Điều articles found in document")

    if spec.expect_chapters is not None and chapters != spec.expect_chapters:
        problems.append(f"expected {spec.expect_chapters} chapters, found {chapters}")
    if spec.expect_articles is not None and articles != spec.expect_articles:
        problems.append(f"expected {spec.expect_articles} articles, found {articles}")

    note_count = len(parsed_annotations)
    expected_notes = spec.expect_amendment_notes
    if isinstance(expected_notes, bool):
        if expected_notes and note_count == 0:
            problems.append("expected amendment notes, found 0")
        if not expected_notes and note_count != 0:
            problems.append(f"expected no amendment notes, found {note_count}")
    elif _is_strict_int(expected_notes):
        if note_count != expected_notes:
            problems.append(f"expected {expected_notes} amendment notes, found {note_count}")
    elif isinstance(expected_notes, tuple):
        found_refs = {a["so_hieu"] for a in parsed_annotations}
        missing_refs = sorted(set(expected_notes) - found_refs)
        if missing_refs:
            problems.append(f"missing expected amending document notes: {missing_refs}")

    try:
        chunks = chunk_legal(spec.doc_id, md_text)
    except Exception as exc:
        problems.append(f"chunk_legal failed: {exc}")
        chunks = []

    if not chunks:
        problems.append("chunk_legal produced 0 chunks")
    else:
        keys = [(c.doc_id, c.dieu, c.khoan, c.diem, c.part) for c in chunks]
        if len(keys) != len(set(keys)):
            problems.append("chunk_legal produced duplicate chunk keys")
        attached_texts = {n.text for c in chunks for n in c.amended_by}
        expected_texts = {a["text"] for a in parsed_annotations}
        orphaned = expected_texts - attached_texts
        if orphaned:
            problems.append(f"{len(orphaned)} @@ annotation(s) did not attach to any chunk")

    if problems:
        raise VerificationError(f"{spec.doc_id} ({md_path}): " + "; ".join(problems))

    return {
        "chapters": chapters,
        "articles": articles,
        "amendment_notes": note_count,
        "chunk_count": len(chunks),
        "parsed_annotations": parsed_annotations,
    }


def _first_diff_context(left: str, right: str) -> str:
    limit = min(len(left), len(right))
    pos = next((i for i in range(limit) if left[i] != right[i]), limit)
    lo = max(0, pos - 20)
    hi = pos + 20
    return (
        f"offset {pos} (md_len={len(left)}, pdf_len={len(right)}; "
        f"md={left[lo:hi]!r} vs pdf={right[lo:hi]!r})"
    )


def _verify_pdf_invariants(
    spec: SourceSpec,
    root: Path,
    meta: dict[str, list[str]],
    body_lines: list[str],
    parsed_annotations: list[dict[str, str]],
    read_lines_fn: Callable[[Path], list[Any]],
    split_fn: Callable[[list[Any], Any], tuple[list[Any], list[Any]]],
    collect_fn: Callable[[list[Any]], dict[str, str]],
    build_paragraphs_fn: Callable[[list[Any]], list[Any]],
    parse_footnote_fn: Callable[[str], dict[str, str]],
) -> dict[str, Any]:
    if not spec.raw_pdf:
        raise VerificationError(f"{spec.doc_id}: raw_pdf is not configured in sources.json")
    if not spec.expected_raw_sha256:
        raise VerificationError(f"{spec.doc_id}: expected_raw_sha256 is not configured in sources.json")

    raw_pdf_path = _resolve_path(root, spec.raw_pdf)
    if not raw_pdf_path.is_file():
        raise VerificationError(f"{spec.doc_id}: raw PDF file not found at {raw_pdf_path}")

    actual_sha = _sha256_file(raw_pdf_path)
    if actual_sha != spec.expected_raw_sha256:
        raise VerificationError(
            f"{spec.doc_id} ({raw_pdf_path}): raw PDF SHA-256 mismatch: "
            f"actual={actual_sha}, expected={spec.expected_raw_sha256}"
        )
    if actual_sha != meta["sha256_goc"][0]:
        raise VerificationError(
            f"{spec.doc_id} ({raw_pdf_path}): raw PDF SHA-256 {actual_sha} does not match "
            f"front-matter sha256_goc {meta['sha256_goc'][0]}"
        )

    lines = read_lines_fn(raw_pdf_path)
    body, notes_lines = split_fn(lines, spec)
    kept, dropped_tail = cut_body_by_marker(body, spec.tail_marker, spec.doc_id)

    if dropped_tail:
        cut_page = dropped_tail[0].page
        scoped_notes = [ln for ln in notes_lines if ln.page < cut_page]
    else:
        scoped_notes = notes_lines

    try:
        notes = collect_fn(scoped_notes)
    except SystemExit as exc:
        raise VerificationError(f"{spec.doc_id} ({raw_pdf_path}): footnote collection failed: {exc}") from exc

    # Invariant 1: Whitespace-stripped character identity between PDF body and clean markdown body.
    kept_chars = _nospace(RE_MARK.sub("", "".join(ln.text for ln in kept)))
    md_body_lines = [ln for ln in body_lines if ln and not ln.startswith("@@ ")]
    md_body_chars = _nospace("".join(md_body_lines))
    if md_body_chars != kept_chars:
        diff_info = _first_diff_context(md_body_chars, kept_chars)
        raise VerificationError(
            f"{spec.doc_id} ({raw_pdf_path.name}): whitespace-stripped character identity mismatch "
            f"at {diff_info}"
        )

    # Invariant 2: Footnote integrity (every PDF body mark resolves to a verbatim @@ note).
    used_marks: list[str] = []
    for ln in kept:
        for mk in ln.marks:
            for num in re.split(r"[,\s]+", mk.strip(",")):
                if num:
                    used_marks.append(num)

    missing_defs = [num for num in used_marks if num not in notes]
    if missing_defs:
        raise VerificationError(
            f"{spec.doc_id} ({raw_pdf_path.name}): footnote mark(s) missing definition in PDF: "
            f"{missing_defs}"
        )

    ann_nospace_all = _nospace("".join(ln for ln in body_lines if ln.startswith("@@ ")))
    missing_verbatim = [num for num in used_marks if _nospace(notes[num]) not in ann_nospace_all]
    if missing_verbatim:
        raise VerificationError(
            f"{spec.doc_id} ({raw_pdf_path.name}): footnote text mismatch or dropped in @@ lines "
            f"for mark(s): {missing_verbatim}"
        )

    expected_counts = Counter(_nospace(notes[num]) for num in used_marks)
    actual_counts = Counter(_nospace(a["text"]) for a in parsed_annotations)
    if expected_counts != actual_counts:
        raise VerificationError(
            f"{spec.doc_id} ({raw_pdf_path.name}): footnote count/content mismatch "
            f"(pdf_marks={len(used_marks)}, md_annotations={len(parsed_annotations)})"
        )

    # Invariant 3: Exact ordered PDF-to-Markdown paragraph hierarchy and per-address @@ records.
    if not kept:
        raise VerificationError(f"{spec.doc_id} ({raw_pdf_path.name}): extracted PDF body is empty")

    paras = build_paragraphs_fn(kept)
    expected_lines: list[str] = []
    for para in paras:
        if para.text:
            expected_lines.append(para.text)
        for mk in para.marks:
            for num in re.split(r"[,\s]+", mk.strip(",")):
                if not num:
                    continue
                if num not in notes:
                    raise VerificationError(
                        f"{spec.doc_id} ({raw_pdf_path.name}): footnote mark(s) missing definition in PDF: "
                        f"[{num!r}]"
                    )
                info = parse_footnote_fn(notes[num])
                expected_lines.append(
                    f"@@ {info['kind']} | {info['so_hieu']} | {info['hieu_luc']} | "
                    f"{info['where']} | {notes[num]}"
                )

    actual_lines = [ln for ln in body_lines if ln]
    if actual_lines != expected_lines:
        limit = min(len(actual_lines), len(expected_lines))
        diff_idx = next(
            (i for i in range(limit) if actual_lines[i] != expected_lines[i]),
            limit,
        )
        expected_line = expected_lines[diff_idx] if diff_idx < len(expected_lines) else "<EOF>"
        actual_line = actual_lines[diff_idx] if diff_idx < len(actual_lines) else "<EOF>"
        raise VerificationError(
            f"{spec.doc_id} ({raw_pdf_path.name}): ordered PDF-to-Markdown hierarchy/annotation "
            f"mismatch at line {diff_idx + 1} (index {diff_idx}; "
            f"expected_lines={len(expected_lines)}, actual_lines={len(actual_lines)}): "
            f"expected={expected_line!r}, actual={actual_line!r}"
        )

    return {
        "raw_sha256": actual_sha,
        "pdf_chars": len(kept_chars),
        "pdf_footnotes": len(used_marks),
    }


def verify_sources(
    root: Path,
    sources_path: Path | None = None,
    verify_pdf: bool = True,
) -> dict[str, Any]:
    """Verify every declarative legal source in `sources.json`."""
    resolved_root = Path(root).resolve()
    resolved_sources = (
        Path(sources_path).resolve()
        if sources_path is not None
        else resolved_root / "pipeline" / "sources.json"
    )
    registry = load_sources(resolved_sources)

    pdf_helpers = _load_pdf_helpers(resolved_root) if verify_pdf else None
    doc_reports: list[dict[str, Any]] = []

    for spec in registry.sources:
        md_path = _resolve_path(resolved_root, spec.clean_md)
        if not md_path.is_file():
            raise VerificationError(f"{spec.doc_id}: clean_md file not found at {md_path}")

        md_bytes = md_path.read_bytes()
        md_text = md_bytes.decode("utf-8")
        md_sha = hashlib.sha256(md_bytes).hexdigest()

        meta, body_lines = _parse_front_matter(spec, md_text, md_path)
        struct = _validate_structure_and_annotations(spec, md_text, body_lines, md_path)

        pdf_chars: int | None = None
        pdf_footnotes: int | None = None
        raw_sha = meta["sha256_goc"][0]

        if pdf_helpers is not None:
            (
                read_lines_fn,
                split_fn,
                collect_fn,
                build_paragraphs_fn,
                parse_footnote_fn,
            ) = pdf_helpers
            pdf_info = _verify_pdf_invariants(
                spec=spec,
                root=resolved_root,
                meta=meta,
                body_lines=body_lines,
                parsed_annotations=struct["parsed_annotations"],
                read_lines_fn=read_lines_fn,
                split_fn=split_fn,
                collect_fn=collect_fn,
                build_paragraphs_fn=build_paragraphs_fn,
                parse_footnote_fn=parse_footnote_fn,
            )
            raw_sha = pdf_info["raw_sha256"]
            pdf_chars = pdf_info["pdf_chars"]
            pdf_footnotes = pdf_info["pdf_footnotes"]

        doc_reports.append(
            {
                "doc_id": spec.doc_id,
                "so_hieu": spec.so_hieu,
                "loai": spec.loai,
                "clean_md": spec.clean_md,
                "clean_md_path": str(md_path),
                "clean_md_sha256": md_sha,
                "raw_pdf": spec.raw_pdf,
                "raw_sha256": raw_sha,
                "chapters": struct["chapters"],
                "articles": struct["articles"],
                "amendment_notes": struct["amendment_notes"],
                "chunk_count": struct["chunk_count"],
                "pdf_verified": verify_pdf,
                "pdf_chars": pdf_chars,
                "pdf_footnotes": pdf_footnotes,
            }
        )

    return {
        "schema_version": registry.schema_version,
        "parser_version": registry.parser_version,
        "verified_pdf": verify_pdf,
        "sources_path": str(resolved_sources),
        "source_count": len(doc_reports),
        "documents": doc_reports,
    }
