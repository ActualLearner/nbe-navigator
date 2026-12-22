"""Ethiopian Capital Market Authority connector — ecma.gov.et.

WordPress with the WP Download Manager (wpdm) plugin (#72, D8). The wp-json
API is disabled, but every listing row embeds the real file URL in its
download anchor's ``data-downloadurl`` attribute
(docs/research/source-site-formats.md §3) — the "#unlock" button is
front-end only and a plain GET on ``...?wpdmdl=<ID>`` serves the PDF
directly. The time-derived ``refresh`` query parameter is stripped so the
remaining ``?wpdmdl=<ID>`` URL is both fetchable and a stable dedupe key.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import ClassVar
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from bs4 import BeautifulSoup

from documents.connectors.base import (
    INTER_REQUEST_DELAY,
    DiscoveredItem,
    PdfSeed,
    WordPressConnector,
)

logger = logging.getLogger(__name__)

ECMA_LAWS_HUB_URL = "https://ecma.gov.et/laws-regulation/"
ECMA_MEDIA_URL = "https://ecma.gov.et/media/"
ECMA_KNOWLEDGE_CENTER_URL = "https://ecma.gov.et/knowledge-center/"

# The Laws & Regulation hub is ONE page whose four tabbed tables carry four
# categories; each discovered link takes its category from the tab it sits
# in, not from the seed. Media and Knowledge Center are one category each.
ECMA_PDF_SEEDS: tuple[PdfSeed, ...] = (
    PdfSeed("Directives", ECMA_LAWS_HUB_URL),
    PdfSeed("Draft Directives", ECMA_LAWS_HUB_URL),
    PdfSeed("Proclamation", ECMA_LAWS_HUB_URL),
    PdfSeed("Guidelines", ECMA_LAWS_HUB_URL),
    PdfSeed("Press Release", ECMA_MEDIA_URL),
    PdfSeed("Research Publications", ECMA_KNOWLEDGE_CENTER_URL),
)


# Category vocabulary owned by this source (#95): names are the exact
# Document.category strings retrieval filters on; aliases cover the wpdm
# taxonomy labels and common phrasings ("white paper", "notice").
ECMA_CATEGORY_VOCAB: tuple[dict, ...] = (
    {"name": "Directives", "aliases": ["directive", "ecma directives"]},
    {
        "name": "Draft Directives",
        "aliases": ["draft directive", "draft – directives", "draft-directives"],
    },
    {"name": "Proclamation", "aliases": ["proclamations"]},
    {"name": "Guidelines", "aliases": ["guideline"]},
    # No "notice" alias — it collides with NBE's "Public Notice" category
    # during chat category matching (#95), pulling ECMA press releases into
    # NBE-scoped notice questions.
    {"name": "Press Release", "aliases": ["press releases", "news"]},
    {
        "name": "Research Publications",
        "aliases": ["research", "publications", "white paper"],
    },
)

# Verbatim Elementor tab titles on the laws hub → canonical category.
TAB_CATEGORY_MAP: dict[str, str] = {
    "directives": "Directives",
    "draft – directives": "Draft Directives",
    "proclamation": "Proclamation",
    "guidelines": "Guidelines",
}

DOWNLOAD_PATH_MARKER = "/download/"
WPDM_PARAM = "wpdmdl"
REFRESH_PARAM = "refresh"
# wpdm's own pagination parameter for its all-packages tables (?cp=N).
WPDM_PAGE_PARAM = "cp"


def _stable_download_url(url: str) -> str:
    """Drop the volatile ``refresh`` token, keep the fetchable ``wpdmdl`` ID."""
    parts = urlsplit(url)
    query = [
        (key, value) for key, value in parse_qsl(parts.query) if key != REFRESH_PARAM
    ]
    return urlunsplit(parts._replace(query=urlencode(query)))


def _tab_category(anchor, soup: BeautifulSoup, default: str) -> str:
    """Category of the Elementor tab panel ``anchor`` sits in, if any."""
    panel = anchor.find_parent(attrs={"role": "tabpanel"})
    labelled_by = panel.get("aria-labelledby") if panel else None
    button = soup.find(id=labelled_by) if labelled_by else None
    if button is not None:
        tab_title = " ".join(button.get_text(" ", strip=True).split())
        mapped = TAB_CATEGORY_MAP.get(tab_title.casefold())
        if mapped:
            return mapped
    return default


def _row_title(anchor) -> str:
    """Title of the listing entry a download anchor belongs to.

    Table rows title via ``a.package-title``; wpdm card layouts (Knowledge
    Center) via ``.ptitle`` inside the enclosing media body.
    """
    row = anchor.find_parent("tr")
    if row is not None:
        title_anchor = row.find("a", class_="package-title")
        if title_anchor is not None:
            return " ".join(title_anchor.get_text(" ", strip=True).split())
    media_body = anchor.find_parent(class_="media-body")
    if media_body is not None:
        ptitle = media_body.find(class_="ptitle")
        if ptitle is not None:
            return " ".join(ptitle.get_text(" ", strip=True).split())
    return ""


def _row_update_date(anchor) -> tuple[int | None, int | None]:
    """(year, month) from the row's ``data-order`` epoch timestamp."""
    row = anchor.find_parent("tr")
    cell = row.find("td", class_="__dt_col_update_date") if row is not None else None
    raw_order = str(cell.get("data-order")) if cell is not None else ""
    try:
        updated = datetime.fromtimestamp(int(raw_order), tz=UTC)
    except (TypeError, ValueError, OSError, OverflowError):
        return None, None
    return updated.year, updated.month


def extract_wpdm_download_links(
    html: str, page_url: str, default_category: str
) -> list[DiscoveredItem]:
    """Pull every wpdm document link out of a listing page.

    Collects anchors pointing at ``/download/...?wpdmdl=`` — preferring
    ``data-downloadurl`` over ``href`` (the visible href is ``#unlock``) —
    and maps each to a category from its enclosing tab, falling back to the
    seed's default category.
    """
    soup = BeautifulSoup(html, "html.parser")
    items: list[DiscoveredItem] = []
    seen_urls: set[str] = set()

    for anchor in soup.find_all("a"):
        raw_url = str(anchor.get("data-downloadurl") or anchor.get("href") or "")
        if DOWNLOAD_PATH_MARKER not in raw_url or WPDM_PARAM not in raw_url:
            continue
        source_url = _stable_download_url(raw_url.strip())
        if source_url in seen_urls:
            continue
        seen_urls.add(source_url)

        title = _row_title(anchor)
        upload_year, upload_month = _row_update_date(anchor)
        items.append(
            DiscoveredItem(
                source_url=source_url,
                title=title,
                category=_tab_category(anchor, soup, default_category),
                source_page=page_url,
                upload_year=upload_year,
                upload_month=upload_month,
            )
        )

    return items


class EcmaConnector(WordPressConnector):
    """Harvests ecma.gov.et's WP Download Manager listings.

    Overrides discovery because the base class looks for plain ``.pdf``
    hrefs; ECMA hides them behind wpdm download anchors. Seeds sharing a URL
    (the four-category laws hub) are fetched once per pagination step, not
    once per category.
    """

    slug: ClassVar[str] = "ecma"
    seeds: ClassVar[tuple[PdfSeed, ...]] = ECMA_PDF_SEEDS

    def discover(self) -> Iterable[DiscoveredItem]:
        self.pages_visited = 0
        self.errors = []
        seen_urls: set[str] = set()
        # First seed wins as the default category for links outside any tab.
        default_by_url: dict[str, str] = {}
        for seed in self.seeds:
            default_by_url.setdefault(seed.url, seed.category)

        for seed_url in default_by_url:
            yield from self._discover_listing(
                PdfSeed(default_by_url[seed_url], seed_url), seen_urls
            )

    def _discover_listing(
        self, seed: PdfSeed, seen_urls: set[str]
    ) -> Iterable[DiscoveredItem]:
        for page in range(1, self.max_pages + 1):
            page_url = self._page_url(seed.url, page)
            if page > 1:
                time.sleep(INTER_REQUEST_DELAY)

            try:
                response = self.session.get(page_url, timeout=self.timeout)
                response.raise_for_status()
            except Exception:
                logger.warning("Failed to fetch %s", page_url, exc_info=True)
                self.errors.append(f"{page_url}: fetch failed")
                break

            self.pages_visited += 1
            new_items = [
                item
                for item in extract_wpdm_download_links(
                    response.text, page_url, seed.category
                )
                if item.source_url not in seen_urls
            ]
            if not new_items:
                break
            for item in new_items:
                seen_urls.add(item.source_url)
            yield from new_items
            if not self.page_has_news(item.source_url for item in new_items):
                break  # quick sync: newest-first listing, the rest is known
        else:
            logger.warning(
                "Reached max_pages=%d while harvesting %s; stopping.",
                self.max_pages,
                seed.url,
            )
            self.errors.append(f"{seed.url}: hit max_pages={self.max_pages} cap")

    @staticmethod
    def _page_url(base_url: str, page: int) -> str:
        if page <= 1:
            return base_url
        parts = urlsplit(base_url)
        query = [*parse_qsl(parts.query), (WPDM_PAGE_PARAM, str(page))]
        return urlunsplit(parts._replace(query=urlencode(query)))
