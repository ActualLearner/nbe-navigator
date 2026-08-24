"""Ethiopian Securities Exchange connector — WordPress PDF seeds on esx.et."""

from __future__ import annotations

from typing import ClassVar

from documents.connectors.base import PdfSeed, WordPressConnector

# Direct-PDF listing pages on esx.et (research: docs/research/source-site-formats.md
# §2). The Regulatory Framework page is a hand-curated, non-paginated layout with
# ~9 direct /wp-content/uploads/ PDF links; the Newsletter page lists the
# quarterly newsletter PDFs. Both are single pages — no pagination, and low
# volume (≈10 PDFs), so no per-run cap beyond the base class's max_pages.
ESX_PDF_SEEDS: tuple[PdfSeed, ...] = (
    PdfSeed(
        "Regulatory Framework",
        "https://esx.et/news-and-resources/regulatory-framework/",
    ),
    PdfSeed("Newsletter", "https://esx.et/news-and-resources/newsletter-2/"),
)


# Category vocabulary owned by this source (#95): names are the exact
# Document.category strings retrieval filters on; aliases cover the phrases
# ESX uses for the same material ("rulebook", "rules"). Declared next to the
# seeds — single source of truth per connector — and synced into the Source
# row at seed time.
ESX_CATEGORY_VOCAB: tuple[dict, ...] = (
    {
        "name": "Regulatory Framework",
        "aliases": ["regulations", "rulebook", "rules"],
    },
    {"name": "Newsletter", "aliases": ["quarterly newsletter"]},
)


class ESXConnector(WordPressConnector):
    """Harvests esx.et's direct-PDF listing pages.

    Press releases and news on esx.et are HTML posts, not PDFs — they belong
    to a future html_page-style connector (#70 pattern), not here.
    """

    slug: ClassVar[str] = "esx"
    seeds: ClassVar[tuple[PdfSeed, ...]] = ESX_PDF_SEEDS
