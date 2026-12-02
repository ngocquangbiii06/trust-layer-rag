"""Tests for declarative legal ingestion verification and immutable snapshots."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import threading
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
LEGAL_DIR = ROOT / "data" / "legal"
RAW_DIR = LEGAL_DIR / "raw"
FROZEN_CONFIG = ROOT / "eval" / "frozen_config.json"

_CAN_VERIFY_REAL_PDF = (
    importlib.util.find_spec("pdfminer") is not None
    and (RAW_DIR / "L91_91-2025-QH15.pdf").is_file()
    and (RAW_DIR / "V76_76-vbhn-nhnn.pdf").is_file()
    and (ROOT / "scripts" / "pdf_lines.py").is_file()
    and (ROOT / "scripts" / "ingest_legal.py").is_file()
)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "pipeline", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def _write_md(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def _synthetic_md(
    *,
    doc_id: str = "C99",
    so_hieu: str = "99/2026/TT-NHNN",
    loai: str = "thong_tu",
    sha256_goc: str = "a" * 64,
    body: str,
) -> str:
    return (
        "---\n"
        f"doc_id: {doc_id}\n"
        f"so_hieu: {so_hieu}\n"
        "ten: Thông tư thử nghiệm kiểm thử pipeline\n"
        f"loai: {loai}\n"
        "ngay_hieu_luc: 2026-07-01\n"
        "nguon_url: https://example.gov.vn/99-2026.pdf\n"
        "ngay_tai: 2026-10-04\n"
        f"sha256_goc: {sha256_goc}\n"
        "---\n"
        f"{body.strip()}\n"
    )


def _write_sources(path: Path, sources: list[dict]) -> Path:
    payload = {
        "schema_version": 1,
        "parser_version": "legal-ingest-v1",
        "sources": sources,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return path


def test_importing_pipeline_does_not_require_pdfminer():
    code = (
        "import importlib.abc, sys\n"
        "class BlockPdfminer(importlib.abc.MetaPathFinder):\n"
        "    def find_spec(self, fullname, path, target=None):\n"
        "        if fullname == 'pdfminer' or fullname.startswith('pdfminer.'):\n"
        "            raise ModuleNotFoundError('pdfminer blocked for test')\n"
        "        return None\n"
        "sys.meta_path.insert(0, BlockPdfminer())\n"
        "import pipeline, pipeline.ingest, pipeline.snapshot, pipeline.__main__\n"
        "assert 'pdfminer' not in sys.modules\n"
        "print('ok')\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "ok"


def test_sources_json_registry_schema_and_hashes():
    from pipeline.ingest import load_sources

    sources_path = ROOT / "pipeline" / "sources.json"
    raw = json.loads(sources_path.read_text(encoding="utf-8"))
    assert raw["schema_version"] == 1
    assert raw["parser_version"] == "legal-ingest-v1"

    registry = load_sources(sources_path)
    by_id = {s.doc_id: s for s in registry.sources}
    assert set(by_id) == {"L91", "V76"}

    l91 = by_id["L91"]
    assert l91.so_hieu == "91/2025/QH15"
    assert l91.raw_pdf == "data/legal/raw/L91_91-2025-QH15.pdf"
    assert l91.clean_md == "data/legal/L91_bao-ve-du-lieu-ca-nhan.md"
    assert l91.expected_raw_sha256 == "226dd6da66a6eea348e04db0f8c496d884021b730298991c6f6683720a0dfa2e"
    assert l91.top_cut == 780.0
    assert l91.tail_marker == "Luật này được Quốc hội"
    assert l91.expect_chapters == 5
    assert l91.expect_articles == 39

    v76 = by_id["V76"]
    assert v76.so_hieu == "76/VBHN-NHNN"
    assert v76.raw_pdf == "data/legal/raw/V76_76-vbhn-nhnn.pdf"
    assert v76.clean_md == "data/legal/V76_trung-gian-thanh-toan.md"
    assert v76.expected_raw_sha256 == "0cf5991e9871e876313b719dfa75eb7d1bbfe496ea956849722a7ee79b51b4b6"
    assert v76.top_cut == 800.0
    assert v76.tail_marker == "Phụ lục số"
    assert v76.expect_chapters == 5
    assert v76.expect_articles == 54
    assert v76.allow_diem_gaps == ({"dieu": "37", "khoan": "1", "from": "g", "to": "i"},)


def test_cli_verify_real_corpus_md_only():
    proc = _run_cli("verify", "--md-only")
    assert proc.returncode == 0, proc.stderr
    report = json.loads(proc.stdout)
    assert report["verified_pdf"] is False
    assert report["source_count"] == 2
    docs = {d["doc_id"]: d for d in report["documents"]}
    assert docs["L91"]["chapters"] == 5 and docs["L91"]["articles"] == 39 and docs["L91"]["amendment_notes"] == 0
    assert docs["V76"]["chapters"] == 5 and docs["V76"]["articles"] == 54 and docs["V76"]["amendment_notes"] == 49
    assert docs["L91"]["chunk_count"] + docs["V76"]["chunk_count"] == 434


@pytest.mark.skipif(not _CAN_VERIFY_REAL_PDF, reason="requires raw legal PDFs and pdfminer.six")
def test_cli_verify_real_corpus_with_pdf():
    proc = _run_cli("verify")
    assert proc.returncode == 0, proc.stderr
    report = json.loads(proc.stdout)
    assert report["verified_pdf"] is True
    assert report["source_count"] == 2
    docs = {d["doc_id"]: d for d in report["documents"]}
    assert docs["L91"]["pdf_verified"] is True and docs["L91"]["pdf_footnotes"] == 0
    assert docs["V76"]["pdf_verified"] is True and docs["V76"]["pdf_footnotes"] == 49


@pytest.mark.skipif(not _CAN_VERIFY_REAL_PDF, reason="requires raw legal PDFs and pdfminer.six")
def test_mutating_one_char_fails_real_pdf_character_identity(tmp_path: Path):
    from pipeline.ingest import VerificationError, verify_sources

    copied_md = tmp_path / "L91_bao-ve-du-lieu-ca-nhan.md"
    original = (LEGAL_DIR / "L91_bao-ve-du-lieu-ca-nhan.md").read_text(encoding="utf-8")
    mutated = original.replace("Luật này quy định", "Luật này qui định", 1)
    assert mutated != original
    _write_md(copied_md, mutated)

    sources_path = _write_sources(
        tmp_path / "sources.json",
        [
            {
                "doc_id": "L91",
                "so_hieu": "91/2025/QH15",
                "loai": "luat",
                "slug": "bao-ve-du-lieu-ca-nhan",
                "raw_pdf": str(RAW_DIR / "L91_91-2025-QH15.pdf"),
                "clean_md": copied_md.name,
                "expected_raw_sha256": "226dd6da66a6eea348e04db0f8c496d884021b730298991c6f6683720a0dfa2e",
                "top_cut": 780.0,
                "tail_marker": "Luật này được Quốc hội",
                "expect_chapters": 5,
                "expect_articles": 39,
                "expect_amendment_notes": 0,
                "allow_diem_gaps": [],
            }
        ],
    )

    with pytest.raises(VerificationError, match="character identity"):
        verify_sources(tmp_path, sources_path=sources_path, verify_pdf=True)

    proc = _run_cli("verify", "--root", str(tmp_path), "--sources", str(sources_path))
    assert proc.returncode == 1
    assert "character identity" in proc.stderr.lower()


@pytest.mark.skipif(not _CAN_VERIFY_REAL_PDF, reason="requires raw legal PDFs and pdfminer.six")
def test_dropping_or_corrupting_footnote_fails_real_pdf_check(tmp_path: Path):
    from pipeline.ingest import VerificationError, verify_sources

    original = (LEGAL_DIR / "V76_trung-gian-thanh-toan.md").read_text(encoding="utf-8")
    target_note = next(ln for ln in original.splitlines() if ln.startswith("@@ sửa đổi | 22/2026/TT-NHNN"))

    # Case 1: Drop one @@ footnote line
    dropped_md = tmp_path / "V76_dropped.md"
    _write_md(dropped_md, original.replace(target_note + "\n", "", 1))
    sources_dropped = _write_sources(
        tmp_path / "sources_dropped.json",
        [
            {
                "doc_id": "V76",
                "so_hieu": "76/VBHN-NHNN",
                "loai": "van_ban_hop_nhat",
                "slug": "trung-gian-thanh-toan",
                "raw_pdf": str(RAW_DIR / "V76_76-vbhn-nhnn.pdf"),
                "clean_md": dropped_md.name,
                "expected_raw_sha256": "0cf5991e9871e876313b719dfa75eb7d1bbfe496ea956849722a7ee79b51b4b6",
                "top_cut": 800.0,
                "tail_marker": "Phụ lục số",
                "expect_chapters": 5,
                "expect_articles": 54,
                "expect_amendment_notes": None,
                "allow_diem_gaps": [{"dieu": "37", "khoan": "1", "from": "g", "to": "i"}],
            }
        ],
    )
    with pytest.raises(VerificationError, match="footnote"):
        verify_sources(tmp_path, sources_path=sources_dropped, verify_pdf=True)

    # Case 2: Corrupt 1 char inside @@ footnote text (preserving total count = 49)
    corrupted_note = target_note.replace("19/5/2026", "19/6/2026", 1)
    assert corrupted_note != target_note
    corrupted_md = tmp_path / "V76_corrupted.md"
    _write_md(corrupted_md, original.replace(target_note, corrupted_note, 1))
    sources_corrupted = _write_sources(
        tmp_path / "sources_corrupted.json",
        [
            {
                "doc_id": "V76",
                "so_hieu": "76/VBHN-NHNN",
                "loai": "van_ban_hop_nhat",
                "slug": "trung-gian-thanh-toan",
                "raw_pdf": str(RAW_DIR / "V76_76-vbhn-nhnn.pdf"),
                "clean_md": corrupted_md.name,
                "expected_raw_sha256": "0cf5991e9871e876313b719dfa75eb7d1bbfe496ea956849722a7ee79b51b4b6",
                "top_cut": 800.0,
                "tail_marker": "Phụ lục số",
                "expect_chapters": 5,
                "expect_articles": 54,
                "expect_amendment_notes": 49,
                "allow_diem_gaps": [{"dieu": "37", "khoan": "1", "from": "g", "to": "i"}],
            }
        ],
    )
    with pytest.raises(VerificationError, match="footnote"):
        verify_sources(tmp_path, sources_path=sources_corrupted, verify_pdf=True)


@dataclass
class _FakeLine:
    page: int
    y: float
    x0: float
    size: float
    text: str
    lead_marker: str = ""
    marks: list[str] = field(default_factory=list)


@dataclass
class _FakePara:
    text: str
    marks: list[str] = field(default_factory=list)
    kind: str = "text"
    page: int = 0


def _fake_tidy(s: str) -> str:
    s = unicodedata.normalize("NFC", s)
    s = re.sub(r"\s+", " ", s).strip()
    return re.sub(r"\s+([,;.:])", r"\1", s)


def _fake_split(lines, spec):
    body = [
        ln
        for ln in lines
        if not (ln.y > spec.top_cut or ln.text.isdigit())
        and ln.size >= 13.0
        and not ln.lead_marker
    ]
    notes = [
        ln
        for ln in lines
        if not (ln.y > spec.top_cut or ln.text.isdigit())
        and not (ln.size >= 13.0 and not ln.lead_marker)
    ]
    return body, notes


def _fake_collect(notes):
    return {ln.lead_marker: _fake_tidy(ln.text) for ln in notes if ln.lead_marker}


def _fake_build_paragraphs(body):
    from pipeline import ingest

    margin = min(ln.x0 for ln in body)
    paras: list[_FakePara] = []
    for ln in body:
        clean = _fake_tidy(ingest.RE_MARK.sub("", ln.text))
        if ingest.RE_CHUONG.match(clean):
            kind = "chuong"
        elif ingest.RE_MUC.match(clean):
            kind = "muc"
        elif ingest.RE_DIEU.match(clean):
            kind = "dieu"
        elif ingest.RE_KHOAN.match(clean):
            kind = "khoan"
        elif ingest.RE_DIEM.match(clean):
            kind = "diem"
        else:
            kind = "text"
        marks = list(ln.marks)
        indented = ln.x0 - margin > 15
        centered_title = bool(paras) and paras[-1].kind in ("chuong", "muc")
        if kind == "text" and paras and (centered_title or not indented):
            paras[-1].text += " " + ln.text
            paras[-1].marks += marks
        else:
            paras.append(_FakePara(ln.text, marks, kind, ln.page))
    for p in paras:
        p.text = _fake_tidy(ingest.RE_MARK.sub("", p.text))
    return paras


def _fake_parse_footnote(text: str) -> dict[str, str]:
    m = re.match(
        r"^(Điều|Khoản|Điểm) này được (sửa đổi|bổ sung|bãi bỏ) theo quy định tại (.+?) của "
        r"Thông tư số",
        text,
    )
    kind = m[2] if m else "ghi chú"
    where = m[3] if m else ""
    num = re.search(r"Thông tư số\s+(\d+/\d{4}/TT-\s*NHNN)", text)
    eff = re.search(r"có hiệu lực kể từ ngày (\d{1,2})/(\d{1,2})/(\d{4})", text)
    return {
        "kind": kind,
        "so_hieu": re.sub(r"\s+", "", num[1]) if num else "",
        "hieu_luc": f"{int(eff[3]):04d}-{int(eff[2]):02d}-{int(eff[1]):02d}" if eff else "",
        "where": where,
    }


def _mock_pdf_helpers(fake_lines: list[_FakeLine]):
    return (
        lambda _p: fake_lines,
        _fake_split,
        _fake_collect,
        _fake_build_paragraphs,
        _fake_parse_footnote,
    )


def test_pdf_invariants_with_mock_line_reader(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    from pipeline import ingest

    fake_pdf = tmp_path / "raw" / "C99.pdf"
    fake_pdf.parent.mkdir(parents=True, exist_ok=True)
    fake_pdf.write_bytes(b"%PDF-1.4 synthetic")
    pdf_sha = _sha256_bytes(fake_pdf.read_bytes())

    note_text = "Khoản này được sửa đổi theo quy định tại Điều 1 của Thông tư số 12/2026/TT-NHNN, có hiệu lực kể từ ngày 01/07/2026."
    clean_body = (
        "Chương I QUY ĐỊNH CHUNG\n"
        "Điều 1. Phạm vi\n"
        "1. Thông tư này áp dụng cho tổ chức cung ứng dịch vụ.\n"
        f"@@ sửa đổi | 12/2026/TT-NHNN | 2026-07-01 | Điều 1 | {note_text}"
    )
    md_path = _write_md(tmp_path / "C99_test.md", _synthetic_md(sha256_goc=pdf_sha, body=clean_body))
    sources_path = _write_sources(
        tmp_path / "sources.json",
        [
            {
                "doc_id": "C99",
                "so_hieu": "99/2026/TT-NHNN",
                "loai": "thong_tu",
                "slug": "test",
                "raw_pdf": "raw/C99.pdf",
                "clean_md": md_path.name,
                "expected_raw_sha256": pdf_sha,
                "top_cut": 780.0,
                "tail_marker": "Phụ lục số",
                "expect_chapters": 1,
                "expect_articles": 1,
                "expect_amendment_notes": 1,
                "allow_diem_gaps": [],
            }
        ],
    )

    fake_lines = [
        _FakeLine(1, 820.0, 50.0, 10.0, "TIÊU ĐỀ TRANG"),
        _FakeLine(1, 700.0, 50.0, 14.0, "Chương I QUY ĐỊNH CHUNG"),
        _FakeLine(1, 680.0, 50.0, 14.0, "Điều 1. Phạm vi"),
        _FakeLine(1, 660.0, 50.0, 14.0, "1. Thông tư này áp dụng cho tổ chức cung ứng dịch vụ.⟦1⟧", marks=["1"]),
        _FakeLine(1, 100.0, 50.0, 12.0, note_text, lead_marker="1"),
        _FakeLine(2, 700.0, 50.0, 14.0, "Phụ lục số 01"),
    ]

    monkeypatch.setattr(
        ingest,
        "_load_pdf_helpers",
        lambda _root: _mock_pdf_helpers(fake_lines),
    )

    report = ingest.verify_sources(tmp_path, sources_path=sources_path, verify_pdf=True)
    assert report["documents"][0]["pdf_verified"] is True
    assert report["documents"][0]["pdf_footnotes"] == 1

    # Mutate 1 char in body -> must fail character identity
    _write_md(md_path, _synthetic_md(sha256_goc=pdf_sha, body=clean_body.replace("dịch vụ.", "dịch vu.")))
    with pytest.raises(ingest.VerificationError, match="character identity"):
        ingest.verify_sources(tmp_path, sources_path=sources_path, verify_pdf=True)

    # Restore body, mutate 1 char in footnote -> must fail footnote check
    _write_md(md_path, _synthetic_md(sha256_goc=pdf_sha, body=clean_body.replace("01/07/2026", "02/07/2026")))
    with pytest.raises(ingest.VerificationError, match="footnote"):
        ingest.verify_sources(tmp_path, sources_path=sources_path, verify_pdf=True)


def test_flattened_muc_heading_fails_pdf_verification(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    from pipeline import ingest

    fake_pdf = tmp_path / "raw" / "C99.pdf"
    fake_pdf.parent.mkdir(parents=True, exist_ok=True)
    fake_pdf.write_bytes(b"%PDF-1.4 muc test")
    pdf_sha = _sha256_bytes(fake_pdf.read_bytes())

    clean_body = (
        "Chương I QUY ĐỊNH CHUNG\n"
        "Mục 1 NGUYÊN TẮC ÁP DỤNG\n"
        "Điều 1. Phạm vi\n"
        "1. Thông tư này áp dụng cho tổ chức cung ứng dịch vụ."
    )
    md_path = _write_md(tmp_path / "C99_muc.md", _synthetic_md(sha256_goc=pdf_sha, body=clean_body))
    sources_path = _write_sources(
        tmp_path / "sources_muc.json",
        [
            {
                "doc_id": "C99",
                "so_hieu": "99/2026/TT-NHNN",
                "loai": "thong_tu",
                "slug": "muc",
                "raw_pdf": "raw/C99.pdf",
                "clean_md": md_path.name,
                "expected_raw_sha256": pdf_sha,
                "top_cut": 780.0,
                "tail_marker": "Phụ lục số",
                "expect_chapters": 1,
                "expect_articles": 1,
                "expect_amendment_notes": 0,
                "allow_diem_gaps": [],
            }
        ],
    )

    fake_lines = [
        _FakeLine(1, 700.0, 50.0, 14.0, "Chương I"),
        _FakeLine(1, 685.0, 50.0, 14.0, "QUY ĐỊNH CHUNG"),
        _FakeLine(1, 670.0, 50.0, 14.0, "Mục 1"),
        _FakeLine(1, 655.0, 50.0, 14.0, "NGUYÊN TẮC ÁP DỤNG"),
        _FakeLine(1, 640.0, 50.0, 14.0, "Điều 1. Phạm vi"),
        _FakeLine(1, 625.0, 50.0, 14.0, "1. Thông tư này áp dụng cho tổ chức cung ứng dịch vụ."),
        _FakeLine(2, 700.0, 50.0, 14.0, "Phụ lục số 01"),
    ]
    monkeypatch.setattr(ingest, "_load_pdf_helpers", lambda _root: _mock_pdf_helpers(fake_lines))

    # Clean markdown matches ordered PDF hierarchy
    report = ingest.verify_sources(tmp_path, sources_path=sources_path, verify_pdf=True)
    assert report["documents"][0]["pdf_verified"] is True

    # Flatten Mục heading into its Chương line (body chars & chapter/article counts remain identical)
    flattened_body = (
        "Chương I QUY ĐỊNH CHUNG Mục 1 NGUYÊN TẮC ÁP DỤNG\n"
        "Điều 1. Phạm vi\n"
        "1. Thông tư này áp dụng cho tổ chức cung ứng dịch vụ."
    )
    _write_md(md_path, _synthetic_md(sha256_goc=pdf_sha, body=flattened_body))

    with pytest.raises(ingest.VerificationError, match=r"line 1") as exc_info:
        ingest.verify_sources(tmp_path, sources_path=sources_path, verify_pdf=True)
    msg = str(exc_info.value)
    assert "Chương I QUY ĐỊNH CHUNG" in msg
    assert "Chương I QUY ĐỊNH CHUNG Mục 1 NGUYÊN TẮC ÁP DỤNG" in msg


def test_moved_or_altered_annotation_metadata_fails_pdf_verification(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from pipeline import ingest

    fake_pdf = tmp_path / "raw" / "C99.pdf"
    fake_pdf.parent.mkdir(parents=True, exist_ok=True)
    fake_pdf.write_bytes(b"%PDF-1.4 annotation order test")
    pdf_sha = _sha256_bytes(fake_pdf.read_bytes())

    note_text = (
        "Khoản này được sửa đổi theo quy định tại Điều 1 của Thông tư số 12/2026/TT-NHNN, "
        "có hiệu lực kể từ ngày 01/07/2026."
    )
    clean_ann = f"@@ sửa đổi | 12/2026/TT-NHNN | 2026-07-01 | Điều 1 | {note_text}"
    clean_body = (
        "Chương I QUY ĐỊNH CHUNG\n"
        "Điều 1. Phạm vi\n"
        "1. Khoản một được sửa đổi.\n"
        f"{clean_ann}\n"
        "2. Khoản hai giữ nguyên."
    )
    md_path = _write_md(tmp_path / "C99_ann.md", _synthetic_md(sha256_goc=pdf_sha, body=clean_body))
    sources_path = _write_sources(
        tmp_path / "sources_ann.json",
        [
            {
                "doc_id": "C99",
                "so_hieu": "99/2026/TT-NHNN",
                "loai": "thong_tu",
                "slug": "ann",
                "raw_pdf": "raw/C99.pdf",
                "clean_md": md_path.name,
                "expected_raw_sha256": pdf_sha,
                "top_cut": 780.0,
                "tail_marker": "Phụ lục số",
                "expect_chapters": 1,
                "expect_articles": 1,
                "expect_amendment_notes": 1,
                "allow_diem_gaps": [],
            }
        ],
    )

    fake_lines = [
        _FakeLine(1, 700.0, 50.0, 14.0, "Chương I QUY ĐỊNH CHUNG"),
        _FakeLine(1, 680.0, 50.0, 14.0, "Điều 1. Phạm vi"),
        _FakeLine(1, 660.0, 50.0, 14.0, "1. Khoản một được sửa đổi.⟦1⟧", marks=["1"]),
        _FakeLine(1, 640.0, 50.0, 14.0, "2. Khoản hai giữ nguyên."),
        _FakeLine(1, 100.0, 50.0, 12.0, note_text, lead_marker="1"),
        _FakeLine(2, 700.0, 50.0, 14.0, "Phụ lục số 01"),
    ]
    monkeypatch.setattr(ingest, "_load_pdf_helpers", lambda _root: _mock_pdf_helpers(fake_lines))

    # Baseline clean file passes
    report = ingest.verify_sources(tmp_path, sources_path=sources_path, verify_pdf=True)
    assert report["documents"][0]["pdf_verified"] is True

    # Case 1: Move @@ annotation from clause 1 to clause 2 (body chars and note counts match)
    moved_body = (
        "Chương I QUY ĐỊNH CHUNG\n"
        "Điều 1. Phạm vi\n"
        "1. Khoản một được sửa đổi.\n"
        "2. Khoản hai giữ nguyên.\n"
        f"{clean_ann}"
    )
    _write_md(md_path, _synthetic_md(sha256_goc=pdf_sha, body=moved_body))
    with pytest.raises(ingest.VerificationError, match=r"line 4") as exc_moved:
        ingest.verify_sources(tmp_path, sources_path=sources_path, verify_pdf=True)
    assert "2. Khoản hai giữ nguyên." in str(exc_moved.value)
    assert clean_ann in str(exc_moved.value)

    # Case 2: Alter so_hieu metadata while keeping verbatim footnote text and counts identical
    bad_so_hieu = clean_body.replace("| 12/2026/TT-NHNN |", "| 99/2026/TT-NHNN |", 1)
    _write_md(md_path, _synthetic_md(sha256_goc=pdf_sha, body=bad_so_hieu))
    with pytest.raises(ingest.VerificationError, match=r"line 4") as exc_so_hieu:
        ingest.verify_sources(tmp_path, sources_path=sources_path, verify_pdf=True)
    assert "12/2026/TT-NHNN" in str(exc_so_hieu.value)
    assert "99/2026/TT-NHNN" in str(exc_so_hieu.value)

    # Case 3: Alter hieu_luc metadata while keeping verbatim footnote text and counts identical
    bad_hieu_luc = clean_body.replace("| 2026-07-01 |", "| 2026-08-01 |", 1)
    _write_md(md_path, _synthetic_md(sha256_goc=pdf_sha, body=bad_hieu_luc))
    with pytest.raises(ingest.VerificationError, match=r"line 4") as exc_hieu_luc:
        ingest.verify_sources(tmp_path, sources_path=sources_path, verify_pdf=True)
    assert "2026-07-01" in str(exc_hieu_luc.value)
    assert "2026-08-01" in str(exc_hieu_luc.value)


@pytest.mark.parametrize(
    ("name", "body", "allow_gaps", "match"),
    [
        (
            "skipped_dieu",
            "Chương I CHUNG\nĐiều 1. A\nNội dung 1.\nĐiều 3. C\nNội dung 3.",
            [],
            "Điều",
        ),
        (
            "skipped_khoan",
            "Chương I CHUNG\nĐiều 1. A\n1. Khoản một.\n3. Khoản ba.",
            [],
            "khoản",
        ),
        (
            "undeclared_diem_gap",
            "Chương I CHUNG\nĐiều 1. A\n1. Gồm:\na) Điểm a;\nc) Điểm c.",
            [],
            "điểm",
        ),
        (
            "leftover_mark",
            "Chương I CHUNG\nĐiều 1. A\n1. Có dấu chú thích còn sót⟦1⟧.",
            [],
            "⟦",
        ),
        (
            "page_furniture_number",
            "Chương I CHUNG\n12\nĐiều 1. A\n1. Nội dung.",
            [],
            "furniture|page",
        ),
        (
            "bad_annotation_kind",
            "Chương I CHUNG\nĐiều 1. A\n1. Nội dung.\n@@ xóa bỏ | 12/2026/TT-NHNN | 2026-07-01 | Điều 1 | Chú thích.",
            [],
            "kind|@@",
        ),
        (
            "bad_annotation_date",
            "Chương I CHUNG\nĐiều 1. A\n1. Nội dung.\n@@ sửa đổi | 12/2026/TT-NHNN | 2026-99-99 | Điều 1 | Chú thích.",
            [],
            "date|hieu_luc",
        ),
        (
            "repealed_missing_bai_bo",
            "Chương I CHUNG\nĐiều 1. A\n1. (được bãi bỏ)\n2. Còn hiệu lực.",
            [],
            "bãi bỏ",
        ),
    ],
)
def test_hierarchy_and_annotation_failures(
    tmp_path: Path, name: str, body: str, allow_gaps: list[dict], match: str
):
    from pipeline.ingest import VerificationError, verify_sources

    md_path = _write_md(tmp_path / f"{name}.md", _synthetic_md(body=body))
    sources_path = _write_sources(
        tmp_path / f"{name}.json",
        [
            {
                "doc_id": "C99",
                "so_hieu": "99/2026/TT-NHNN",
                "loai": "thong_tu",
                "slug": name,
                "raw_pdf": None,
                "clean_md": md_path.name,
                "expected_raw_sha256": None,
                "top_cut": 780.0,
                "tail_marker": None,
                "expect_chapters": None,
                "expect_articles": None,
                "expect_amendment_notes": None,
                "allow_diem_gaps": allow_gaps,
            }
        ],
    )
    with pytest.raises(VerificationError, match=match):
        verify_sources(tmp_path, sources_path=sources_path, verify_pdf=False)


def test_declared_allow_diem_gaps_passes(tmp_path: Path):
    from pipeline.ingest import verify_sources

    body = "Chương I CHUNG\nĐiều 1. A\n1. Gồm:\na) Điểm a;\nc) Điểm c."
    md_path = _write_md(tmp_path / "gap_ok.md", _synthetic_md(body=body))
    sources_path = _write_sources(
        tmp_path / "gap_ok.json",
        [
            {
                "doc_id": "C99",
                "so_hieu": "99/2026/TT-NHNN",
                "loai": "thong_tu",
                "slug": "gap-ok",
                "raw_pdf": None,
                "clean_md": md_path.name,
                "expected_raw_sha256": None,
                "top_cut": 780.0,
                "tail_marker": None,
                "expect_chapters": 1,
                "expect_articles": 1,
                "expect_amendment_notes": 0,
                "allow_diem_gaps": [{"dieu": "1", "khoan": "1", "from": "a", "to": "c"}],
            }
        ],
    )
    report = verify_sources(tmp_path, sources_path=sources_path, verify_pdf=False)
    assert report["source_count"] == 1


def test_adding_third_declarative_source_without_code_edits(tmp_path: Path):
    base_registry = json.loads((ROOT / "pipeline" / "sources.json").read_text(encoding="utf-8"))
    sources = []
    for entry in base_registry["sources"]:
        updated = dict(entry)
        updated["clean_md"] = str(ROOT / entry["clean_md"])
        updated["raw_pdf"] = str(ROOT / entry["raw_pdf"])
        sources.append(updated)

    third_body = (
        "Chương I QUY ĐỊNH CHUNG\n"
        "Điều 1. Phạm vi điều chỉnh\n"
        "1. Thông tư này hướng dẫn báo cáo an toàn hệ thống thanh toán.\n"
        "2. (được bãi bỏ)\n"
        "@@ bãi bỏ | 100/2026/TT-NHNN | 2026-08-01 | Điều 2 | Khoản này được bãi bỏ theo quy định tại Điều 2 của Thông tư số 100/2026/TT-NHNN.\n"
        "Điều 2. Hiệu lực thi hành\n"
        "Thông tư này có hiệu lực từ ngày 01 tháng 7 năm 2026."
    )
    third_md = _write_md(tmp_path / "C99_bao-cao-an-toan.md", _synthetic_md(body=third_body))
    sources.append(
        {
            "doc_id": "C99",
            "so_hieu": "99/2026/TT-NHNN",
            "loai": "thong_tu",
            "slug": "bao-cao-an-toan",
            "raw_pdf": None,
            "clean_md": str(third_md),
            "expected_raw_sha256": None,
            "top_cut": 780.0,
            "tail_marker": None,
            "expect_chapters": 1,
            "expect_articles": 2,
            "expect_amendment_notes": 1,
            "allow_diem_gaps": [],
        }
    )
    sources_path = _write_sources(tmp_path / "sources_3.json", sources)

    proc = _run_cli("verify", "--root", str(tmp_path), "--sources", str(sources_path), "--md-only")
    assert proc.returncode == 0, proc.stderr
    report = json.loads(proc.stdout)
    assert report["source_count"] == 3
    assert [d["doc_id"] for d in report["documents"]] == ["L91", "V76", "C99"]


def test_build_snapshot_determinism_and_immutability_md_only(tmp_path: Path):
    work_root = tmp_path / "repo"
    (work_root / "eval").mkdir(parents=True)
    shutil.copy2(FROZEN_CONFIG, work_root / "eval" / "frozen_config.json")

    md_path = _write_md(
        work_root / "data" / "legal" / "C99_sample.md",
        _synthetic_md(
            body=(
                "Chương I QUY ĐỊNH CHUNG\n"
                "Điều 1. Bảo mật dữ liệu thanh toán\n"
                "1. Tổ chức cung ứng dịch vụ phải mã hóa dữ liệu thẻ khách hàng.\n"
                "2. Định kỳ kiểm tra an toàn thông tin hệ thống."
            )
        ),
    )
    sources_path = _write_sources(
        work_root / "pipeline" / "sources.json",
        [
            {
                "doc_id": "C99",
                "so_hieu": "99/2026/TT-NHNN",
                "loai": "thong_tu",
                "slug": "sample",
                "raw_pdf": None,
                "clean_md": "data/legal/C99_sample.md",
                "expected_raw_sha256": None,
                "top_cut": 780.0,
                "tail_marker": None,
                "expect_chapters": 1,
                "expect_articles": 1,
                "expect_amendment_notes": 0,
                "allow_diem_gaps": [],
            }
        ],
    )
    out_dir = tmp_path / "snapshots"

    # 1. Fresh build succeeds
    first = _run_cli(
        "build-snapshot",
        "--snapshot-id",
        "legal-v0",
        "--root",
        str(work_root),
        "--sources",
        str(sources_path),
        "--out-dir",
        str(out_dir),
        "--md-only",
    )
    assert first.returncode == 0, first.stderr
    first_data = json.loads(first.stdout)
    assert first_data["status"] == "created"
    assert first_data["snapshot_id"] == "legal-v0"
    assert first_data["document_count"] == 1
    assert first_data["chunk_count"] == 2

    snap_dir = out_dir / "legal-v0"
    manifest_path = snap_dir / "manifest.json"
    manifest_bytes_1 = manifest_path.read_bytes()
    manifest_sha_1 = _sha256_bytes(manifest_bytes_1)
    manifest = json.loads(manifest_bytes_1.decode("utf-8"))
    assert "manifest_sha256" in manifest
    assert set(manifest["artifacts"]) == {
        "chunks.jsonl",
        "corpus/C99_sample.md",
        "frozen_config.json",
        "sources.json",
    }
    for rel, meta in manifest["artifacts"].items():
        actual = (snap_dir / rel).read_bytes()
        assert _sha256_bytes(actual) == meta["sha256"]
        assert len(actual) == meta["bytes"]

    # 2. Repeat run is an idempotent no-op with byte-identical manifest.json
    second = _run_cli(
        "build-snapshot",
        "--snapshot-id",
        "legal-v0",
        "--root",
        str(work_root),
        "--sources",
        str(sources_path),
        "--out-dir",
        str(out_dir),
        "--md-only",
    )
    assert second.returncode == 0, second.stderr
    second_data = json.loads(second.stdout)
    assert second_data["status"] == "unchanged"
    assert second_data["manifest_sha256"] == first_data["manifest_sha256"]
    assert manifest_path.read_bytes() == manifest_bytes_1
    assert _sha256_bytes(manifest_path.read_bytes()) == manifest_sha_1

    # 3. Mutating an existing snapshot artifact fails immutability check (exit 1)
    chunks_file = snap_dir / "chunks.jsonl"
    original_chunks = chunks_file.read_bytes()
    chunks_file.write_bytes(original_chunks + b"\n")
    tampered = _run_cli(
        "build-snapshot",
        "--snapshot-id",
        "legal-v0",
        "--root",
        str(work_root),
        "--sources",
        str(sources_path),
        "--out-dir",
        str(out_dir),
        "--md-only",
    )
    assert tampered.returncode == 1
    assert "immutab" in tampered.stderr.lower() or "tamper" in tampered.stderr.lower() or "mismatch" in tampered.stderr.lower()
    # Restore snapshot artifact for the next test
    chunks_file.write_bytes(original_chunks)

    # 3b. Dropping an unexpected extra file into the snapshot directory fails immutability check
    stray = snap_dir / "stray.txt"
    stray.write_text("unexpected", encoding="utf-8")
    extra_file_run = _run_cli(
        "build-snapshot",
        "--snapshot-id",
        "legal-v0",
        "--root",
        str(work_root),
        "--sources",
        str(sources_path),
        "--out-dir",
        str(out_dir),
        "--md-only",
    )
    assert extra_file_run.returncode == 1
    stray.unlink()

    # 3c. Tampering manifest.json itself fails immutability check
    tampered_manifest = dict(manifest)
    tampered_manifest["chunk_count"] = 999
    manifest_path.write_text(json.dumps(tampered_manifest, indent=2) + "\n", encoding="utf-8")
    tampered_manifest_run = _run_cli(
        "build-snapshot",
        "--snapshot-id",
        "legal-v0",
        "--root",
        str(work_root),
        "--sources",
        str(sources_path),
        "--out-dir",
        str(out_dir),
        "--md-only",
    )
    assert tampered_manifest_run.returncode == 1
    manifest_path.write_bytes(manifest_bytes_1)

    # 4. Mutating source input with the same snapshot_id refuses overwrite (exit 1)
    _write_md(
        md_path,
        _synthetic_md(
            body=(
                "Chương I QUY ĐỊNH CHUNG\n"
                "Điều 1. Bảo mật dữ liệu thanh toán\n"
                "1. Tổ chức cung ứng dịch vụ phải mã hóa toàn bộ dữ liệu thẻ khách hàng.\n"
                "2. Định kỳ kiểm tra an toàn thông tin hệ thống."
            )
        ),
    )
    changed = _run_cli(
        "build-snapshot",
        "--snapshot-id",
        "legal-v0",
        "--root",
        str(work_root),
        "--sources",
        str(sources_path),
        "--out-dir",
        str(out_dir),
        "--md-only",
    )
    assert changed.returncode == 1
    assert manifest_path.read_bytes() == manifest_bytes_1

    # 5. Invalid snapshot_id is rejected
    bad_id = _run_cli(
        "build-snapshot",
        "--snapshot-id",
        "../escape",
        "--root",
        str(work_root),
        "--sources",
        str(sources_path),
        "--out-dir",
        str(out_dir),
        "--md-only",
    )
    assert bad_id.returncode == 1


def test_cli_build_snapshot_real_corpus(tmp_path: Path):
    out_dir = tmp_path / "snapshots"
    extra = [] if _CAN_VERIFY_REAL_PDF else ["--md-only"]
    first = _run_cli("build-snapshot", "--snapshot-id", "legal-v0", "--out-dir", str(out_dir), *extra)
    assert first.returncode == 0, first.stderr
    first_data = json.loads(first.stdout)
    assert first_data["status"] == "created"
    assert first_data["document_count"] == 2
    assert first_data["chunk_count"] == 434

    manifest_path = out_dir / "legal-v0" / "manifest.json"
    manifest_bytes = manifest_path.read_bytes()

    second = _run_cli("build-snapshot", "--snapshot-id", "legal-v0", "--out-dir", str(out_dir), *extra)
    assert second.returncode == 0, second.stderr
    second_data = json.loads(second.stdout)
    assert second_data["status"] == "unchanged"
    assert manifest_path.read_bytes() == manifest_bytes
    assert second_data["manifest_sha256"] == first_data["manifest_sha256"]


def _setup_snapshot_fixture(tmp_path: Path) -> tuple[Path, Path, Path]:
    work_root = tmp_path / "repo"
    (work_root / "eval").mkdir(parents=True)
    shutil.copy2(FROZEN_CONFIG, work_root / "eval" / "frozen_config.json")
    _write_md(
        work_root / "data" / "legal" / "C99_sample.md",
        _synthetic_md(
            body=(
                "Chương I QUY ĐỊNH CHUNG\n"
                "Điều 1. Bảo mật dữ liệu thanh toán\n"
                "1. Tổ chức cung ứng dịch vụ phải mã hóa dữ liệu thẻ khách hàng.\n"
                "2. Định kỳ kiểm tra an toàn thông tin hệ thống."
            )
        ),
    )
    sources_path = _write_sources(
        work_root / "pipeline" / "sources.json",
        [
            {
                "doc_id": "C99",
                "so_hieu": "99/2026/TT-NHNN",
                "loai": "thong_tu",
                "slug": "sample",
                "raw_pdf": None,
                "clean_md": "data/legal/C99_sample.md",
                "expected_raw_sha256": None,
                "top_cut": 780.0,
                "tail_marker": None,
                "expect_chapters": 1,
                "expect_articles": 1,
                "expect_amendment_notes": 0,
                "allow_diem_gaps": [],
            }
        ],
    )
    out_dir = tmp_path / "snapshots"
    return work_root, sources_path, out_dir


def test_snapshot_failure_cleans_up_staging_and_allows_retry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from pipeline.snapshot import SnapshotImmutabilityError, build_snapshot, verify_snapshot

    work_root, sources_path, out_dir = _setup_snapshot_fixture(tmp_path)

    real_write_bytes = Path.write_bytes
    failed_once = {"triggered": False}

    def fail_on_staged_manifest(self: Path, data: bytes) -> int:
        if (
            not failed_once["triggered"]
            and self.name == "manifest.json"
            and self.parent.name.startswith(".building-")
        ):
            failed_once["triggered"] = True
            raise OSError("simulated disk full while writing staged manifest")
        return real_write_bytes(self, data)

    monkeypatch.setattr(Path, "write_bytes", fail_on_staged_manifest)

    with pytest.raises(OSError, match="simulated disk full"):
        build_snapshot(
            "snap-retry",
            root=work_root,
            sources_path=sources_path,
            out_dir=out_dir,
            verify_pdf=False,
        )

    assert failed_once["triggered"] is True
    assert not (out_dir / "snap-retry").exists()
    assert list(out_dir.glob(".building-*")) == []

    # Retry succeeds cleanly once the transient failure clears
    result = build_snapshot(
        "snap-retry",
        root=work_root,
        sources_path=sources_path,
        out_dir=out_dir,
        verify_pdf=False,
    )
    assert result["status"] == "created"
    assert (out_dir / "snap-retry" / "manifest.json").is_file()
    assert list(out_dir.glob(".building-*")) == []
    verified = verify_snapshot(out_dir / "snap-retry")
    assert verified["manifest_sha256"] == result["manifest_sha256"]

    # Pre-existing empty partial directory without manifest.json is rejected
    partial_dir = out_dir / "snap-partial"
    partial_dir.mkdir(parents=True)
    with pytest.raises(SnapshotImmutabilityError, match="without manifest.json"):
        build_snapshot(
            "snap-partial",
            root=work_root,
            sources_path=sources_path,
            out_dir=out_dir,
            verify_pdf=False,
        )
    with pytest.raises(SnapshotImmutabilityError, match="manifest missing"):
        verify_snapshot(partial_dir)


def test_concurrent_build_snapshot_race_safe(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    from pipeline import snapshot

    work_root, sources_path, out_dir = _setup_snapshot_fixture(tmp_path)
    real_verify = snapshot.verify_snapshot
    barrier = threading.Barrier(2)

    def synchronized_verify(snapshot_dir: Path):
        verified = real_verify(snapshot_dir)
        if snapshot_dir.name.startswith(".building-"):
            barrier.wait(timeout=10)
        return verified

    monkeypatch.setattr(snapshot, "verify_snapshot", synchronized_verify)

    def run_build():
        return snapshot.build_snapshot(
            "snap-concurrent",
            root=work_root,
            sources_path=sources_path,
            out_dir=out_dir,
            verify_pdf=False,
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(run_build), pool.submit(run_build)]
        results = [f.result() for f in futures]

    assert sorted(r["status"] for r in results) == ["created", "unchanged"]
    assert results[0]["manifest_sha256"] == results[1]["manifest_sha256"]
    assert list(out_dir.glob(".building-*")) == []

    snap_dir = out_dir / "snap-concurrent"
    assert (snap_dir / "manifest.json").is_file()
    verified = real_verify(snap_dir)
    assert verified["manifest_sha256"] == results[0]["manifest_sha256"]
