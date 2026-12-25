"""Metadata paths must never read a document's full extracted text.

The text column is ~90% of each documents row. In Dec 2026 the hourly sync and
the library list loading it (~26 MB per sync) overran the database's egress
quota and took production down. These tests capture SQL and fail if a
metadata path selects the bare column again.
"""

import re
import uuid
from unittest.mock import patch

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from documents.models import Document
from documents.services import etl
from documents.services.pdf_harvester import register_document
from documents.tests.factories import create_document, source
from documents.tests.test_etl import _DiscoveringConnector, _item
from users.models import User

# The has_text annotation tests the column inside an SQL expression; only a
# bare select-list item (followed by a comma or the end of the list) ships the
# text to the app.
_BARE_TEXT_COLUMN = re.compile(r'"documents_document"\."extracted_markdown"\s*(,|$)')
BIG_TEXT = "Directive text. " * 20_000  # ~320 KB, like a long PDF


def text_selecting_queries(captured) -> list[str]:
    hits = []
    for query in captured:
        sql = query["sql"]
        if not sql.lstrip().upper().startswith("SELECT"):
            continue
        select_list = sql.split(" FROM ", 1)[0]
        if _BARE_TEXT_COLUMN.search(select_list):
            hits.append(sql)
    return hits


class MetadataPathsSkipTextTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.document = create_document(
            filename="big.pdf",
            title="Big Directive",
            source_url="https://nbe.gov.et/files/big.pdf",
            category="Directives",
            extracted_markdown=BIG_TEXT,
            embedded=True,
        )
        self.scanned = create_document(
            filename="scanned.pdf",
            title="Scanned Notice",
            source_url="https://nbe.gov.et/files/scanned.pdf",
            extracted_markdown="",
        )

    def assert_no_text_selected(self, captured):
        self.assertEqual(text_selecting_queries(captured), [])

    def test_library_list_reports_text_without_loading_it(self):
        unread = create_document(
            filename="unread.pdf",
            source_url="https://nbe.gov.et/files/unread.pdf",
            extracted_markdown=None,
        )
        with CaptureQueriesContext(connection) as captured:
            response = self.client.get("/api/documents/")
        self.assertEqual(response.status_code, 200)
        flags = {
            row["id"]: row["has_extracted_text"] for row in response.data["results"]
        }
        self.assertEqual(
            flags,
            {self.document.pk: True, self.scanned.pk: False},
        )
        # Nobody has read it yet, so it isn't listed.
        self.assertNotIn(unread.pk, flags)
        self.assert_no_text_selected(captured)

    def test_detail_loads_text_only_when_asked(self):
        with CaptureQueriesContext(connection) as captured:
            response = self.client.get(f"/api/documents/{self.document.pk}/")
        self.assertTrue(response.data["has_extracted_text"])
        self.assertNotIn("extracted_markdown", response.data)
        self.assert_no_text_selected(captured)

        with CaptureQueriesContext(connection) as captured:
            response = self.client.get(
                f"/api/documents/{self.document.pk}/", {"include_markdown": "true"}
            )
        self.assertEqual(response.data["extracted_markdown"], BIG_TEXT)
        self.assertTrue(text_selecting_queries(captured))

    def test_saved_list_and_toggle_skip_text(self):
        user = User.objects.create(public_id=uuid.uuid4(), email="s@example.com")
        self.client.force_authenticate(user=user)
        with CaptureQueriesContext(connection) as captured:
            saved = self.client.post(f"/api/documents/{self.document.pk}/save/")
            listing = self.client.get("/api/documents/saved/")
        self.assertIn(saved.status_code, (200, 201))
        self.assertEqual(listing.data["results"][0]["id"], self.document.pk)
        self.assertTrue(listing.data["results"][0]["has_extracted_text"])
        self.assert_no_text_selected(captured)

    def test_registering_a_known_document_skips_text(self):
        with CaptureQueriesContext(connection) as captured:
            document, created = register_document(
                _item(self.document.source_url, title="Big Directive (updated)"),
                source=source(),
            )
        self.assertFalse(created)
        self.assertEqual(document.title, "Big Directive (updated)")
        self.assert_no_text_selected(captured)

    @patch("documents.services.etl.download_pdf_to_file")
    def test_harvest_skips_attempted_documents_without_reading_text(self, download):
        never_attempted = create_document(
            filename="new.pdf",
            source_url="https://nbe.gov.et/files/new.pdf",
            extracted_markdown=None,
        )
        connector = _DiscoveringConnector(
            [
                _item(self.document.source_url),
                _item(self.scanned.source_url),
                _item(never_attempted.source_url),
            ]
        )
        download.side_effect = OSError("network down")  # stop before extraction
        with patch("documents.services.etl.time.sleep"):
            with CaptureQueriesContext(connection) as captured:
                summary = etl.harvest_source(connector)

        # Embedded and scanned ("" = attempted) are skipped; only the
        # never-attempted document is downloaded.
        self.assertEqual(summary.duplicates_skipped, 2)
        self.assertEqual(
            [call.args[0] for call in download.call_args_list],
            [never_attempted.source_url],
        )
        self.assert_no_text_selected(captured)


class HasTextFlagTests(TestCase):
    def test_flag_is_computed_in_sql(self):
        with_text = create_document(
            filename="a.pdf", source_url="https://x.et/a.pdf", extracted_markdown="A"
        )
        never = create_document(
            filename="b.pdf", source_url="https://x.et/b.pdf", extracted_markdown=None
        )
        blank = create_document(
            filename="c.pdf", source_url="https://x.et/c.pdf", extracted_markdown=None
        )
        etl.persist_extracted_markdown(blank, " \n")
        flags = dict(Document.objects.without_text().values_list("pk", "has_text"))
        self.assertEqual(flags, {with_text.pk: True, never.pk: False, blank.pk: False})

    def test_serializer_refuses_to_lazy_load_deferred_text(self):
        from documents.serializers import DocumentSerializer

        create_document(filename="d.pdf", source_url="https://x.et/d.pdf")
        document = Document.objects.defer("extracted_markdown").get()
        with self.assertRaisesMessage(RuntimeError, "without_text()"):
            DocumentSerializer(document).data  # noqa: B018  # property access triggers serialization
