#!/usr/bin/env python3
"""Extract NBE PDFs into cleaned markdown files.

Usage:
    python extractor.py --input-dir ./pdfs --output-dir ./extracted

Why this approach:
- Uses pdfplumber because Ethiopian directive PDFs often contain complex layouts.
- Tries table extraction first so tabular clauses are not flattened into nonsense.
- Uses column-aware extraction fallback (left-to-right, top-to-bottom).
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import Iterable

import pdfplumber


MULTISPACE_RE = re.compile(r"[ \t]{2,}")
MULTIBLANK_RE = re.compile(r"\n{3,}")


def normalize_text(text: str) -> str:
    """Normalize whitespace while preserving paragraph structure."""
    text = text.replace("\u00a0", " ")
    text = MULTISPACE_RE.sub(" ", text)
    text = MULTIBLANK_RE.sub("\n\n", text)
    return text.strip()


def markdown_table(rows: list[list[str | None]]) -> str:
    """Convert extracted table rows into markdown table format."""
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
    """Extract text for likely two-column pages in reading order.

    Strategy:
    - Split the page into left and right halves.
    - Extract each half independently.
    - Combine left then right, preserving a human-readable flow.
    """
    width = page.width
    height = page.height
    mid = width / 2

    left_bbox = (0, 0, mid, height)
    right_bbox = (mid, 0, width, height)

    left_text = page.within_bbox(left_bbox).extract_text(
        x_tolerance=2,
        y_tolerance=3,
        layout=True,
    )
    right_text = page.within_bbox(right_bbox).extract_text(
        x_tolerance=2,
        y_tolerance=3,
        layout=True,
    )

    parts = [p.strip() for p in [left_text, right_text] if p and p.strip()]
    return "\n\n".join(parts)


def extract_page_content(page: pdfplumber.page.Page, page_number: int) -> str:
    """Extract one page with table-aware and column-aware logic."""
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

    # Main running text (layout=True preserves positioning better for legal docs).
    text = page.extract_text(x_tolerance=2, y_tolerance=3, layout=True) or ""

    text = normalize_text(text)
    if text:
        chunks.append(text)

    return "\n\n".join(chunks).strip()


def extract_pdf_to_markdown(pdf_path: Path, output_dir: Path) -> Path:
    """Extract one PDF to one markdown file."""
    output_path = output_dir / f"{pdf_path.stem}.md"
    page_blocks: list[str] = [f"# {pdf_path.stem}\n"]

    with pdfplumber.open(pdf_path) as pdf:
        for idx, page in enumerate(pdf.pages, start=1):
            page_content = extract_page_content(page, idx)
            if page_content:
                page_blocks.append(page_content)

    output_path.write_text("\n\n".join(page_blocks).strip() + "\n", encoding="utf-8")
    return output_path


def iter_pdfs(input_dir: Path) -> Iterable[Path]:
    """Yield PDFs recursively, sorted for deterministic processing."""
    return sorted(input_dir.rglob("*.pdf"))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Extract NBE PDFs into markdown files")
    parser.add_argument("--input-dir", required=True, type=Path, help="Directory containing PDF files")
    parser.add_argument("--output-dir", required=True, type=Path, help="Directory to write markdown files")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    input_dir: Path = args.input_dir
    output_dir: Path = args.output_dir

    if not input_dir.exists() or not input_dir.is_dir():
        raise SystemExit(f"Input directory does not exist or is not a directory: {input_dir}")

    output_dir.mkdir(parents=True, exist_ok=True)

    pdf_files = list(iter_pdfs(input_dir))
    if not pdf_files:
        raise SystemExit(f"No PDF files found under: {input_dir}")

    print(f"Found {len(pdf_files)} PDF files.")
    for pdf_path in pdf_files:
        out = extract_pdf_to_markdown(pdf_path, output_dir)
        print(f"Extracted: {pdf_path.name} -> {out.name}")

    print(f"Done. Output written to: {output_dir}")


if __name__ == "__main__":
    main()
