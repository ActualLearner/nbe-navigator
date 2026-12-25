"""Language separation (D4): deterministic Ethiopic block filtering.

NBE and other Ethiopian-source publications are frequently bilingual
(Amharic + English). Amharic uses the Ethiopic Unicode block
(U+1200–U+137F), so a trivial codepoint check is ~100% accurate — no
probabilistic language detection (D4). After extraction, markdown is split
at double-newline block boundaries; blocks whose Ethiopic-codepoint ratio
exceeds 0.5 are dropped from ``extracted_markdown``. The raw bilingual text
is never stored (D5). Documents whose overall text is more than 90%
Ethiopic get ``english_extracted=False``: excluded from embedding, surfaced
in harvest output, still listed in the index.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Ethiopic Unicode block (D4).
ETHIOPIC_FIRST = 0x1200
ETHIOPIC_LAST = 0x137F

# Blocks above this Ethiopic ratio are dropped (D4).
DROP_BLOCK_RATIO = 0.5
# Documents above this overall Ethiopic ratio are flagged non-English (D4).
NON_ENGLISH_RATIO = 0.9

# A passage with a smaller share of its characters in English words is left out of
# the search index.
MIN_ENGLISH_SHARE = 0.2

# In December 2026 the PDFs without a real text layer had 0 to 38 readable characters a
# page, and the emptiest real one, a report of tables, had 50.
MIN_READABLE_PER_PAGE = 40

# A line with a smaller share of its characters in English words and Amharic is not
# readable: figures, dotted lines, or a font from before Unicode.
MIN_READABLE_SHARE = 0.4

_ENGLISH_WORD_RE = re.compile(r"[A-Za-z]{3,}")
_PAGE_HEADING_RE = re.compile(r"^## Page \d+$", re.MULTILINE)
_BLOCK_SEPARATOR_RE = re.compile(r"\n{2,}")


@dataclass(frozen=True, slots=True)
class EnglishFilterResult:
    """Filtered markdown plus the document-level English flag."""

    markdown: str
    is_english: bool
    dropped_blocks: int


def ethiopic_ratio(text: str) -> float:
    """Fraction of non-whitespace codepoints in the Ethiopic block."""
    total = sum(1 for ch in text if not ch.isspace())
    if total == 0:
        return 0.0
    ethiopic = sum(1 for ch in text if ETHIOPIC_FIRST <= ord(ch) <= ETHIOPIC_LAST)
    return ethiopic / total


def english_share(text: str) -> float:
    """Fraction of non-whitespace characters in words of three letters or more."""
    total = sum(1 for ch in text if not ch.isspace())
    words = sum(len(word) for word in _ENGLISH_WORD_RE.findall(text))
    return words / total if total else 0.0


def readable_text(markdown_text: str) -> str:
    """The lines a person can read, in English or Amharic, each of them once.

    Without the title and page headings that extraction adds. A watermark or an advert
    on every page counts as one line.
    """
    _, _, body = _PAGE_HEADING_RE.sub("\f", markdown_text).partition("\f")
    lines = (line.strip() for line in (body or markdown_text).splitlines())
    return "\n".join(
        line
        for line in dict.fromkeys(lines)
        if english_share(line) + ethiopic_ratio(line) >= MIN_READABLE_SHARE
    )


def without_amharic_lines(text: str) -> str:
    """The English lines of a law printed in both languages.

    The text comes back whole if it says nothing in English.
    """
    lines = text.splitlines()
    kept = "\n".join(line for line in lines if ethiopic_ratio(line) <= DROP_BLOCK_RATIO)
    return kept if has_english(kept) else text


def lacks_text_layer(markdown_text: str) -> bool:
    """Whether a PDF's extracted text says next to nothing for its number of pages.

    Such a file is a scan whose pages still carry a watermark or page numbers, or it
    uses a font from before Unicode. OCR reads both.
    """
    pages = len(_PAGE_HEADING_RE.findall(markdown_text))
    readable = len(readable_text(markdown_text))
    return pages > 0 and readable < MIN_READABLE_PER_PAGE * pages


def has_english(text: str) -> bool:
    """Whether a passage holds enough English for a question to find it.

    Amharic in the fonts from before Unicode is made of Latin characters, so
    ``ethiopic_ratio`` does not see it. Rows of bare figures fail too.
    """
    return english_share(text) >= MIN_ENGLISH_SHARE


def filter_english_blocks(markdown_text: str | None) -> EnglishFilterResult:
    """Strip Ethiopic-majority blocks; flag documents that are not English.

    Blocks are split at double-newline boundaries, which in practice align
    with section breaks in bilingual government documents (D4). When no
    block is dropped the input is returned byte-identical — English-only
    documents must pass through unchanged.
    """
    if not markdown_text:
        return EnglishFilterResult(markdown="", is_english=True, dropped_blocks=0)

    kept: list[str] = []
    dropped = 0
    for block in _BLOCK_SEPARATOR_RE.split(markdown_text):
        if block.strip() and ethiopic_ratio(block) > DROP_BLOCK_RATIO:
            dropped += 1
            continue
        if block.strip():
            kept.append(block)

    is_english = ethiopic_ratio(markdown_text) <= NON_ENGLISH_RATIO

    if dropped == 0:
        return EnglishFilterResult(
            markdown=markdown_text, is_english=is_english, dropped_blocks=0
        )

    return EnglishFilterResult(
        markdown="\n\n".join(kept), is_english=is_english, dropped_blocks=dropped
    )
