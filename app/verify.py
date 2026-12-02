"""Claim-level verification: a claim is kept only if the passage it cites supports it."""

import re
import unicodedata
from dataclasses import dataclass

from app.text import tokens

_NUMBER = re.compile(r"\d+(?:[.,]\d+)*%?")
_LIST_MARKER = re.compile(r"^\s*(?:[-*•]|\d{1,2}[.)])\s+")  # "- ", "1. ", "2) " at the start of a line
_STOP = {
    "la", "va", "cua", "co", "khong", "duoc", "cho", "trong", "den", "tu", "mot", "cac", "nhung",
    "the", "thi", "se", "da", "bi", "khi", "neu", "de", "voi", "nay", "do", "o", "tren", "ve",
}


# Words that turn a statement around. Compared with their accents on: folded, "trừ" (except) would
# collide with "trụ" (as in "trụ sở") and "cấm" (forbid) with "cam" (as in "cam kết").
_NEGATION = {"không", "chưa", "cấm", "trừ"}
# Limit phrases say "at most" or "at least": they contain "không" but do not negate the statement.
_LIMIT_PHRASES = ("không quá", "không vượt quá", "không ít hơn", "không thấp hơn", "không muộn hơn",
                  "không chậm hơn", "không dưới", "không sớm hơn")
_LABEL = re.compile(r"^\s*(\d+)[a-z]?[.)]\s")


@dataclass(frozen=True)
class Claim:
    text: str
    source: int  # 1-based index of the passage the claim cites
    quote: str  # text the model says it copied from that passage


@dataclass(frozen=True)
class Verdict:
    claim: Claim
    ok: bool
    reason: str  # "" when ok


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _words(text: str) -> str:
    """The text as folded words separated by single spaces, padded so a match is on word borders.

    Punctuation, quote marks, list bullets and line breaks disappear, so a quote copied correctly
    still matches when the model changed “ ” to ' or joined two list items into one sentence.
    """
    lines = (_LIST_MARKER.sub("", line) for line in text.splitlines())
    return " " + " ".join(tokens(" ".join(lines))) + " "


def _numbers(text: str) -> set[str]:
    return {re.sub(r"[.,]", "", n) for n in _NUMBER.findall(text)}


def polarity_words(text: str) -> set[str]:
    """The negation words of a text, after setting the limit phrases ("không quá", ...) aside."""
    lowered = unicodedata.normalize("NFC", text).lower()
    for phrase in _LIMIT_PHRASES:
        lowered = lowered.replace(phrase, " ")
    return {w for w in re.findall(r"\w+", lowered) if w in _NEGATION}


def _address_numbers(passage: str) -> set[str]:
    """Numbers that name where the text sits, not what it says: the ones in the heading line
    ("Điều 9") and the clause labels at the start of lines ("2. ..."), lead-in included."""
    first = passage.split("\n", 1)[0] if "\n" in passage else ""
    labels = {m.group(1) for line in passage.splitlines() if (m := _LABEL.match(line))}
    return _numbers(first) | labels


def _content_words(text: str) -> set[str]:
    return {t for t in tokens(text) if t not in _STOP and not t.isdigit()}


def verify_claim(
    claim: Claim, passages: list[str], question: str = "", min_overlap: float = 0.5,
    polarity: bool = False,
) -> Verdict:
    """Four checks, cheapest first, and optionally a fifth. All must pass.

    1. The cited passage exists.
    2. The quote really appears in that passage (after whitespace and case folding).
    3. Every number in the claim is backed: it appears in the quote, or in the heading of the
       cited passage (a label such as "Cấp 2"), or in the question (the claim restates it).
       This catches invented figures.
    4. Enough of the claim's content words appear in the quote. This catches a true quote
       attached to a claim it does not support.
    5. (`polarity=True`) The claim and the quote agree on whether the statement is negated: a claim
       that says "được" over a quote that says "không được", or the reverse, is removed. A negation
       word in the claim that the quote lacks is excused when the heading carries one ("bị nghiêm cấm").
    """
    if not 1 <= claim.source <= len(passages):
        return Verdict(claim, False, "bad_source")
    passage = passages[claim.source - 1]
    quote = _squash(claim.quote)
    if len(quote) < 8 or _words(quote) not in _words(passage):
        return Verdict(claim, False, "quote_not_in_source")
    heading = passage.split("\n", 1)[0] if "\n" in passage else ""
    allowed = _numbers(quote) | _numbers(heading) | _numbers(question) | _address_numbers(passage)
    if not _numbers(claim.text) <= allowed:
        return Verdict(claim, False, "number_not_in_quote")
    words = _content_words(claim.text)
    if words:
        # The heading counts as support too: a quote under "Dấu hiệu lừa đảo thường gặp" backs
        # the claim "đây là dấu hiệu lừa đảo" even though the quote itself never says so.
        overlap = len(words & (_content_words(quote) | _content_words(heading))) / len(words)
        if overlap < min_overlap:
            return Verdict(claim, False, "claim_not_supported_by_quote")
    if polarity:
        claim_neg, quote_neg = polarity_words(claim.text), polarity_words(quote)
        if (quote_neg and not claim_neg) or (claim_neg and not quote_neg and not polarity_words(heading)):
            return Verdict(claim, False, "polarity_mismatch")
    return Verdict(claim, True, "")


def verify_claims(claims: list[Claim], passages: list[str], question: str = "",
                  polarity: bool = False) -> list[Verdict]:
    return [verify_claim(c, passages, question, polarity=polarity) for c in claims]
