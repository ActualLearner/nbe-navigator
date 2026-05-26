"""
Extract NBE PDFs into cleaned markdown text.

Two entry points:
    extract_pdf_to_text(pdf_path: Path) -> str   — from a file on disk (ETL use)
    extract_bytes_to_text(pdf_bytes: bytes) -> str — from in-memory bytes (compatibility)

Why pymupdf4llm:
  It is materially lighter than pdfplumber/pdfminer on this document class,
  while still preserving enough table and layout structure for RAG ingestion.
"""

from __future__ import annotations

from collections import Counter
import re
from pathlib import Path

import fitz
from pymupdf4llm.helpers import pymupdf_rag


MULTISPACE_RE = re.compile(r"[ \t]{2,}")
MULTIBLANK_RE = re.compile(r"\n{3,}")
PAGE_SEPARATOR_RE = re.compile(r"^--- end of page=\d+ ---$", re.IGNORECASE)
PICTURE_PLACEHOLDER_RE = re.compile(
    r"^==> picture .* intentionally omitted <==$", re.IGNORECASE
)
PICTURE_TEXT_MARKER_RE = re.compile(
    r"^----- (?:Start|End) of picture text -----$", re.IGNORECASE
)
PAGE_NUMBER_RE = re.compile(r"^(?:\d+|[IVXLCDM]+)$")
NOISE_ONLY_RE = re.compile(r"^[•\-–—*]+$")
MARKDOWN_BOLD_RE = re.compile(r"\*\*")
HTML_BREAK_RE = re.compile(r"<br\s*/?>", re.IGNORECASE)
WHITESPACE_RE = re.compile(r"[ \t]+")
ROMAN_SUFFIX_RE = re.compile(r"^[IVXLCDM]{1,5}$", re.IGNORECASE)


def normalize_text(text: str) -> str:
    text = text.replace("\u00a0", " ")
    text = text.replace("\ufffd", "")
    text = MULTISPACE_RE.sub(" ", text)
    text = MULTIBLANK_RE.sub("\n\n", text)
    return text.strip()


def _basic_clean_line(line: str) -> str:
    line = HTML_BREAK_RE.sub("\n", line)
    line = MARKDOWN_BOLD_RE.sub("", line)
    line = line.replace("\u00a0", " ")
    line = line.replace("\ufffd", "")
    line = WHITESPACE_RE.sub(" ", line)
    return line.strip()


def _strip_glued_page_suffix(line: str) -> str:
    """Remove TOC page markers whether they are glued to or separated from text."""
    tokens = line.split()
    if not tokens:
        return line

    last_token = tokens[-1]
    if (last_token.isdigit() or ROMAN_SUFFIX_RE.match(last_token)) and len(tokens) > 2:
        return " ".join(tokens[:-1]).rstrip()

    if len(tokens) == 2 and tokens[-1].isdigit() and len(tokens[0]) >= 6:
        return tokens[0].rstrip()

    if len(tokens) == 2 and ROMAN_SUFFIX_RE.match(tokens[-1]) and len(tokens[0]) >= 6:
        return tokens[0].rstrip()

    for suffix_length in range(min(5, len(last_token)), 0, -1):
        suffix = last_token[-suffix_length:]
        body = last_token[:-suffix_length]
        if not body:
            continue
        if not body[-1].isalnum():
            continue
        if body.endswith((".", ":", ";", ",", "-", "—", "–")):
            continue
        if suffix.isdigit():
            if len(tokens) == 1 and len(body) < 6:
                continue
            if len(tokens) == 2 and len(body) < 6:
                continue
        elif not ROMAN_SUFFIX_RE.match(suffix):
            continue
        elif len(tokens) == 1 and len(body) < 6:
            continue
        tokens[-1] = body
        return " ".join(tokens).rstrip()

    return line


def _clean_block(text: str) -> list[str]:
    lines: list[str] = []
    for raw_line in text.splitlines():
        line = _basic_clean_line(raw_line)
        line = _strip_glued_page_suffix(line)
        if not line:
            continue
        if PAGE_SEPARATOR_RE.match(line):
            continue
        if PICTURE_PLACEHOLDER_RE.match(line):
            continue
        if PICTURE_TEXT_MARKER_RE.match(line):
            continue
        if PAGE_NUMBER_RE.match(line):
            continue
        if NOISE_ONLY_RE.match(line):
            continue
        lines.append(line)
    return lines


def cleanup_markdown(markdown_text: str, *, title: str | None = None, page_count: int = 0) -> str:
    """Clean extracted markdown so it is better suited for RAG ingestion."""
    normalized_text = markdown_text.replace("\r\n", "\n").replace("\r", "\n")
    normalized_text = normalized_text.replace("<br>", "\n")

    lines = _clean_block(normalized_text)
    counts = Counter(lines)

    noise_threshold = max(5, page_count // 30) if page_count else 5
    title_variants = {
        _basic_clean_line(title) if title else "",
        _basic_clean_line(title or "").replace("#", ""),
    }
    title_variants.discard("")

    filtered: list[str] = []
    for line in lines:
        if line in title_variants:
            continue
        if counts[line] >= noise_threshold and len(line) <= 90:
            continue
        filtered.append(line)

    return normalize_text("\n".join(filtered)) + ("\n" if filtered else "")


def _extract_pdf(pdf: fitz.Document, title: str) -> str:
    """Shared extraction logic for both file and bytes entry points."""
    page_chunks = pymupdf_rag.to_markdown(
        pdf,
        page_chunks=True,
        ignore_images=True,
        ignore_graphics=True,
        force_text=True,
        table_strategy="lines_strict",
        page_separators=True,
    )

    page_blocks: list[str] = [f"# {title}\n"]
    for chunk in page_chunks:
        page_number = int(chunk["metadata"]["page"]) + 1
        page_text = cleanup_markdown(chunk.get("text", ""), page_count=1)
        if page_text:
            page_blocks.append(f"## Page {page_number}\n\n{page_text.strip()}")

    return cleanup_markdown("\n\n".join(page_blocks), title=title, page_count=len(page_chunks))


def extract_pdf_to_text(pdf_path: Path | str, title: str | None = None) -> str:
    """Extract a PDF file from disk and return markdown as a string."""
    path = Path(pdf_path)
    with fitz.open(path) as pdf:
        return _extract_pdf(pdf, title or path.stem)


def extract_bytes_to_text(pdf_bytes: bytes, title: str = "document") -> str:
    """Extract a PDF from in-memory bytes and return markdown as a string."""
    with fitz.open(stream=pdf_bytes, filetype="pdf") as pdf:
        return _extract_pdf(pdf, title)
