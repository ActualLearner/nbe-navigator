"""Connector framework — base classes and shared discovery helpers.

A connector is a Python class per source implementing
``discover() -> Iterable[DiscoveredItem]`` (D1, D8). Two base classes cover
the known site shapes; ``WordPressConnector`` (below) handles the
listing-page + pagination shape used by NBE, ESX, and ECMA.
"""

from __future__ import annotations

import logging
import re
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar, Iterable
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlsplit, urlunsplit

import requests
from bs4 import BeautifulSoup
from documents.models import Document, Source

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT_SECONDS = 30
INTER_REQUEST_DELAY = 1.5

# WordPress "Search & Filter Pro" pagination: appending ?sf_paged=N returns
# the next batch; past the final page the plugin renders this marker.
SF_PAGED_PARAM = "sf_paged"
NOTHING_FOUND_MARKER = "Nothing Found"
# Safety cap so a misbehaving page can never spin the harvester forever.
MAX_PAGES_PER_SEED = 50

UPLOAD_PATH_RE = re.compile(r"/uploads/(?P<year>\d{4})/(?P<month>\d{2})/")
# WordPress sites sometimes use /files/<slug>/ detail pages
FILES_DETAIL_RE = re.compile(r"^https?://nbe\.gov\.et/files/[^/]+/?$")

# NBE's WordPress theme appends a listing date ("December 31, 2025") inside
# anchor text with no separator (#94). It is a listing date, not necessarily
# the document's own date, so discovery strips it from the title and captures
# it as a low-confidence signal for parse_publication_date instead.
TRAILING_LISTING_DATE_RE = re.compile(
    r"[\s\-–—:,;.]*"
    r"(?P<listing_date>"
    r"(january|february|march|april|may|june|july"
    r"|august|september|october|november|december)"
    r"\s+\d{1,2}\s*,?\s+\d{4})"
    r"[\s.,;:)\]]*$",
    re.IGNORECASE,
)


def strip_listing_date(text: str) -> tuple[str, str | None]:
    """Split a trailing listing date off link text.

    Returns ``(clean_title, listing_date_or_None)``. The stripped date is a
    listing-date signal only — never stored as part of the title.
    """
    match = TRAILING_LISTING_DATE_RE.search(text)
    if not match:
        return text, None
    clean = text[: match.start()].rstrip(" \t-–—:,;.")
    return clean, match.group("listing_date")


@dataclass(frozen=True, slots=True)
class PdfSeed:
    category: str
    url: str


@dataclass(frozen=True, slots=True)
class HtmlPageSeed:
    """One configured informational page (#70, D3).

    Discovery is static — the URL, title, and category are declared here and
    the harvester fetches/extracts at extraction time.
    """

    url: str
    title: str
    category: str


@dataclass(frozen=True, slots=True)
class DiscoveredItem:
    source_url: str
    title: str
    category: str
    source_page: str
    upload_year: int | None
    upload_month: int | None
    doc_kind: str = Document.DocKind.FILE
    # Listing date stripped from the anchor text, if any (#94). A signal for
    # parse_publication_date — never the document's own date.
    listing_date: str | None = None


def build_requests_session() -> requests.Session:
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": (
                "nbe-navigator/1.0 " "(+https://github.com/your-username/nbe-navigator)"
            )
        }
    )
    return session


def extract_upload_path_date(url: str) -> tuple[int | None, int | None]:
    match = UPLOAD_PATH_RE.search(urlparse(url).path)
    if not match:
        return None, None
    return int(match.group("year")), int(match.group("month"))


def is_pdf_link(href: str) -> bool:
    return urlparse(href).path.lower().endswith(".pdf")


def seed_page_url(base_url: str, page: int) -> str:
    """Return the URL for a given Search & Filter Pro result page.

    Page 1 is the bare seed URL (so non-paginated pages behave exactly as
    before); later pages append ?sf_paged=N, preserving any existing query.
    """
    if page <= 1:
        return base_url
    parts = urlsplit(base_url)
    query = dict(parse_qsl(parts.query))
    query[SF_PAGED_PARAM] = str(page)
    return urlunsplit(parts._replace(query=urlencode(query)))


def discover_pdf_links(
    html: str, page_url: str, category: str
) -> tuple[list[DiscoveredItem], list[tuple[str, str]]]:
    """Parse a listing page.

    Returns:
      - direct_pdfs: DiscoveredItem objects for links pointing straight at a
        .pdf
      - detail_pages: (absolute_url, link_text) for /files/<slug>/ detail
        pages that need a second fetch to find their embedded PDF.
    """
    soup = BeautifulSoup(html, "html.parser")
    direct_pdfs: list[DiscoveredItem] = []
    detail_pages: list[tuple[str, str]] = []
    seen_urls: set[str] = set()

    for anchor in soup.find_all("a", href=True):
        absolute_url = urljoin(page_url, anchor["href"].strip())
        if absolute_url in seen_urls:
            continue
        seen_urls.add(absolute_url)

        link_text = " ".join(anchor.get_text(" ", strip=True).split())

        if is_pdf_link(absolute_url):
            title_text = link_text or Path(urlparse(absolute_url).path).name
            title, listing_date = strip_listing_date(title_text)
            title = title or Path(urlparse(absolute_url).path).name
            upload_year, upload_month = extract_upload_path_date(absolute_url)
            direct_pdfs.append(
                DiscoveredItem(
                    source_url=absolute_url,
                    title=title,
                    category=category,
                    source_page=page_url,
                    upload_year=upload_year,
                    upload_month=upload_month,
                    listing_date=listing_date,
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
) -> DiscoveredItem | None:
    """Fetch a /files/<slug>/ detail page and return its first PDF link."""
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
            title_text = link_text or anchor_text or Path(urlparse(href).path).name
            title, listing_date = strip_listing_date(title_text)
            title = title or Path(urlparse(href).path).name
            upload_year, upload_month = extract_upload_path_date(href)
            return DiscoveredItem(
                source_url=href,
                title=title,
                category=category,
                source_page=detail_url,
                upload_year=upload_year,
                upload_month=upload_month,
                listing_date=listing_date,
            )

    return None


class Connector(ABC):
    """Base class for all source connectors.

    Each connector knows its own ``slug``; the pipeline uses it to look up
    the matching :class:`~documents.models.Source` row so every discovered
    document is tagged to its institution (D1). Discovery stats are kept on
    the instance (``pages_visited``, ``errors``) so the pipeline can report
    them without the registry knowing which strategy ran.

    A source may register several connectors under one slug (e.g. NBE's PDF
    listing connector plus its informational HTML pages connector, #70).
    """

    slug: ClassVar[str] = ""

    def __init__(
        self,
        *,
        session: requests.Session | None = None,
        timeout: int = DEFAULT_TIMEOUT_SECONDS,
    ):
        self.session = session or build_requests_session()
        self.timeout = timeout
        self.pages_visited = 0
        self.errors: list[str] = []

    @property
    def source(self) -> Source:
        return Source.objects.get(slug=self.slug)

    @abstractmethod
    def discover(self) -> Iterable[DiscoveredItem]:
        """Yield every document this source currently lists."""


class WordPressConnector(Connector):
    """Base class for WordPress listing pages (NBE, ESX, ECMA).

    Subclasses override ``seeds`` (and optionally selectors) only. Discovery
    walks each seed across its Search & Filter Pro result pages and follows
    /files/<slug>/ detail pages; registration is the pipeline's job.
    """

    seeds: ClassVar[tuple[PdfSeed, ...]] = ()
    max_pages: ClassVar[int] = MAX_PAGES_PER_SEED

    def discover(self) -> Iterable[DiscoveredItem]:
        self.pages_visited = 0
        self.errors = []
        for seed in self.seeds:
            yield from self._discover_seed(seed)

    def _discover_seed(self, seed: PdfSeed) -> Iterable[DiscoveredItem]:
        direct_pdfs: list[DiscoveredItem] = []
        detail_pages: list[tuple[str, str]] = []
        seen_pdf_urls: set[str] = set()
        seen_detail_urls: set[str] = set()

        for page in range(1, self.max_pages + 1):
            page_url = seed_page_url(seed.url, page)
            if page > 1:
                time.sleep(INTER_REQUEST_DELAY)

            try:
                response = self.session.get(page_url, timeout=self.timeout)
                response.raise_for_status()
            except requests.RequestException as exc:
                logger.warning("Failed to fetch %s", page_url, exc_info=True)
                self.errors.append(f"{page_url}: {exc}")
                break

            self.pages_visited += 1

            if NOTHING_FOUND_MARKER in response.text:
                # Past the final page of a paginated category.
                break

            page_direct, page_detail = discover_pdf_links(
                response.text, page_url, seed.category
            )

            new_links = 0
            for pdf in page_direct:
                if pdf.source_url in seen_pdf_urls:
                    continue
                seen_pdf_urls.add(pdf.source_url)
                direct_pdfs.append(pdf)
                new_links += 1
            for detail_url, link_text in page_detail:
                if detail_url in seen_detail_urls:
                    continue
                seen_detail_urls.add(detail_url)
                detail_pages.append((detail_url, link_text))
                new_links += 1

            if new_links == 0:
                # An empty category, or a non-paginated page re-serving the
                # same content for ?sf_paged=N — nothing more to discover.
                break
        else:
            logger.warning(
                "Reached max_pages=%d while harvesting %s; stopping.",
                self.max_pages,
                seed.url,
            )
            self.errors.append(f"{seed.url}: hit max_pages={self.max_pages} cap")

        for detail_url, link_text in detail_pages:
            self.pages_visited += 1
            pdf = pdf_from_detail_page(
                detail_url,
                link_text,
                seed.category,
                session=self.session,
                timeout=self.timeout,
            )
            if pdf:
                direct_pdfs.append(pdf)
            else:
                logger.warning("No PDF found on detail page %s", detail_url)
                self.errors.append(f"{detail_url}: no PDF found on detail page")

        yield from direct_pdfs
