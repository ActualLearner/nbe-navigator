import json
import uuid
from unittest.mock import patch

from django.conf import settings
from django.test import RequestFactory, TestCase
from rest_framework.test import APIRequestFactory, force_authenticate
from users.models import User

from .models import Document
from .views import DocumentDetailView, DocumentIndexView


class DocumentIndexApiTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.user = User.objects.create(
            supabase_id=uuid.uuid4(), email="tester@example.com"
        )

        Document.objects.create(
            filename="alpha.pdf",
            title="Alpha Policy",
            source_url="https://nbe.gov.et/files/alpha.pdf",
            category="Licensing",
            upload_year=2025,
            upload_month=5,
            summary="Alpha summary",
            embedded=True,
        )
        Document.objects.create(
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
