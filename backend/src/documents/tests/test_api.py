import uuid

from django.db import IntegrityError
from django.test import TestCase
from rest_framework.test import APIRequestFactory, force_authenticate

from documents.models import Document
from documents.tests.factories import create_document, seed_sources, source
from documents.views import DocumentDetailView, DocumentIndexView, SourceListView
from users.models import User


class DocumentIndexApiTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.user = User.objects.create(
            public_id=uuid.uuid4(), email="tester@example.com"
        )

        create_document(
            filename="alpha.pdf",
            title="Alpha Policy",
            source_url="https://nbe.gov.et/files/alpha.pdf",
            category="Licensing",
            upload_year=2025,
            upload_month=5,
            summary="Alpha summary",
            embedded=True,
        )
        create_document(
            filename="beta.pdf",
            title="Beta Notice",
            source_url="https://nbe.gov.et/files/beta.pdf",
            category="Supervision",
            upload_year=2024,
            upload_month=11,
            summary="Beta summary",
            embedded=False,
        )

    def test_index_filters_sorts_and_pages(self):
        request = self.factory.get(
            "/api/documents/",
            {"q": "policy", "sort": "title", "page_size": 1},
        )
        force_authenticate(request, user=self.user)

        response = DocumentIndexView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["total_pages"], 1)
        self.assertEqual(response.data["results"][0]["title"], "Alpha Policy")
        self.assertIn("Licensing", response.data["categories"])

    def test_detail_can_include_markdown(self):
        document = Document.objects.first()
        request = self.factory.get(
            f"/api/documents/{document.pk}/", {"include_markdown": "true"}
        )
        force_authenticate(request, user=self.user)

        response = DocumentDetailView.as_view()(request, pk=document.pk)

        self.assertEqual(response.status_code, 200)
        self.assertIn("extracted_markdown", response.data)


class SourceApiTests(TestCase):
    def test_sources_endpoint_lists_seeded_sources_with_document_counts(self):
        seed_sources()
        nbe = source("nbe")
        esx = source("esx")
        create_document(
            filename="alpha.pdf",
            title="Alpha Policy",
            source_url="https://nbe.gov.et/files/source-alpha.pdf",
            source=nbe,
        )
        create_document(
            filename="beta.pdf",
            title="Beta Notice",
            source_url="https://nbe.gov.et/files/source-beta.pdf",
            source=nbe,
        )
        create_document(
            filename="listing.pdf",
            title="Listing Rules",
            source_url="https://esx.et/files/listing.pdf",
            source=esx,
        )

        request = APIRequestFactory().get("/api/sources/")
        response = SourceListView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        by_slug = {row["slug"]: row for row in response.data}
        self.assertEqual(set(by_slug), {"nbe", "esx", "ecma", "mor"})
        self.assertEqual(
            by_slug["nbe"],
            {
                "slug": "nbe",
                "name": "National Bank of Ethiopia",
                "document_count": 2,
            },
        )
        self.assertEqual(by_slug["esx"]["document_count"], 1)
        self.assertEqual(by_slug["ecma"]["document_count"], 0)
        self.assertEqual(by_slug["mor"]["document_count"], 0)

    def test_source_url_remains_global_dedupe_key(self):
        nbe = source("nbe")
        esx = source("esx")
        source_url = "https://shared.example.com/regulation.pdf"
        create_document(
            filename="nbe.pdf",
            title="NBE Copy",
            source_url=source_url,
            source=nbe,
        )

        with self.assertRaises(IntegrityError):
            create_document(
                filename="esx.pdf",
                title="ESX Copy",
                source_url=source_url,
                source=esx,
            )


class DocumentCanonicalRouteTests(TestCase):
    def setUp(self):
        self.user = User.objects.create(
            public_id=uuid.uuid4(), email="route@example.com"
        )
        create_document(
            filename="route.pdf",
            title="Route Document",
            source_url="https://nbe.gov.et/files/route.pdf",
            category="Directives",
            upload_year=2026,
            embedded=True,
        )

    def test_canonical_documents_route_lists_documents(self):
        from rest_framework.test import APIClient

        client = APIClient()
        client.force_authenticate(user=self.user)

        response = client.get("/api/documents/", {"q": "route"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["title"], "Route Document")

    def test_canonical_documents_detail_route(self):
        from rest_framework.test import APIClient

        document = Document.objects.get(title="Route Document")
        client = APIClient()
        client.force_authenticate(user=self.user)

        response = client.get(f"/api/documents/{document.pk}/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["source_url"], document.source_url)


class DocumentPublicAccessTests(TestCase):
    """Read endpoints are public (for SEO/prerendering); writes stay gated."""

    def setUp(self):
        from rest_framework.test import APIClient

        self.client = APIClient()  # no authentication
        self.document = create_document(
            filename="public.pdf",
            title="Public Directive",
            source_url="https://nbe.gov.et/files/public.pdf",
            category="Directives",
            upload_year=2026,
            upload_month=3,
            summary="Public summary",
            embedded=True,
        )

    def test_anonymous_can_list_documents(self):
        response = self.client.get("/api/documents/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertFalse(response.data["results"][0]["saved_by_current_user"])

    def test_anonymous_can_view_document_detail(self):
        response = self.client.get(f"/api/documents/{self.document.pk}/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["title"], "Public Directive")
        self.assertFalse(response.data["saved_by_current_user"])

    def test_anonymous_cannot_save_document(self):
        response = self.client.post(f"/api/documents/{self.document.pk}/save/")

        self.assertEqual(response.status_code, 401)
        self.assertEqual(self.document.saved_by.count(), 0)

    def test_anonymous_cannot_list_saved_documents(self):
        response = self.client.get("/api/documents/saved/")

        self.assertEqual(response.status_code, 401)


class SavedDocumentApiTests(TestCase):
    def setUp(self):
        from rest_framework.test import APIClient

        self.user = User.objects.create(
            public_id=uuid.uuid4(), email="saver@example.com"
        )
        self.other_user = User.objects.create(
            public_id=uuid.uuid4(), email="other@example.com"
        )
        self.document = create_document(
            filename="saved.pdf",
            title="Saved Directive",
            source_url="https://nbe.gov.et/files/saved.pdf",
            category="Directives",
            upload_year=2026,
            upload_month=2,
            embedded=True,
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def test_save_and_unsave_document(self):
        response = self.client.post(f"/api/documents/{self.document.pk}/save/")

        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.data["saved_by_current_user"])
        self.assertEqual(self.document.saved_by.count(), 1)

        second_response = self.client.post(f"/api/documents/{self.document.pk}/save/")
        self.assertEqual(second_response.status_code, 200)
        self.assertEqual(self.document.saved_by.count(), 1)

        delete_response = self.client.delete(f"/api/documents/{self.document.pk}/save/")
        self.assertEqual(delete_response.status_code, 200)
        self.assertFalse(delete_response.data["saved_by_current_user"])
        self.assertEqual(self.document.saved_by.count(), 0)

    def test_saved_filter_and_saved_list_are_user_scoped(self):
        from documents.models import SavedDocument

        SavedDocument.objects.create(user=self.user, document=self.document)
        other_document = create_document(
            filename="other.pdf",
            title="Other Saved Directive",
            source_url="https://nbe.gov.et/files/other.pdf",
            category="Directives",
            upload_year=2026,
        )
        SavedDocument.objects.create(user=self.other_user, document=other_document)

        list_response = self.client.get("/api/documents/saved/")
        filter_response = self.client.get("/api/documents/", {"saved": "true"})
        unsaved_response = self.client.get("/api/documents/", {"saved": "false"})

        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(list_response.data["count"], 1)
        self.assertEqual(list_response.data["results"][0]["id"], self.document.pk)
        self.assertEqual(filter_response.status_code, 200)
        self.assertEqual(filter_response.data["count"], 1)
        self.assertTrue(filter_response.data["results"][0]["saved_by_current_user"])
        self.assertNotIn(
            self.document.pk, [row["id"] for row in unsaved_response.data["results"]]
        )

    def test_invalid_filter_returns_clear_error(self):
        response = self.client.get("/api/documents/", {"year_from": "soon"})

        self.assertEqual(response.status_code, 400)
        self.assertIn("user_message", response.data)

    def test_index_can_filter_file_type_and_returns_metadata(self):
        response = self.client.get("/api/documents/", {"file_type": "pdf"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["file_type"], "pdf")
        self.assertEqual(
            response.data["results"][0]["metadata"]["publication_month"], 2
        )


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

        user = User.objects.create(public_id=_uuid.uuid4(), email="saver@example.com")
        client = APIClient()
        client.force_authenticate(user=user)
        response = client.get("/api/documents/", {"saved": "true"})
        self.assertEqual(response.status_code, 200)
