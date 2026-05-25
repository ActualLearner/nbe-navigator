"""
Extract NBE PDFs into cleaned markdown text.

Two entry points:
    extract_pdf_to_text(pdf_path: Path) -> str   — from a file on disk (ETL use)
    extract_bytes_to_text(pdf_bytes: bytes) -> str — from in-memory bytes (compatibility)

Why pdfplumber:
  Ethiopian directive PDFs often contain complex layouts and tables.
  pdfplumber handles table extraction and column-aware reading better than
  simpler text extractors.
"""

from __future__ import annotations

import re
from pathlib import Path

import io

import pdfplumber


MULTISPACE_RE = re.compile(r"[ \t]{2,}")
MULTIBLANK_RE = re.compile(r"\n{3,}")


def normalize_text(text: str) -> str:
    text = text.replace("\u00a0", " ")
    text = MULTISPACE_RE.sub(" ", text)
    text = MULTIBLANK_RE.sub("\n\n", text)
    return text.strip()


def markdown_table(rows: list[list[str | None]]) -> str:
    cleaned_rows: list[list[str]] = []
    for row in rows:
        cleaned = [(cell or "").strip().replace("\n", " ") for cell in row]
        if any(cleaned):
            cleaned_rows.append(cleaned)

    if not cleaned_rows:
        return ""

    max_cols = max(len(row) for row in cleaned_rows)
    normalized_rows = [row + [""] * (max_cols - len(row)) for row in cleaned_rows]

    header = normalized_rows[0]
    separator = ["---"] * max_cols
    body = normalized_rows[1:] if len(normalized_rows) > 1 else []

    lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join(separator) + " |",
    ]
    lines.extend("| " + " | ".join(row) + " |" for row in body)
    return "\n".join(lines)


def extract_columns_text(page: pdfplumber.page.Page) -> str:
    width = page.width
    height = page.height
    mid = width / 2

    left_text = page.within_bbox((0, 0, mid, height)).extract_text(
        x_tolerance=2, y_tolerance=3, layout=True
    )
    right_text = page.within_bbox((mid, 0, width, height)).extract_text(
        x_tolerance=2, y_tolerance=3, layout=True
    )

    parts = [p.strip() for p in [left_text, right_text] if p and p.strip()]
    return "\n\n".join(parts)


def extract_page_content(page: pdfplumber.page.Page, page_number: int) -> str:
    chunks: list[str] = [f"## Page {page_number}\n"]

    tables = page.extract_tables(
        table_settings={
            "vertical_strategy": "lines",
            "horizontal_strategy": "lines",
            "intersection_tolerance": 5,
            "snap_tolerance": 3,
            "join_tolerance": 3,
        }
    )

    for i, table in enumerate(tables, start=1):
        md_tbl = markdown_table(table)
        if md_tbl:
            chunks.append(f"### Table {i}\n\n{md_tbl}\n")

    text = normalize_text(
        page.extract_text(x_tolerance=2, y_tolerance=3, layout=True) or ""
    )
    if text:
        chunks.append(text)

    return "\n\n".join(chunks).strip()


def _extract_pdf(pdf: pdfplumber.PDF, title: str) -> str:
    """Shared extraction logic for both file and bytes entry points."""
    page_blocks: list[str] = [f"# {title}\n"]
    for idx, page in enumerate(pdf.pages, start=1):
        content = extract_page_content(page, idx)
        if content:
            page_blocks.append(content)
    return "\n\n".join(page_blocks).strip() + "\n"


def extract_pdf_to_text(pdf_path: Path | str, title: str | None = None) -> str:
    """Extract a PDF file from disk and return markdown as a string."""
    path = Path(pdf_path)
    with pdfplumber.open(path) as pdf:
        return _extract_pdf(pdf, title or path.stem)


def extract_bytes_to_text(pdf_bytes: bytes, title: str = "document") -> str:
    """Extract a PDF from in-memory bytes and return markdown as a string."""
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        return _extract_pdf(pdf, title)
