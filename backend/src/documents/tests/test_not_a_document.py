"""What isn't a document stays out of the library, whatever its address says.

In December 2026 test pages, scripts and text files from an institution's site were
listed as its newest documents.
"""

from datetime import timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

from django.core.management import CommandError, call_command
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from alerts.models import AlertEvent
from alerts.services.events import news
from documents.connectors.base import DiscoveredItem
from documents.connectors.nbe import NbePdfConnector
from documents.models import Document
from documents.services.errors import NotADocumentError
from documents.services.etl import harvest_source
from documents.services.extractor import extract_pdf_to_text
from documents.services.pdf_harvester import download_pdf_to_file
from documents.tests.factories import create_document, source

URL = "https://nbe.gov.et/files/plan.pdf"


def _site_serving(body: bytes) -> MagicMock:
    response = MagicMock(headers={})
    response.__enter__.return_value = response
    response.iter_content.return_value = [body]
    return MagicMock(get=MagicMock(return_value=response))


class DownloadTests(SimpleTestCase):
    def test_web_pages_and_scripts_are_refused(self):
        for body in (b"<!DOCTYPE html><p>Hi</p>", b"<?php echo 1;", b"{{7*7}}", b""):
            with (
                self.subTest(body),
                patch.object(Path, "unlink", autospec=True) as unlink,
                self.assertRaises(NotADocumentError),
            ):
                download_pdf_to_file(URL, session=_site_serving(body))
            unlink.assert_called_once()
            unlink.call_args[0][0].unlink()

    def test_pdf_and_word_files_are_kept(self):
        # Some PDFs begin with a few stray bytes.
        for body in (b"%PDF-1.7 ...", b"\r\n\r\n%PDF-1.4 ...", b"PK\x03\x04..."):
            with self.subTest(body):
                path = download_pdf_to_file(URL, session=_site_serving(body))
                self.addCleanup(path.unlink)
                self.assertEqual(path.read_bytes(), body)

    def test_a_damaged_pdf_is_not_a_document(self):
        path = download_pdf_to_file(URL, session=_site_serving(b"%PDF-1.4\nnothing"))
        self.addCleanup(path.unlink)
        with self.assertRaises(NotADocumentError):
            extract_pdf_to_text(path)


class ListingTests(TestCase):
    def setUp(self):
        self.source = source()
        self.source.backfill_completed = True
        self.source.save()

    def _harvest(self, body: bytes):
        class OneItem(NbePdfConnector):
            def discover(self):
                yield DiscoveredItem(
                    source_url=URL,
                    title="Plan probe",
                    category="Plans",
                    source_page="https://nbe.gov.et/plans/",
                    upload_year=None,
                    upload_month=None,
                )

        with (
            patch(
                "documents.services.etl.build_requests_session",
                return_value=_site_serving(body),
            ),
            patch("documents.services.etl.time.sleep"),
        ):
            return harvest_source(OneItem())

    def test_an_upload_that_is_no_document_is_never_shown(self):
        with self.assertNoLogs("documents.services.etl", level="ERROR"):
            summary = self._harvest(b"<html>probe</html>")

        document = Document.objects.get(source_url=URL)
        self.assertEqual(len(summary.errors), 1)
        self.assertEqual(document.fetch_failures, 1)
        self.assertIsNotNone(document.next_fetch_at)
        self.assertFalse(Document.objects.publications().exists())
        self.assertEqual(self.client.get("/api/documents/").json()["count"], 0)
        self.assertEqual(
            self.client.get(f"/api/documents/{document.pk}/").status_code, 404
        )

    def test_nobody_is_alerted_about_it(self):
        self._harvest(b"<html>probe</html>")
        # Long enough for a file that will never have a summary.
        AlertEvent.objects.update(created_at=timezone.now() - timedelta(hours=7))
        self.assertFalse(news().exists())
        Document.objects.update(extracted_markdown="The plan.")
        self.assertTrue(news().exists())

    def test_a_scan_is_listed_before_its_text_is_read(self):
        create_document(source_url=URL, extracted_markdown="")
        self.assertEqual(Document.objects.publications().count(), 1)


class EmbedOneDocumentTests(TestCase):
    def test_only_the_named_document_is_embedded(self):
        chosen, _other = (
            create_document(source_url=f"{URL}?{n}", extracted_markdown="Some text.")
            for n in range(2)
        )
        with patch(
            "documents.services.etl._embed_in_own_loop", return_value=3
        ) as embed:
            embed.side_effect = lambda document, *_: _done(document)
            call_command("sync_docs", source="nbe", stage="embed", document=[chosen.pk])
        self.assertEqual(
            [call.args[0].pk for call in embed.call_args_list], [chosen.pk]
        )

    def test_it_needs_the_embed_stage(self):
        with self.assertRaises(CommandError):
            call_command("sync_docs", source="nbe", document=[1])


async def _done(_document):
    return 3
