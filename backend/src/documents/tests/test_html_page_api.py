"""html_page documents never surface in the document index (#70, D3)."""

import uuid

from django.test import TestCase
from rest_framework.test import APIRequestFactory, force_authenticate

from documents.tests.factories import create_document
from users.models import User


def _index_response():
    from documents.views import DocumentDetailView, DocumentIndexView

    return DocumentIndexView, DocumentDetailView


class HtmlPageIndexExclusionTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.user = User.objects.create(
            supabase_id=uuid.uuid4(), email="tester@example.com"
        )
        self.page = create_document(
            filename="our-history",
            title="History of the NBE",
            source_url="https://nbe.gov.et/about-us/our-history/",
            category="About",
            doc_kind="html_page",
            embedded=True,
        )
        create_document(
            filename="alpha.pdf",
            title="Alpha Policy",
            source_url="https://nbe.gov.et/files/alpha.pdf",
            category="Licensing",
            embedded=True,
        )

    def test_index_excludes_html_pages(self):
        from documents.views import DocumentIndexView

        request = self.factory.get("/api/documents/")
        force_authenticate(request, user=self.user)
        response = DocumentIndexView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        titles = [row["title"] for row in response.data["results"]]
        self.assertEqual(titles, ["Alpha Policy"])
        # Stats and facets also exclude html pages.
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["categories"], ["Licensing"])
        self.assertEqual(response.data["document_stats"]["ai_indexed"], 1)

    def test_index_search_for_page_title_returns_nothing(self):
        from documents.views import DocumentIndexView

        request = self.factory.get("/api/documents/", {"q": "History of the NBE"})
        force_authenticate(request, user=self.user)
        response = DocumentIndexView.as_view()(request)

        self.assertEqual(response.data["count"], 0)
        self.assertEqual(response.data["results"], [])

    def test_detail_view_404s_for_html_pages(self):
        """Detail access stays consistent with index exclusion: html_page
        documents are chat-retrieval-only, so the detail endpoint 404s."""
        from documents.views import DocumentDetailView

        request = self.factory.get(f"/api/documents/{self.page.pk}/")
        force_authenticate(request, user=self.user)

        response = DocumentDetailView.as_view()(request, pk=self.page.pk)
        self.assertEqual(response.status_code, 404)
