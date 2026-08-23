"""National Bank of Ethiopia connector — WordPress PDF seeds."""

from __future__ import annotations

from typing import ClassVar

from documents.connectors.base import PdfSeed, WordPressConnector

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
