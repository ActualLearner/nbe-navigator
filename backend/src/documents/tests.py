import os
from unittest.mock import patch

from asgiref.sync import async_to_sync
from core.vector_store import get_vector_store
from django.test import TestCase
from documents.models import Document
from documents.scraper_config import PdfSeed
from documents.services import pdf_harvester
from documents.services.embedder import embed_document
from documents.services.pdf_harvester import harvest_pdf_seed


class EmbedderIdempotencyTests(TestCase):
    def test_embed_document_idempotent(self):
        """Embedding the same document twice should not duplicate vectors.

        It should also leave the document marked embedded.
        """
        # ensure test adapter
        os.environ["VECTOR_ADAPTER"] = "dummy"

        doc = Document.objects.create(
            filename="test.pdf",
            title="Test",
            source_url="https://nbe.gov.et/files/test.pdf",
        )

        markdown = "# Title\n\nSome content about banking and policy." * 5

        # First embed
        async_to_sync(embed_document)(doc, markdown)
        doc.refresh_from_db()
        self.assertTrue(doc.embedded)

        # Capture store size after first embed
        adapter = async_to_sync(get_vector_store)()
        store_after_first = dict(adapter._store)
        self.assertIn(doc.filename, store_after_first)
        first_count = len(store_after_first[doc.filename])

        # Re-run embed (idempotent)
        async_to_sync(embed_document)(doc, markdown)
        doc.refresh_from_db()
        self.assertTrue(doc.embedded)

        adapter2 = async_to_sync(get_vector_store)()
        store_after_second = dict(adapter2._store)
        self.assertIn(doc.filename, store_after_second)
        second_count = len(store_after_second[doc.filename])

        # Counts should be identical (upsert, not duplicate)
        self.assertEqual(first_count, second_count)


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


class DocumentIndexSavedFilterTests(TestCase):
    """The index is public; the saved facet must not 500 for anonymous users."""

    def test_anonymous_saved_filter_returns_400(self):
        from rest_framework.test import APIClient

        response = APIClient().get("/api/documents/", {"saved": "true"})
        self.assertEqual(response.status_code, 400)

    def test_anonymous_without_saved_filter_is_public(self):
        from rest_framework.test import APIClient

        response = APIClient().get("/api/documents/")
        self.assertEqual(response.status_code, 200)

    def test_authenticated_saved_filter_works(self):
        import uuid as _uuid

        from rest_framework.test import APIClient
        from users.models import User

        user = User.objects.create(supabase_id=_uuid.uuid4(), email="saver@example.com")
        client = APIClient()
        client.force_authenticate(user=user)
        response = client.get("/api/documents/", {"saved": "true"})
        self.assertEqual(response.status_code, 200)


class EtlTriggerSecretTests(TestCase):
    """The ETL trigger endpoints live in config.urls; they are tested here
    because they guard the documents ETL. A malformed X-Sync-Secret header
    must yield 403, never a 500 (hmac.compare_digest raises TypeError on
    non-ASCII str input)."""

    def _post(self, secret_header):
        from django.test import Client, override_settings

        with override_settings(SYNC_SECRET="expected-secret"):
            return Client().post(
                "/api/etl/harvest/", **{"HTTP_X_SYNC_SECRET": secret_header}
            )

    def test_wrong_secret_is_403(self):
        self.assertEqual(self._post("wrong").status_code, 403)

    def test_non_ascii_secret_is_403_not_500(self):
        self.assertEqual(self._post("sécrét-ÿ").status_code, 403)

    def test_unconfigured_secret_is_503(self):
        from django.test import Client, override_settings

        with override_settings(SYNC_SECRET=""):
            response = Client().post(
                "/api/etl/harvest/", **{"HTTP_X_SYNC_SECRET": "anything"}
            )
        self.assertEqual(response.status_code, 503)


class EmbedderUpsertSeamTests(TestCase):
    """embed_document must clear a document's previous chunks before adding
    new ones — on the production adapter this is what turns re-embedding from
    an append into an upsert."""

    def test_embed_document_deletes_previous_chunks_first(self):
        from unittest.mock import AsyncMock, patch

        doc = Document.objects.create(
            filename="upsert.pdf",
            title="Upsert",
            source_url="https://nbe.gov.et/files/upsert.pdf",
        )
        adapter = AsyncMock()
        with patch(
            "documents.services.embedder.get_vector_store", return_value=adapter
        ):
            async_to_sync(embed_document)(doc, "# Title\n\nBody content." * 10)

        adapter.adelete_by_source_url.assert_awaited_once_with(
            "https://nbe.gov.et/files/upsert.pdf"
        )
        adapter.aadd_documents.assert_awaited()


class HealthEndpointTests(TestCase):
    def test_shallow_health_is_ok(self):
        from django.test import Client

        response = Client().get("/api/health/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_deep_health_checks_database(self):
        from django.test import Client

        response = Client().get("/api/health/", {"deep": "1"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok", "database": "ok"})
