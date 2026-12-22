"""Read scanned PDFs, which have no text layer, with Tesseract.

A page is read in English first. An Amharic page read that way is gibberish that
the English filter would keep, but Tesseract is visibly unsure of it; such a page is
read again with Amharic added, and then dropped like any other Amharic text (D4).
Adding Amharic to every page would be simpler, but turns "SBB/97" into "588/97".
"""

from __future__ import annotations

import csv
import logging
import os
import re
import shutil
import subprocess
from collections.abc import Collection, Iterable
from itertools import groupby
from pathlib import Path
from typing import NamedTuple

import fitz

from documents.services.extractor import pages_to_markdown

logger = logging.getLogger(__name__)

DPI = 200
# Newspaper pages are larger than A4; this keeps their image in a small dyno's memory.
MAX_SIDE_PIXELS = 4000
PAGE_TIMEOUT_SECONDS = 120
# Mean word confidence on real NBE and ECMA scans: English pages 84-96, Amharic
# pages read as English 24-66, and read with Amharic 82-95.
SURE_PAGE_CONFIDENCE = 80
CLEARLY_BETTER = 10
# Stamps, dotted lines, letterheads and page decorations score below these.
MIN_WORD_CONFIDENCE = 40
MIN_LINE_CONFIDENCE = 60


class Word(NamedTuple):
    paragraph: tuple[str, str]
    line: str
    confidence: float
    text: str


def is_available() -> bool:
    return shutil.which("tesseract") is not None


def words_from_tsv(tsv: str) -> list[Word]:
    rows = csv.DictReader(tsv.splitlines(), delimiter="\t", quoting=csv.QUOTE_NONE)
    return [
        Word(
            paragraph=(row["block_num"], row["par_num"]),
            line=row["line_num"],
            confidence=float(row["conf"]),
            text=row["text"].strip(),
        )
        for row in rows
        if (row["text"] or "").strip()
    ]


def confidence(words: Collection[Word]) -> float:
    return sum(word.confidence for word in words) / len(words) if words else 0.0


def text_from_words(words: Iterable[Word]) -> str:
    """The words as lines and paragraphs, without what is probably noise."""
    # A doubtful number stays: a gap in "Articles 29(3), 31(1/a) and 53(2)" would
    # not be noticed, a misreading can be.
    readable = (
        word
        for word in words
        if word.confidence >= MIN_WORD_CONFIDENCE or re.search(r"\d", word.text)
    )
    paragraphs = []
    for _, paragraph in groupby(readable, key=lambda word: word.paragraph):
        lines = [list(line) for _, line in groupby(paragraph, key=lambda w: w.line)]
        text = "\n".join(
            " ".join(word.text for word in line)
            for line in lines
            if confidence(line) >= MIN_LINE_CONFIDENCE
        )
        if text:
            paragraphs.append(text)
    return "\n\n".join(paragraphs)


def _recognize(image: bytes, dpi: int, languages: str) -> list[Word]:
    command = ["tesseract", "stdin", "stdout", "-l", languages, "--dpi", str(dpi)]
    # Mode 1 turns pages that were scanned upside down.
    command += ["--psm", "1", "-c", "tessedit_create_tsv=1"]
    command += ["-c", "tessedit_create_txt=0"]
    result = subprocess.run(
        command,
        input=image,
        capture_output=True,
        check=True,
        timeout=PAGE_TIMEOUT_SECONDS,
        # One thread: more do not help on a one-core dyno.
        env={**os.environ, "OMP_THREAD_LIMIT": "1"},
    )
    return words_from_tsv(result.stdout.decode("utf-8", errors="replace"))


def _read_page(page: fitz.Page) -> str:
    longest_side = max(page.rect.width, page.rect.height) or 1
    dpi = min(DPI, int(MAX_SIDE_PIXELS * 72 / longest_side))
    image = page.get_pixmap(dpi=dpi, colorspace=fitz.csGRAY).tobytes("png")
    # MuPDF keeps up to 256 MB of decoded page images, half of a small dyno.
    fitz.TOOLS.store_shrink(100)
    try:
        words = _recognize(image, dpi, "eng")
        if words and confidence(words) < SURE_PAGE_CONFIDENCE:
            with_amharic = _recognize(image, dpi, "eng+amh")
            if confidence(with_amharic) >= confidence(words) + CLEARLY_BETTER:
                words = with_amharic
    except subprocess.TimeoutExpired:
        logger.warning("OCR gave up on page %d", (page.number or 0) + 1)
        return ""
    return text_from_words(words)


def ocr_pdf(pdf_path: Path | str, title: str) -> str:
    """The text of a scanned PDF as Markdown, or "" when no page has any."""
    with fitz.open(pdf_path) as pdf:
        return pages_to_markdown(title, (_read_page(page) for page in pdf))
