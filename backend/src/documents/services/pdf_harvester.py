"""Pipeline helpers for harvesting — registration and PDF downloads.

Discovery (listing-page walking, pagination, detail-page following) lives in
``documents.connectors``; this module holds the shared pipeline steps that
turn discovered items into registered :class:`~documents.models.Document`
rows and downloaded files.
"""

from __future__ import annotations

import logging
import os
import tempfile
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

import requests

from documents.connectors.base import (
    DEFAULT_TIMEOUT_SECONDS,
    DiscoveredItem,
    build_requests_session,
)
from documents.models import Document, Source
from documents.services.errors import NotADocumentError
from documents.services.titles import readable_title

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class HarvestSummary:
    pages_visited: int = 0
    pdf_links_found: int = 0
    documents_created: int = 0
    duplicates_skipped: int = 0
    extracted: int = 0
    # Documents flagged english_extracted=False by the language filter
    # (#69, D4/D5): >90% Ethiopic, excluded from embedding.
    non_english: int = 0
    # Downloads skipped because the document is inside its fetch backoff.
    backed_off: int = 0
    errors: list[str] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class PendingItem:
    document: Document
    item: DiscoveredItem
    is_new: bool = False


def format_bytes(size: int | None) -> str:
    if size is None:
        return "unknown size"

    units = ["B", "KB", "MB", "GB", "TB"]
    value = float(size)
    unit = units.pop(0)
    while value >= 1024.0 and units:
        value /= 1024.0
        unit = units.pop(0)
    return f"{int(value)} {unit}" if unit == "B" else f"{value:.1f} {unit}"


def _format_memory_bytes(size: int | None) -> str:
    return format_bytes(size)


def get_system_memory_usage() -> tuple[int | None, int | None]:
    """Return (used_bytes, total_bytes) from Linux /proc/meminfo if available."""
    meminfo_path = Path("/proc/meminfo")
    try:
        content = meminfo_path.read_text(encoding="utf-8")
    except OSError:
        return None, None

    values: dict[str, int] = {}
    for line in content.splitlines():
        if not line.startswith(("MemTotal:", "MemAvailable:")):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        key = parts[0].rstrip(":")
        try:
            values[key] = int(parts[1]) * 1024
        except ValueError:
            continue

    total = values.get("MemTotal")
    available = values.get("MemAvailable")
    if total is None or available is None:
        return None, total

    used = max(total - available, 0)
    return used, total


def format_system_memory_usage() -> str:
    used, total = get_system_memory_usage()
    if used is None or total is None:
        return "unknown"
    return f"{_format_memory_bytes(used)} / {_format_memory_bytes(total)}"


def _progress_label(label: str | None, position: int | None, total: int | None) -> str:
    if position is not None and total is not None:
        base = f"{position}/{total}"
        return f"{base} {label}" if label else base
    if label:
        return label
    return "document"


def encode_file_url(url: str) -> str:
    """Percent-encode non-ASCII characters in a file URL's path.

    MoR serves PDFs from paths containing double-encoded UTF-8 (mojibake);
    raw non-ASCII in a request URL breaks clients. Encoding is idempotent
    for already-clean ASCII URLs.
    """
    return urllib.parse.quote(url, safe=":/?&=%")


# A few institutions publish Word files, which are ZIP archives.
_WORD_FILE = b"PK\x03\x04"


def _is_document(path: Path) -> bool:
    """Tell a document from a web page or script, whatever its address says.

    Without this the reader opens an HTML page or a text file as well.
    """
    with path.open("rb") as handle:
        head = handle.read(1024)
    return b"%PDF-" in head or head.startswith(_WORD_FILE)


def download_pdf_to_file(
    pdf_url: str,
    *,
    session: requests.Session | None = None,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
    label: str | None = None,
    position: int | None = None,
    total: int | None = None,
) -> Path:
    http = session or build_requests_session()
    pdf_url = encode_file_url(pdf_url)
    fd, tmp_name = tempfile.mkstemp(prefix="nbe_pdf_", suffix=".pdf")
    os.close(fd)
    pdf_path = Path(tmp_name)

    try:
        with http.get(pdf_url, timeout=timeout, stream=True) as response:
            response.raise_for_status()
            progress = _progress_label(label, position, total)
            content_length = response.headers.get("Content-Length")
            expected_size = (
                format_bytes(int(content_length))
                if content_length and content_length.isdigit()
                else "unknown size"
            )
            logger.info(
                "Downloading %s (%s, current RAM: %s)",
                progress,
                expected_size,
                format_system_memory_usage(),
            )

            written = 0
            with pdf_path.open("wb") as handle:
                for chunk in response.iter_content(chunk_size=1024 * 64):
                    if chunk:
                        handle.write(chunk)
                        written += len(chunk)
            logger.info(
                "Downloaded %s (%s written) to %s",
                progress,
                format_bytes(written),
                pdf_path,
            )
        if not _is_document(pdf_path):
            raise NotADocumentError("neither a PDF nor a Word file")
    except Exception:
        try:
            pdf_path.unlink()
        except FileNotFoundError:
            pass
        raise

    return pdf_path


def register_document(
    item: DiscoveredItem, *, source: Source | None = None
) -> tuple[Document, bool]:
    """Create or update a Document record keyed on source_url.

    Returns (document, created).  Does NOT download bytes — the caller
    decides whether a download is needed based on the returned flags.
    """
    source = source or Source.objects.get(slug=Source.NBE_SLUG)
    # Filenames and titles are display metadata; percent-encoded URLs (MoR's
    # mojibake paths) can blow past the varchar limits — truncate defensively.
    filename = Path(urlparse(item.source_url).path).name[:255]
    title = readable_title(item.title or "", filename)[:255]
    document, created = Document.objects.without_text().get_or_create(
        source_url=item.source_url,
        defaults={
            "filename": filename,
            "title": title,
            "source": source,
            "doc_kind": item.doc_kind,
            "source_page": item.source_page,
            "category": item.category,
            "upload_year": item.upload_year,
            "upload_month": item.upload_month,
        },
    )

    if not created:
        # Keep metadata fresh without resetting embedded status.
        updates: list[str] = []
        if title and title != (document.original_title or document.title):
            # An Amharic title waits here for its translation (english_titles).
            document.title, document.original_title = title, ""
            updates += ["title", "original_title"]
        if item.source_page and document.source_page != item.source_page:
            document.source_page = item.source_page
            updates.append("source_page")
        if item.category and document.category != item.category:
            document.category = item.category
            updates.append("category")
        if updates:
            document.save(update_fields=[*updates, "updated_at"])

    return document, created
