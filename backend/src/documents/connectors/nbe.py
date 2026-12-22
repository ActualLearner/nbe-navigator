"""National Bank of Ethiopia connector — WordPress PDF seeds + HTML pages."""

from __future__ import annotations

from collections.abc import Iterable
from typing import ClassVar

from documents.connectors.base import (
    Connector,
    DiscoveredItem,
    HtmlPageSeed,
    PdfSeed,
    WordPressConnector,
)
from documents.models import Document

# Mirrors the pre-framework PDF_HARVEST_SEEDS exactly; namespaced per source
# per D1 so each connector owns its own seed list and category taxonomy.
NBE_PDF_SEEDS: tuple[PdfSeed, ...] = (
    PdfSeed("Proclamation", "https://nbe.gov.et/mandates/proclamation/"),
    PdfSeed("Regulation", "https://nbe.gov.et/mandates/regulation/"),
    PdfSeed("Directives", "https://nbe.gov.et/mandates/directives/"),
    PdfSeed("Guidelines", "https://nbe.gov.et/mandates/guidelines/"),
    PdfSeed("Public Notice", "https://nbe.gov.et/public-notice-2/"),
    PdfSeed("Forms", "https://nbe.gov.et/forms/"),
    PdfSeed("Announcements", "https://nbe.gov.et/announcements/"),
    PdfSeed(
        "Quarterly Bulletin",
        "https://nbe.gov.et/publications-statistics/statistics/quarterly-bulletin/",
    ),
    PdfSeed(
        "Annual Report",
        "https://nbe.gov.et/publications-statistics/statistics/annual-report/",
    ),
    PdfSeed(
        "Birritu Magazine",
        "https://nbe.gov.et/publications-statistics/publications/birritu-magazine/",
    ),
    PdfSeed("Financial Stability Report", "https://nbe.gov.et/fsr/"),
)


# Category vocabulary owned by this source (#95): each entry is the exact
# Document.category string retrieval filters on, plus alias phrases the
# naive stem match can't reach ("quarterly reports" → Quarterly Bulletin).
# Declared here next to the seeds — single source of truth per connector —
# and synced into the Source row at seed time.
NBE_CATEGORY_VOCAB: tuple[dict, ...] = (
    {"name": "Proclamation", "aliases": []},
    {"name": "Regulation", "aliases": []},
    {"name": "Directives", "aliases": []},
    {"name": "Guidelines", "aliases": []},
    {"name": "Public Notice", "aliases": []},
    {"name": "Forms", "aliases": []},
    {"name": "Announcements", "aliases": []},
    {"name": "Quarterly Bulletin", "aliases": ["quarterly report"]},
    {"name": "Annual Report", "aliases": ["annual summary", "annual summaries"]},
    {"name": "Birritu Magazine", "aliases": []},
    {"name": "Financial Stability Report", "aliases": ["financial stability"]},
)


class NbePdfConnector(WordPressConnector):
    slug: ClassVar[str] = "nbe"
    seeds: ClassVar[tuple[PdfSeed, ...]] = NBE_PDF_SEEDS
    # The bank's web developer built the site on their own host. Listings still
    # link there, but the host is gone; the same paths work on nbe.gov.et.
    moved_hosts: ClassVar[dict[str, str]] = {"ebn.unravelplc.com": "nbe.gov.et"}


# Configured informational pages (#70, D3): stable English HTML content pages
# verified to render real main content via trafilatura. Listing/index pages
# whose main content is links are deliberately excluded. Category "About" is
# internal bookkeeping — html_page documents never surface in the index.
NBE_HTML_SEEDS: tuple[HtmlPageSeed, ...] = (
    HtmlPageSeed(
        "https://nbe.gov.et/about-us/our-history/",
        "History of the National Bank of Ethiopia",
        "About",
    ),
    HtmlPageSeed(
        "https://nbe.gov.et/about-us/bank-notes/",
        "Ethiopian Bank Notes",
        "About",
    ),
    HtmlPageSeed(
        "https://nbe.gov.et/vision-mission-and-mandates-of-nbe/",
        "Vision, Mission and Mandates of the NBE",
        "About",
    ),
    HtmlPageSeed(
        "https://nbe.gov.et/about-us/governance-of-the-bank/",
        "Governance of the Bank",
        "About",
    ),
    HtmlPageSeed(
        "https://nbe.gov.et/monetary-policy-committee/",
        "Monetary Policy Committee",
        "About",
    ),
    HtmlPageSeed(
        "https://nbe.gov.et/contact/",
        "Contact the National Bank of Ethiopia",
        "About",
    ),
)


class NbeHtmlPagesConnector(Connector):
    """Serves NBE's configured informational pages as html_page documents.

    Discovery is pure configuration — ``discover()`` yields one item per
    configured seed without any HTTP call; fetching and trafilatura
    extraction happen at harvest/extraction time (D3).
    """

    slug: ClassVar[str] = "nbe"
    seeds: ClassVar[tuple[HtmlPageSeed, ...]] = NBE_HTML_SEEDS

    def discover(self) -> Iterable[DiscoveredItem]:
        self.pages_visited = 0
        self.errors = []
        for seed in self.seeds:
            yield DiscoveredItem(
                source_url=seed.url,
                title=seed.title,
                category=seed.category,
                source_page=seed.url,
                upload_year=None,
                upload_month=None,
                doc_kind=Document.DocKind.HTML_PAGE,
            )
