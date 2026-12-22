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
from collections.abc import Iterable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import ClassVar, NamedTuple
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


# Hosts with known-broken TLS chains (e.g. MoR serves an incomplete
# certificate chain). Verification is skipped for these hosts ONLY.
TLS_EXCEPTION_HOSTS = ("www.mor.gov.et",)


# Says who is asking and where to find us. ESX answers 503 to agents it does not
# like, so check every source by hand before changing this.
USER_AGENT = "Birr-AI/1.0 (+https://birrai.tech)"


class HarvestSession(requests.Session):
    """Session applying per-host TLS exceptions during harvest downloads."""

    def request(self, method, url, *args, **kwargs):
        if any(host in url for host in TLS_EXCEPTION_HOSTS):
            kwargs.setdefault("verify", False)
        return super().request(method, url, *args, **kwargs)


def build_requests_session() -> requests.Session:
    session = HarvestSession()
    session.headers["User-Agent"] = USER_AGENT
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
        absolute_url = urljoin(page_url, str(anchor["href"]).strip())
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
        href = urljoin(detail_url, str(anchor["href"]).strip())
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
        # Quick sync (hourly) stops walking a listing at the first page with
        # nothing unknown and skips detail pages of registered documents. Full
        # sync (daily) walks everything to reconcile. See prepare().
        self.quick = False
        self.known_urls: frozenset[str] = frozenset()

    def prepare(self, *, quick: bool, known_urls: set[str]) -> None:
        """Tell discovery what is already registered (source_url and source_page)."""
        self.quick = quick
        self.known_urls = frozenset(known_urls)

    def is_known(self, url: str) -> bool:
        return self.quick and url in self.known_urls

    def page_has_news(self, urls: Iterable[str]) -> bool:
        """In quick mode, False once every link on a listing page is registered."""
        return not self.quick or any(url not in self.known_urls for url in urls)

    @property
    def source(self) -> Source:
        return Source.objects.get(slug=self.slug)

    @abstractmethod
    def discover(self) -> Iterable[DiscoveredItem]:
        """Yield every document this source currently lists."""


class ApiSeed(NamedTuple):
    """One JSON endpoint of an API-backed source."""

    path: str
    category: str
    category_field: str | None = None
    date_field: str | None = None


class RestApiConnector(Connector):
    """Base class for sources exposing a JSON API (D8 — e.g. MoR).

    Subclasses declare ``base_url`` and ``api_seeds``; each seed is one
    endpoint whose items are mapped to :class:`DiscoveredItem`. One broken
    endpoint logs and skips — it never kills the harvest.
    """

    base_url: ClassVar[str] = ""
    api_seeds: ClassVar[tuple[ApiSeed, ...]] = ()
    url_field: ClassVar[str] = "pdfFile"
    items_key: ClassVar[str | None] = (
        None  # JSON key holding the list; None = top-level array
    )

    def fetch_items(self, seed: ApiSeed) -> list[dict]:
        url = f"{self.base_url}/{seed.path}"
        response = self.session.get(url, timeout=self.timeout)
        response.raise_for_status()
        self.pages_visited += 1
        payload = response.json()
        if self.items_key:
            return payload.get(self.items_key) or []
        return payload if isinstance(payload, list) else []

    def map_item(self, seed: ApiSeed, item: dict) -> DiscoveredItem | None:
        url = item.get(self.url_field) or ""
        if not url.startswith("http"):
            # Inline base64 payloads (or missing files) are not fetchable
            # documents — skip rather than choke the pipeline.
            logger.warning(
                "Skipping %s item %s: no fetchable file URL", seed.path, item.get("id")
            )
            return None

        category = seed.category
        if seed.category_field:
            cat_obj = item.get(seed.category_field)
            if isinstance(cat_obj, dict) and cat_obj.get("engName"):
                category = cat_obj["engName"]

        title = (item.get("title") or "").strip()
        if item.get("number"):
            title = (
                f"{title} (No. {item['number']})" if title else f"No. {item['number']}"
            )

        upload_year = upload_month = None
        date_value = item.get(seed.date_field) if seed.date_field else None
        if date_value:
            try:
                upload_year, upload_month = int(date_value[:4]), int(date_value[5:7])
            except (TypeError, ValueError):
                pass

        return DiscoveredItem(
            source_url=url,
            title=title,
            category=category,
            source_page=f"{self.base_url}/{seed.path}",
            upload_year=upload_year,
            upload_month=upload_month,
        )

    def discover(self) -> Iterable[DiscoveredItem]:
        self.pages_visited = 0
        self.errors = []
        for seed in self.api_seeds:
            try:
                items = self.fetch_items(seed)
            except requests.RequestException as exc:
                logger.warning("API endpoint failed: %s", seed.path, exc_info=True)
                self.errors.append(f"{self.base_url}/{seed.path}: {exc}")
                continue
            except ValueError as exc:
                logger.warning("Bad JSON from %s: %s", seed.path, exc)
                self.errors.append(f"{self.base_url}/{seed.path}: {exc}")
                continue
            for item in items:
                mapped = self.map_item(seed, item)
                if mapped is not None:
                    yield mapped


class WordPressConnector(Connector):
    """Base class for WordPress listing pages (NBE, ESX, ECMA).

    Subclasses override ``seeds`` (and optionally selectors) only. Discovery
    walks each seed across its Search & Filter Pro result pages and follows
    /files/<slug>/ detail pages; registration is the pipeline's job.
    """

    seeds: ClassVar[tuple[PdfSeed, ...]] = ()
    max_pages: ClassVar[int] = MAX_PAGES_PER_SEED
    # Hosts the site still links to by mistake, and the host that has the files.
    moved_hosts: ClassVar[dict[str, str]] = {}

    def _at_current_host(self, item: DiscoveredItem) -> DiscoveredItem:
        parts = urlsplit(item.source_url)
        host = self.moved_hosts.get(parts.netloc.lower())
        if not host:
            return item
        moved = parts._replace(scheme="https", netloc=host)
        return replace(item, source_url=urlunsplit(moved))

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

            page_direct = [self._at_current_host(pdf) for pdf in page_direct]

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
            page_urls = [pdf.source_url for pdf in page_direct]
            page_urls += [detail_url for detail_url, _ in page_detail]
            if not self.page_has_news(page_urls):
                # Quick sync: listings are newest-first, so a fully known page
                # means everything after it is known too (full sync verifies).
                break
        else:
            logger.warning(
                "Reached max_pages=%d while harvesting %s; stopping.",
                self.max_pages,
                seed.url,
            )
            self.errors.append(f"{seed.url}: hit max_pages={self.max_pages} cap")

        for detail_url, link_text in detail_pages:
            if self.is_known(detail_url):
                # Registered from this detail page before; quick sync skips the
                # 1.5 s fetch. Full sync re-reads it in case the file changed.
                continue
            self.pages_visited += 1
            detail_pdf = pdf_from_detail_page(
                detail_url,
                link_text,
                seed.category,
                session=self.session,
                timeout=self.timeout,
            )
            if detail_pdf:
                direct_pdfs.append(self._at_current_host(detail_pdf))
            else:
                logger.warning("No PDF found on detail page %s", detail_url)
                self.errors.append(f"{detail_url}: no PDF found on detail page")

        yield from direct_pdfs
