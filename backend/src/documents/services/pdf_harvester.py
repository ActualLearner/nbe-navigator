from __future__ import annotations

import logging
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from documents.models import Document
from documents.scraper_config import PDF_HARVEST_SEEDS, PdfSeed

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT_SECONDS = 30
INTER_REQUEST_DELAY = 1.5
UPLOAD_PATH_RE = re.compile(r"/uploads/(?P<year>\d{4})/(?P<month>\d{2})/")

# NBE website sometimes uses /files/<slug>/ detail pages
FILES_DETAIL_RE = re.compile(r"^https?://nbe\.gov\.et/files/[^/]+/?$")


@dataclass(frozen=True, slots=True)
class DiscoveredPdf:
    source_url: str
    title: str
    category: str
    source_page: str
    upload_year: int | None
    upload_month: int | None


@dataclass(slots=True)
class PdfHarvestSummary:
    pages_visited: int = 0
    pdf_links_found: int = 0
    documents_created: int = 0
    duplicates_skipped: int = 0
    errors: list[str] = field(default_factory=list)


def build_requests_session() -> requests.Session:
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": "nbe-navigator/1.0 (+https://github.com/your-username/nbe-navigator)"
        }
    )
    return session


def format_bytes(size: int | None) -> str:
    if size is None:
        return "unknown size"

    units = ["B", "KB", "MB", "GB", "TB"]
    value = float(size)
    for unit in units:
        if value < 1024.0 or unit == units[-1]:
            if unit == "B":
                return f"{int(value)} {unit}"
            return f"{value:.1f} {unit}"
        value /= 1024.0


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


def extract_upload_path_date(url: str) -> tuple[int | None, int | None]:
    match = UPLOAD_PATH_RE.search(urlparse(url).path)
    if not match:
        return None, None
    return int(match.group("year")), int(match.group("month"))


def is_pdf_link(href: str) -> bool:
    return urlparse(href).path.lower().endswith(".pdf")


def discover_pdf_links(
    html: str, page_url: str, category: str
) -> tuple[list[DiscoveredPdf], list[tuple[str, str]]]:
    """
    Returns:
      - direct_pdfs: DiscoveredPdf items for links pointing straight at a .pdf
      - detail_pages: (absolute_url, link_text) for /files/<slug>/ detail pages
        that need a second fetch to find their embedded PDF.
    """
    soup = BeautifulSoup(html, "html.parser")
    direct_pdfs: list[DiscoveredPdf] = []
    detail_pages: list[tuple[str, str]] = []
    seen_urls: set[str] = set()

    for anchor in soup.find_all("a", href=True):
        absolute_url = urljoin(page_url, anchor["href"].strip())
        if absolute_url in seen_urls:
            continue
        seen_urls.add(absolute_url)

        link_text = " ".join(anchor.get_text(" ", strip=True).split())

        if is_pdf_link(absolute_url):
            title = link_text or Path(urlparse(absolute_url).path).name
            upload_year, upload_month = extract_upload_path_date(absolute_url)
            direct_pdfs.append(
                DiscoveredPdf(
                    source_url=absolute_url,
                    title=title,
                    category=category,
                    source_page=page_url,
                    upload_year=upload_year,
                    upload_month=upload_month,
                )
            )
        elif FILES_DETAIL_RE.match(absolute_url):
            detail_pages.append((absolute_url, link_text))

    return direct_pdfs, detail_pages


def pdf_from_detail_page(
    detail_url: str,
    link_text: str,
    category: str,
    *,
    session: requests.Session,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
) -> DiscoveredPdf | None:
    """
    Fetch a /files/<slug>/ detail page and return the first PDF link found
    inside it, or None if no PDF is present.
    """
    try:
        time.sleep(INTER_REQUEST_DELAY)
        resp = session.get(detail_url, timeout=timeout)
        resp.raise_for_status()
    except requests.RequestException:
        logger.warning("Failed to fetch detail page %s", detail_url, exc_info=True)
        return None

    soup = BeautifulSoup(resp.text, "html.parser")

    for anchor in soup.find_all("a", href=True):
        href = urljoin(detail_url, anchor["href"].strip())
        if is_pdf_link(href):
            anchor_text = " ".join(anchor.get_text(" ", strip=True).split())
            title = link_text or anchor_text or Path(urlparse(href).path).name
            upload_year, upload_month = extract_upload_path_date(href)
            return DiscoveredPdf(
                source_url=href,
                title=title,
                category=category,
                source_page=detail_url,
                upload_year=upload_year,
                upload_month=upload_month,
            )

    return None

def _worker_pdf_path() -> Path:
    """One fixed temp path per worker process. Collisions between workers
    are impossible; a leftover file from a prior crash will raise on open."""
    return Path(f"/tmp/nbe_pdf_worker_{os.getpid()}.pdf")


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
    pdf_path = _worker_pdf_path()

    if pdf_path.exists():
        raise RuntimeError(
            f"Temp PDF {pdf_path} already exists — previous download was not "
            f"cleaned up. Check for extraction errors on this worker."
        )

    try:
        with http.get(pdf_url, timeout=timeout, stream=True) as response:
            response.raise_for_status()
            progress = _progress_label(label, position, total)
            content_length = response.headers.get("Content-Length")
            expected_size = format_bytes(int(content_length)) if content_length and content_length.isdigit() else "unknown size"
            logger.info("Downloading %s (%s, current RAM: %s)", progress, expected_size, format_system_memory_usage())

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
    except Exception:
        try:
            pdf_path.unlink()
        except FileNotFoundError:
            pass
        raise

    return pdf_path

def register_document(pdf: DiscoveredPdf) -> tuple[Document, bool]:
    """
    Create or update a Document record keyed on source_url.

    Returns (document, created).  Does NOT download bytes — the caller
    decides whether a download is needed based on the returned flags.
    """
    document, created = Document.objects.get_or_create(
        source_url=pdf.source_url,
        defaults={
            "filename": Path(urlparse(pdf.source_url).path).name,
            "title": pdf.title,
            "source_page": pdf.source_page,
            "category": pdf.category,
            "upload_year": pdf.upload_year,
            "upload_month": pdf.upload_month,
        },
    )

    if not created:
        # Keep metadata fresh without resetting embedded status.
        updates: list[str] = []
        if pdf.title and document.title != pdf.title:
            document.title = pdf.title
            updates.append("title")
        if pdf.source_page and document.source_page != pdf.source_page:
            document.source_page = pdf.source_page
            updates.append("source_page")
        if pdf.category and document.category != pdf.category:
            document.category = pdf.category
            updates.append("category")
        if updates:
            document.save(update_fields=[*updates, "updated_at"])

    return document, created


def harvest_pdf_seed(
    seed: PdfSeed,
    *,
    session: requests.Session | None = None,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
) -> tuple[PdfHarvestSummary, list[tuple[Document, Path]]]:
    """
    Scrape one seed page, register Document records, and download bytes only
    for documents that have not yet been embedded.

    Returns a summary and a list of (Document, pdf_path) pairs ready for
    the extract → embed pipeline.
    """
    http = session or build_requests_session()
    summary = PdfHarvestSummary()
    pending: list[tuple[Document, Path]] = []

    response = http.get(seed.url, timeout=timeout)
    response.raise_for_status()
    summary.pages_visited += 1

    direct_pdfs, detail_pages = discover_pdf_links(
        response.text, seed.url, seed.category
    )

    for detail_url, link_text in detail_pages:
        summary.pages_visited += 1
        pdf = pdf_from_detail_page(
            detail_url, link_text, seed.category, session=http, timeout=timeout
        )
        if pdf:
            direct_pdfs.append(pdf)
        else:
            logger.warning("No PDF found on detail page %s", detail_url)
            summary.errors.append(f"{detail_url}: no PDF found on detail page")

    summary.pdf_links_found += len(direct_pdfs)

    for pdf in direct_pdfs:
        document, created = register_document(pdf)

        if not created and document.embedded:
            summary.duplicates_skipped += 1
            continue

        try:
            time.sleep(INTER_REQUEST_DELAY)
            pdf_path = download_pdf_to_file(
                pdf.source_url, session=http, timeout=timeout
            )
        except requests.RequestException as exc:
            logger.warning("Failed to download PDF %s", pdf.source_url, exc_info=True)
            summary.errors.append(f"{pdf.source_url}: {exc}")
            continue

        pending.append((document, pdf_path))
        if created:
            summary.documents_created += 1

    return summary, pending


def harvest_configured_pdf_documents(
    *,
    seeds: tuple[PdfSeed, ...] = PDF_HARVEST_SEEDS,
    session: requests.Session | None = None,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
) -> tuple[PdfHarvestSummary, list[tuple[Document, Path]]]:
    """
    Harvest all configured seeds.

    Returns an aggregated summary and the full list of (Document, pdf_path)
    pairs that need to be extracted and embedded.
    """
    http = session or build_requests_session()
    total_summary = PdfHarvestSummary()
    all_pending: list[tuple[Document, Path]] = []

    for seed in seeds:
        try:
            summary, pending = harvest_pdf_seed(seed, session=http, timeout=timeout)
        except requests.RequestException as exc:
            logger.warning("Failed to harvest seed %s", seed.url, exc_info=True)
            total_summary.errors.append(f"{seed.url}: {exc}")
            continue

        total_summary.pages_visited += summary.pages_visited
        total_summary.pdf_links_found += summary.pdf_links_found
        total_summary.documents_created += summary.documents_created
        total_summary.duplicates_skipped += summary.duplicates_skipped
        total_summary.errors.extend(summary.errors)
        all_pending.extend(pending)

    return total_summary, all_pending
