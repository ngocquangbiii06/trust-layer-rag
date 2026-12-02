"""Split a cleaned legal text (data/legal/*.md) into chunks that know their Điều/Khoản/Điểm.

Input is the file written by scripts/ingest_legal.py: a front matter block, then one paragraph per
line (Chương, Mục, Điều, clause "1.", point "a)", sub-point "(i)", plain text) and amendment notes
as lines starting with "@@ ".

The unit is the clause (Khoản). An article without clauses is one chunk. A clause longer than
`max_chars` is cut between points; every piece then carries the clause's lead-in as `context`. A lead-in
is a line that ends with ":" and is only meaningful together with what follows it, so it is never a
chunk of its own. Amendment notes are attached to the chunks of the unit they mark: a note under an
article heading marks every chunk of the article.
"""

import re
import statistics
from dataclasses import dataclass, field, replace

from app.chunking import Amendment, Chunk, _units

DEFAULT_MAX_CHARS = 1000
# clause: one chunk per clause, lead-in kept as `context` (default)
# clause_nocontext: the same cuts, but the lead-in is dropped from every chunk (ablation)
# article: one chunk per article, however long (ablation; scored at article level only)
VARIANTS = ("clause", "clause_nocontext", "article")

_DIEU = re.compile(r"^Điều\s+(\d+[a-zđ]?)\.\s+\S")
_KHOAN = re.compile(r"^(\d+[a-z]?)\.\s+\S")
_DIEM = re.compile(r"^([a-zđ])\)\s+\S")
_TIEU_DIEM = re.compile(r"^\(([ivx]+)\)\s+\S")
_SKIP = re.compile(r"^(Chương\s+[IVXLCDM]+|Mục\s+\d+)\b")


@dataclass
class _Group:
    """A point (điểm) with its sub-points and trailing text lines."""

    label: str
    lines: list[tuple[str, str]]  # (sub-point label such as "(i)" or "", text)
    notes: list[Amendment] = field(default_factory=list)


@dataclass
class _Unit:
    """A clause, or an article's own body when it has no clauses."""

    label: str  # "" for an article without clauses
    lead: list[str] = field(default_factory=list)
    groups: list[_Group] = field(default_factory=list)
    notes: list[Amendment] = field(default_factory=list)


@dataclass
class _Article:
    number: str
    heading: str
    intro: list[str] = field(default_factory=list)  # text before the first clause or point
    units: list[_Unit] = field(default_factory=list)  # clauses
    own: _Unit | None = None  # points directly under the article (no clauses)
    notes: list[Amendment] = field(default_factory=list)


def parse_amendment(line: str) -> Amendment:
    kind, so_hieu, hieu_luc, where, text = line.removeprefix("@@ ").split(" | ", 4)
    return Amendment(kind, so_hieu, hieu_luc, where, text)


def _body(text: str) -> list[str]:
    if text.startswith("---\n"):
        text = text.split("\n---\n", 1)[1]
    return [ln for ln in text.splitlines() if ln.strip()]


def parse_articles(text: str) -> list[_Article]:
    articles: list[_Article] = []
    article: _Article | None = None
    unit: _Unit | None = None
    group: _Group | None = None
    heading_notes: list[Amendment] = []  # notes printed under a Chương/Mục heading
    after_heading = False
    for line in _body(text):
        if _SKIP.match(line):
            after_heading = True
            continue
        if after_heading and line.startswith("@@ "):
            heading_notes.append(parse_amendment(line))  # belongs to the first article that follows
            continue
        if m := _DIEU.match(line):
            article, unit, group = _Article(m.group(1), line, notes=heading_notes), None, None
            heading_notes, after_heading = [], False
            articles.append(article)
        elif article is None:
            raise ValueError(f"text before the first Điều: {line[:60]!r}")
        elif line.startswith("@@ "):
            (group or unit or article).notes.append(parse_amendment(line))
        elif m := _KHOAN.match(line):
            unit, group = _Unit(m.group(1), [line]), None
            article.units.append(unit)
        elif m := _DIEM.match(line):
            if unit is None:  # points directly under the article
                article.own = article.own or _Unit("")
                unit = article.own
            group = _Group(m.group(1), [("", line)])
            unit.groups.append(group)
        elif (m := _TIEU_DIEM.match(line)) and group is not None:
            group.lines.append((f"({m.group(1)})", line))
        elif group is not None:
            group.lines.append(("", line))
        elif unit is not None:
            unit.lead.append(line)
        else:
            article.intro.append(line)
    return articles


def _cut_lines(lines: list[tuple[str, str]], max_chars: int) -> list[tuple[list[str], str]]:
    """Pack (label, text) lines into pieces of at most max_chars. A line that is too long is cut
    between sentences. Returns (labels of the lines in the piece, piece text)."""
    pieces: list[tuple[list[str], str]] = []
    current: list[str] = []
    labels: list[str] = []

    def flush() -> None:
        nonlocal current, labels
        if current:
            pieces.append((labels, "\n".join(current)))
        current, labels = [], []

    for label, line in lines:
        parts = [line] if len(line) <= max_chars else _units(line, max_chars)
        for k, part in enumerate(parts):
            if current and len("\n".join([*current, part])) > max_chars:
                flush()
            current.append(part)
            labels.append(label)
            if k < len(parts) - 1:
                flush()
    flush()
    return pieces


def _unit_chunks(
    doc_id: str, article: _Article, unit: _Unit, ctx_prefix: str, max_chars: int
) -> list[Chunk]:
    base_notes = [*article.notes, *unit.notes]
    full = "\n".join([*unit.lead, *(line for g in unit.groups for _, line in g.lines)])
    counts: dict[tuple[str, ...], int] = {}

    def make(text: str, diem: tuple[str, ...], context: str, notes: list[Amendment]) -> Chunk:
        part = counts[diem] = counts.get(diem, -1) + 1
        return Chunk(
            doc_id, article.heading, text, article.number, unit.label, diem, context,
            tuple(dict.fromkeys(notes)), part,
        )

    if len(full) <= max_chars:
        return [make(full, (), ctx_prefix, [*base_notes, *(n for g in unit.groups for n in g.notes)])]

    if not unit.groups:  # one long clause of plain text: cut between its lines, then sentences
        cut = _cut_lines([("", ln) for ln in unit.lead], max_chars)
        return [make(text, (), ctx_prefix, base_notes) for _, text in cut]

    # Cut between points. The clause's own lead-in goes into `context` of every piece.
    context = "\n".join(p for p in (ctx_prefix, "\n".join(unit.lead)) if p)
    pieces: list[Chunk] = []
    text: list[str] = []
    used: list[_Group] = []

    def flush() -> None:
        nonlocal text, used
        if text:
            diem = tuple(g.label for g in used)
            notes = [*base_notes, *(n for g in used for n in g.notes)]
            pieces.append(make("\n".join(text), diem, context, notes))
        text, used = [], []

    for g in unit.groups:
        group_text = [line for _, line in g.lines]
        if len("\n".join(group_text)) > max_chars:  # one point alone is too long: cut inside it
            flush()
            for labels, piece in _cut_lines(g.lines, max_chars):
                diem = tuple(dict.fromkeys([g.label, *(x for x in labels if x)]))
                pieces.append(make(piece, diem, context, [*base_notes, *g.notes]))
            continue
        if text and len("\n".join([*text, *group_text])) > max_chars:
            flush()
        text.extend(group_text)
        used.append(g)
    flush()
    return pieces


def _article_chunk(doc_id: str, article: _Article) -> Chunk | None:
    units = [*([article.own] if article.own else []), *article.units]
    lines = [*article.intro]
    notes = [*article.notes]
    for unit in units:
        lines += [*unit.lead, *(line for g in unit.groups for _, line in g.lines)]
        notes += [*unit.notes, *(n for g in unit.groups for n in g.notes)]
    if not lines:
        return None
    return Chunk(doc_id, article.heading, "\n".join(lines), article.number, "", (), "",
                 tuple(dict.fromkeys(notes)), 0)


def chunk_legal(doc_id: str, text: str, max_chars: int = DEFAULT_MAX_CHARS,
                variant: str = "clause") -> list[Chunk]:
    """Return the chunks of one cleaned legal document, in reading order."""
    if max_chars < 100:
        raise ValueError("max_chars is too small to hold a clause")
    if variant not in VARIANTS:
        raise ValueError(f"variant must be one of {VARIANTS}, got {variant!r}")
    if variant == "article":
        whole = (_article_chunk(doc_id, a) for a in parse_articles(text))
        return [c for c in whole if c is not None]
    chunks: list[Chunk] = []
    for article in parse_articles(text):
        intro = "\n".join(article.intro)
        lead_in = intro if intro.endswith(":") else ""
        if not article.units and article.own is None:
            if intro:
                chunks.extend(_unit_chunks(doc_id, article, _Unit("", article.intro), "", max_chars))
        elif not article.units and article.own is not None:
            article.own.lead = [*article.intro, *article.own.lead]
            chunks.extend(_unit_chunks(doc_id, article, article.own, "", max_chars))
        else:
            if intro and not lead_in:  # a full paragraph before the clauses is content, not a lead-in
                chunks.extend(_unit_chunks(doc_id, article, _Unit("", article.intro), "", max_chars))
            for unit in article.units:
                chunks.extend(_unit_chunks(doc_id, article, unit, lead_in, max_chars))
    if variant == "clause_nocontext":
        chunks = [replace(c, context="") for c in chunks]
    return chunks


def chunk_stats(chunks: list[Chunk]) -> dict[str, float]:
    lengths = [len(c.text) for c in chunks]
    split = {(c.doc_id, c.dieu, c.khoan) for c in chunks if c.diem or c.part}
    return {
        "chunks": len(chunks),
        "median_chars": statistics.median(lengths),
        "max_chars": max(lengths),
        "split_clauses": len(split),
        "amended_chunks": sum(1 for c in chunks if c.amended_by),
        "amended_by_edit": sum(1 for c in chunks if any(n.kind != "ghi chú" for n in c.amended_by)),
    }


if __name__ == "__main__":  # python -m app.legal_chunking
    from pathlib import Path

    legal = Path(__file__).resolve().parent.parent / "data" / "legal"
    for path in sorted(legal.glob("[LV][0-9]*_*.md")):
        doc = path.name.split("_", 1)[0]
        stats = chunk_stats(chunk_legal(doc, path.read_text(encoding="utf-8")))
        print(doc, stats)
