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
from collections.abc import Iterable
from pathlib import Path

import fitz
from pymupdf4llm.helpers import pymupdf_rag

from documents.services.errors import NotADocumentError
from documents.services.language_filter import lacks_text_layer

MULTISPACE_RE = re.compile(r"[ \t]{2,}")
MULTIBLANK_RE = re.compile(r"\n{3,}")


def normalize_text(text: str) -> str:
    text = text.replace("\u00a0", " ")
    text = text.replace("\ufffd", "")
    text = MULTISPACE_RE.sub(" ", text)
    text = MULTIBLANK_RE.sub("\n\n", text)
    return text.strip()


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


def pages_to_markdown(title: str, page_texts: Iterable[str]) -> str:
    """Join page texts, in order, under numbered headings; "" when all are blank."""
    page_blocks: list[str] = []
    for page_number, text in enumerate(page_texts, start=1):
        page_text = cleanup_markdown(text)
        if page_text:
            page_blocks.append(f"## Page {page_number}\n\n{page_text}")

    if not page_blocks:
        # No text layer at all (scanned PDF). Return "" — not a heading
        # skeleton — so the document is stored as "attempted, no text".
        return ""

    return cleanup_markdown("\n\n".join([f"# {title}\n", *page_blocks]))


def _extract_pdf(pdf: fitz.Document, title: str) -> str:
    """Shared extraction logic for both file and bytes entry points."""
    page_chunks = pymupdf_rag.to_markdown(
        pdf,
        page_chunks=True,
        ignore_images=True,
        ignore_graphics=True,
        force_text=True,
        table_strategy="lines_strict",
    )

    # One entry per page, in order. The library's own number changed its base
    # between releases, which once put every page label one too high.
    markdown = pages_to_markdown(
        title, (chunk.get("text", "") for chunk in page_chunks)
    )
    # "" sends it to OCR.
    return "" if lacks_text_layer(markdown) else markdown


def extract_pdf_to_text(pdf_path: Path | str, title: str | None = None) -> str:
    """Extract a PDF file from disk and return markdown as a string."""
    path = Path(pdf_path)
    try:
        pdf = fitz.open(path)
    except fitz.FileDataError as exc:
        raise NotADocumentError(f"damaged file: {exc}") from exc
    with pdf:
        return _extract_pdf(pdf, title or path.stem)


def extract_bytes_to_text(pdf_bytes: bytes, title: str = "document") -> str:
    """Extract a PDF from in-memory bytes and return markdown as a string."""
    with fitz.open(stream=pdf_bytes, filetype="pdf") as pdf:
        return _extract_pdf(pdf, title)
