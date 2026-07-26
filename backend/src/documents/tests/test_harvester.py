"""PDF harvester pagination and page-walking behaviour."""

from unittest.mock import patch

from django.test import TestCase
from documents.models import Document
from documents.scraper_config import PdfSeed
from documents.services import pdf_harvester
from documents.services.pdf_harvester import harvest_pdf_seed


class _FakeResponse:
    def __init__(self, text: str):
        self.text = text

    def raise_for_status(self):
        return None


class _FakePagedSession:
    """Maps each ?sf_paged=N request to a canned HTML body.

    ``pages`` is a dict keyed by page number (1-based). A request without the
    param is treated as page 1. Records every URL requested so tests can assert
    the loop stopped instead of walking forever.
    """

    def __init__(self, pages: dict[int, str], fallback: str = "Nothing Found"):
        self.pages = pages
        self.fallback = fallback
        self.requested: list[str] = []

    def get(self, url, timeout=None, **kwargs):
        self.requested.append(url)
        page = 1
        if f"{pdf_harvester.SF_PAGED_PARAM}=" in url:
            page = int(url.split(f"{pdf_harvester.SF_PAGED_PARAM}=")[1].split("&")[0])
        return _FakeResponse(self.pages.get(page, self.fallback))


def _pdf_anchor(url: str, text: str) -> str:
    return f'<a href="{url}">{text}</a>'


class HarvestPaginationTests(TestCase):
    def setUp(self):
        # The harvester sleeps INTER_REQUEST_DELAY between page fetches; skip it.
        patcher = patch("documents.services.pdf_harvester.time.sleep")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_walks_all_pages_until_nothing_found(self):
        base = "https://nbe.gov.et/uploads/2025/01"
        pages = {
            1: _pdf_anchor(f"{base}/doc1.pdf", "Doc 1")
            + _pdf_anchor(f"{base}/doc2.pdf", "Doc 2"),
            2: _pdf_anchor(f"{base}/doc3.pdf", "Doc 3")
            + _pdf_anchor(f"{base}/doc4.pdf", "Doc 4"),
            3: "<p>Nothing Found</p>",
        }
        session = _FakePagedSession(pages)

        summary, pending = harvest_pdf_seed(
            PdfSeed("Directives", "https://nbe.gov.et/mandates/directives/"),
            session=session,
        )

        # All four documents across pages 1 and 2 were discovered.
        self.assertEqual(Document.objects.count(), 4)
        self.assertEqual(summary.documents_created, 4)
        self.assertEqual(len(pending), 4)
        # Visited pages 1, 2, and 3 (the empty terminator) — then stopped.
        self.assertEqual(summary.pages_visited, 3)
        self.assertEqual(len(session.requested), 3)

    def test_non_paginated_page_stops_after_no_new_links(self):
        # A page that ignores ?sf_paged and re-serves the same content must not
        # loop forever — the zero-new-links guard terminates it.
        body = _pdf_anchor("https://nbe.gov.et/uploads/a.pdf", "A") + _pdf_anchor(
            "https://nbe.gov.et/uploads/b.pdf", "B"
        )
        session = _FakePagedSession({}, fallback=body)

        summary, pending = harvest_pdf_seed(
            PdfSeed("Forms", "https://nbe.gov.et/forms/"),
            session=session,
        )

        self.assertEqual(Document.objects.count(), 2)
        self.assertEqual(summary.documents_created, 2)
        # Page 1 yields 2 new links; page 2 yields 0 new → stop. No runaway.
        self.assertEqual(summary.pages_visited, 2)

    def test_follows_detail_pages_across_pages(self):
        pages = {
            1: _pdf_anchor("https://nbe.gov.et/files/slug-1/", "Slug 1"),
            2: _pdf_anchor("https://nbe.gov.et/files/slug-2/", "Slug 2"),
            3: "Nothing Found",
        }
        session = _FakePagedSession(pages)

        def fake_detail(detail_url, link_text, category, *, session, timeout):
            slug = detail_url.rstrip("/").rsplit("/", 1)[-1]
            return pdf_harvester.DiscoveredPdf(
                source_url=f"https://nbe.gov.et/uploads/2025/02/{slug}.pdf",
                title=link_text,
                category=category,
                source_page=detail_url,
                upload_year=2025,
                upload_month=2,
            )

        with patch.object(
            pdf_harvester, "pdf_from_detail_page", side_effect=fake_detail
        ):
            summary, pending = harvest_pdf_seed(
                PdfSeed("Directives", "https://nbe.gov.et/mandates/directives/"),
                session=session,
            )

        self.assertEqual(Document.objects.count(), 2)
        self.assertEqual(summary.documents_created, 2)
        urls = set(Document.objects.values_list("source_url", flat=True))
        self.assertEqual(
            urls,
            {
                "https://nbe.gov.et/uploads/2025/02/slug-1.pdf",
                "https://nbe.gov.et/uploads/2025/02/slug-2.pdf",
            },
        )

    def test_max_pages_cap_records_error(self):
        # Every page returns fresh links, so only the cap can stop it.
        session = _FakePagedSession({})
        counter = {"n": 0}

        def endless_get(url, timeout=None, **kwargs):
            counter["n"] += 1
            n = counter["n"]
            return _FakeResponse(
                _pdf_anchor(f"https://nbe.gov.et/uploads/doc{n}.pdf", f"Doc {n}")
            )

        session.get = endless_get

        summary, pending = harvest_pdf_seed(
            PdfSeed("Directives", "https://nbe.gov.et/mandates/directives/"),
            session=session,
            max_pages=5,
        )

        self.assertEqual(summary.pages_visited, 5)
        self.assertTrue(any("max_pages" in e for e in summary.errors))
