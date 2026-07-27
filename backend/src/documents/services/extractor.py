"""
Extract NBE PDFs into cleaned markdown text.

Two entry points:
    extract_pdf_to_text(pdf_path: Path) -> str   — from a file on disk (ETL use)
    extract_bytes_to_text(pdf_bytes: bytes) -> str
        — from in-memory bytes (compatibility)

Why pymupdf4llm:
  It is materially lighter than pdfplumber/pdfminer on this document class,
  while still preserving enough table and layout structure for RAG ingestion.
"""

from __future__ import annotations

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
NOISE_ONLY_RE = re.compile(r"^[•\-–—*]+$")
MARKDOWN_BOLD_RE = re.compile(r"\*\*")
HTML_BREAK_RE = re.compile(r"<br\s*/?>", re.IGNORECASE)
WHITESPACE_RE = re.compile(r"[ \t]+")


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


def _clean_block(text: str) -> list[str]:
    lines: list[str] = []
    for raw_line in text.splitlines():
        line = _basic_clean_line(raw_line)
        if not line:
            continue
        if PAGE_SEPARATOR_RE.match(line):
            continue
        if PICTURE_PLACEHOLDER_RE.match(line):
            continue
        if PICTURE_TEXT_MARKER_RE.match(line):
            continue
        if NOISE_ONLY_RE.match(line):
            continue
        lines.append(line)
    return lines


def cleanup_markdown(markdown_text: str) -> str:
    """Normalize extracted markdown for RAG ingestion."""
    normalized_text = markdown_text.replace("\r\n", "\n").replace("\r", "\n")
    normalized_text = normalized_text.replace("<br>", "\n")
    return normalize_text(normalized_text)


HEADING_LINE_RE = re.compile(r"^#{1,6}\s")


def markdown_has_content(markdown_text: str | None) -> bool:
    """True when the markdown holds real text beyond title/page headings.

    Scanned (image-only) PDFs have no text layer, so extraction yields just a
    skeleton of headings — which the document page renders as "Page 1" with no
    body. Those documents should be treated as having no extracted text.
    """
    if not markdown_text:
        return False
    return any(
        stripped and not HEADING_LINE_RE.match(stripped)
        for stripped in (line.strip() for line in markdown_text.splitlines())
    )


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

    page_blocks: list[str] = []
    for chunk in page_chunks:
        page_number = int(chunk["metadata"]["page"]) + 1
        page_text = cleanup_markdown(chunk.get("text", ""))
        if page_text:
            page_blocks.append(f"## Page {page_number}\n\n{page_text.strip()}")

    if not page_blocks:
        # No text layer at all (scanned PDF). Return "" — not a heading
        # skeleton — so the document is stored as "attempted, no text".
        return ""

    return cleanup_markdown("\n\n".join([f"# {title}\n", *page_blocks]))


def extract_pdf_to_text(pdf_path: Path | str, title: str | None = None) -> str:
    """Extract a PDF file from disk and return markdown as a string."""
    path = Path(pdf_path)
    with fitz.open(path) as pdf:
        return _extract_pdf(pdf, title or path.stem)


def extract_bytes_to_text(pdf_bytes: bytes, title: str = "document") -> str:
    """Extract a PDF from in-memory bytes and return markdown as a string."""
    with fitz.open(stream=pdf_bytes, filetype="pdf") as pdf:
        return _extract_pdf(pdf, title)
