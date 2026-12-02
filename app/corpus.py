"""Load the documents and turn them into chunks.

Two document sets:
  vimay  twelve policy documents of a fictional e-wallet (data/docs), chunked by markdown heading
  legal  two Vietnamese legal texts (data/legal), chunked by Điều/Khoản/Điểm
`all` is both. Legal files start with a front matter block that `doc_meta` reads.
"""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

from app.chunking import Amendment, Chunk, chunk_markdown
from app.legal_chunking import DEFAULT_MAX_CHARS as LEGAL_MAX_CHARS
from app.legal_chunking import chunk_legal

ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = ROOT / "data" / "docs"
LEGAL_DIR = ROOT / "data" / "legal"
Corpus = Literal["vimay", "legal", "all"]
CORPORA: tuple[str, ...] = ("vimay", "legal", "all")


@dataclass(frozen=True)
class DocMeta:
    doc_id: str
    so_hieu: str
    ten: str
    loai: str
    ngay_hieu_luc: str  # ISO date
    nguon_url: str
    ngay_tai: str  # the day the text was captured
    amended_by: tuple[str, ...] = ()  # "41/2025/TT-NHNN | 2025-11-05 | 2025-11-05"

    @property
    def short_name(self) -> str:
        """Name used in a citation: the title without the "(văn bản hợp nhất)" tail, then the number."""
        return f"{self.ten.removesuffix(' (văn bản hợp nhất)')} {self.so_hieu}"


def vn_date(iso: str) -> str:
    """2025-11-05 -> 05/11/2025; anything that is not an ISO date is returned unchanged."""
    parts = iso.split("-")
    return "/".join(reversed(parts)) if len(parts) == 3 and all(p.isdigit() for p in parts) else iso


def _legal_paths(legal_dir: Path) -> list[Path]:
    return sorted(p for p in legal_dir.glob("*_*.md") if p.name.split("_", 1)[0][:1].isalpha())


def _front_matter(path: Path) -> dict[str, list[str]]:
    text = path.read_text(encoding="utf-8")
    meta: dict[str, list[str]] = {}
    if text.startswith("---\n"):
        for line in text.split("\n---\n", 1)[0].splitlines()[1:]:
            key, _, value = line.partition(": ")
            meta.setdefault(key, []).append(value)
    return meta


@lru_cache(maxsize=None)
def doc_meta(doc_id: str, legal_dir: Path = LEGAL_DIR) -> DocMeta | None:
    """Front matter of a legal document, or None when `doc_id` is a policy document."""
    for path in _legal_paths(legal_dir):
        if path.name.split("_", 1)[0] == doc_id:
            m = _front_matter(path)
            first = lambda key: m.get(key, [""])[0]  # noqa: E731
            return DocMeta(
                doc_id, first("so_hieu"), first("ten"), first("loai"), first("ngay_hieu_luc"),
                first("nguon_url"), first("ngay_tai"), tuple(m.get("sua_doi_boi", [])),
            )
    return None


def load_chunks(
    corpus: Corpus = "vimay",
    *,
    docs_dir: Path = DOCS_DIR,
    legal_dir: Path = LEGAL_DIR,
    max_chars: int = 600,
    legal_max_chars: int = LEGAL_MAX_CHARS,
    legal_variant: str = "clause",
) -> list[Chunk]:
    if corpus not in CORPORA:
        raise ValueError(f"corpus must be one of {CORPORA}, got {corpus!r}")
    chunks: list[Chunk] = []
    if corpus in ("vimay", "all"):
        for path in sorted(docs_dir.glob("*.md")):
            doc_id = path.name.split("_", 1)[0]
            chunks.extend(chunk_markdown(doc_id, path.read_text(encoding="utf-8"), max_chars))
    if corpus in ("legal", "all"):
        for path in _legal_paths(legal_dir):
            doc_id = path.name.split("_", 1)[0]
            chunks.extend(chunk_legal(doc_id, path.read_text(encoding="utf-8"), legal_max_chars,
                                      legal_variant))
    return chunks


def doc_title(doc_id: str, docs_dir: Path = DOCS_DIR) -> str:
    meta = doc_meta(doc_id)
    if meta:
        return meta.ten
    for path in docs_dir.glob(f"{doc_id}_*.md"):
        first = path.read_text(encoding="utf-8").splitlines()[0]
        return first.lstrip("# ").strip()
    return doc_id


def unit_label(chunk: Chunk) -> str:
    """"Điều 9 khoản 2 điểm a" built from the chunk's address; empty for a policy chunk."""
    if not chunk.dieu:
        return ""
    parts = [f"Điều {chunk.dieu}"]
    if chunk.khoan:
        parts.append(f"khoản {chunk.khoan}")
    points = [d for d in chunk.diem if not d.startswith("(")]
    if points:
        parts.append("điểm " + ", ".join(points))
    return " ".join(parts)


def chunk_ref(chunk: Chunk) -> str:
    """A readable reference: "Điều 9 khoản 2 điểm a, Luật Bảo vệ dữ liệu cá nhân 91/2025/QH15"."""
    meta = doc_meta(chunk.doc_id)
    if not meta:
        return chunk.heading
    return f"{unit_label(chunk)}, {meta.short_name}"


def source_url(chunk: Chunk) -> str:
    meta = doc_meta(chunk.doc_id)
    return meta.nguon_url if meta and meta.nguon_url.startswith("http") else ""


_KIND_VERB = {"sửa đổi": "sửa đổi", "bổ sung": "bổ sung", "bãi bỏ": "bãi bỏ"}


def amendment_phrase(note: Amendment) -> str:
    """"đã được sửa đổi bởi 41/2025/TT-NHNN (theo khoản 2 Điều 1 của văn bản đó), hiệu lực từ 05/11/2025"."""
    where = f" (theo {note.where} của văn bản đó)" if note.where else ""
    if note.kind in _KIND_VERB:
        head = f"đã được {_KIND_VERB[note.kind]} bởi {note.so_hieu}{where}"
    else:
        head = f"có chú thích về hiệu lực của {note.so_hieu}{where}"
    return f"{head}, hiệu lực từ {vn_date(note.hieu_luc)}"


def chunk_amendments(chunk: Chunk) -> list[str]:
    return [amendment_phrase(n) for n in chunk.amended_by]
