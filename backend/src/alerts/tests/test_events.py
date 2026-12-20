"""Event capture seam tests (#77): one event per genuinely-new document,
never for re-fetches, zero during a source's initial backfill."""

from pathlib import Path
from tempfile import NamedTemporaryFile
from unittest.mock import patch

from django.test import TestCase

from alerts.models import AlertEvent
from alerts.services.events import record_new_document_event
from documents.connectors.base import DiscoveredItem
from documents.connectors.nbe import NbePdfConnector
from documents.models import Source
from documents.services import etl
from documents.tests.factories import create_document, source


class _DiscoveringConnector(NbePdfConnector):
    def __init__(self, items, **kwargs):
        super().__init__(**kwargs)
        self.items = items
        self.pages_visited = 1

    def discover(self):
        return iter(self.items)


def _item(url: str, title: str = "Seed") -> DiscoveredItem:
    return DiscoveredItem(
        source_url=url,
        title=title,
        category="Test",
        source_page="https://nbe.gov.et/mandates/directives/",
        upload_year=None,
        upload_month=None,
    )


class RecordNewDocumentEventTests(TestCase):
    def test_creates_exactly_one_event_per_document(self):
        nbe = source("nbe")
        Source.objects.filter(pk=nbe.pk).update(backfill_completed=True)
        doc = create_document(source=nbe, source_url="https://example.com/new.pdf")

        record_new_document_event(doc)
        record_new_document_event(doc)

        self.assertEqual(AlertEvent.objects.filter(document=doc).count(), 1)

    def test_no_event_while_source_backfill_incomplete(self):
        doc = create_document(source_url="https://example.com/backfill.pdf")
        self.assertFalse(doc.source.backfill_completed)

        record_new_document_event(doc)

        self.assertEqual(AlertEvent.objects.count(), 0)

    def test_event_after_backfill_completed(self):
        src = source("nbe")
        Source.objects.filter(pk=src.pk).update(backfill_completed=True)
        doc = create_document(source=src, source_url="https://example.com/live.pdf")

        record_new_document_event(doc)

        self.assertEqual(AlertEvent.objects.filter(document=doc).count(), 1)


class HarvestEventCaptureTests(TestCase):
    """The hook lives in the harvest pipeline (created=True path only)."""

    @patch("documents.services.etl.time.sleep")
    @patch("documents.services.etl.download_pdf_to_file")
    def _harvest(self, urls, mock_download_pdf_to_file, mock_sleep):
        temp_file = NamedTemporaryFile(delete=False, suffix=".pdf")
        pdf_path = Path(temp_file.name)
        temp_file.close()
        mock_download_pdf_to_file.return_value = pdf_path

        with patch.object(etl, "extract_pdf_to_text", lambda path, title=None: "# md"):
            return etl.harvest_source(
                _DiscoveringConnector([_item(url) for url in urls])
            )

    @patch("documents.services.etl.time.sleep")
    @patch("documents.services.etl.download_pdf_to_file")
    def test_first_harvest_is_backfill_zero_events(
        self, mock_download_pdf_to_file, mock_sleep
    ):
        nbe = source("nbe")
        self.assertFalse(nbe.backfill_completed)

        summary = self._harvest(
            ["https://example.com/b1.pdf", "https://example.com/b2.pdf"]
        )

        self.assertEqual(summary.documents_created, 2)
        self.assertEqual(AlertEvent.objects.count(), 0)
        # Backfill completion is recorded for the next run.
        self.assertTrue(Source.objects.get(pk=nbe.pk).backfill_completed)

    @patch("documents.services.etl.time.sleep")
    @patch("documents.services.etl.download_pdf_to_file")
    def test_new_documents_after_backfill_create_one_event_each(
        self, mock_download_pdf_to_file, mock_sleep
    ):
        nbe = source("nbe")
        nbe.backfill_completed = True
        nbe.save(update_fields=["backfill_completed"])

        summary = self._harvest(["https://example.com/n1.pdf"])

        self.assertEqual(summary.documents_created, 1)
        self.assertEqual(AlertEvent.objects.count(), 1)

    @patch("documents.services.etl.time.sleep")
    def test_rerunning_harvest_over_existing_corpus_zero_events(self, mock_sleep):
        nbe = source("nbe")
        nbe.backfill_completed = True
        nbe.save(update_fields=["backfill_completed"])
        create_document(
            filename="old.pdf",
            title="Old",
            source_url="https://example.com/old.pdf",
            source=nbe,
            embedded=True,
        )

        summary = etl.harvest_source(
            _DiscoveringConnector([_item("https://example.com/old.pdf")])
        )

        self.assertEqual(summary.documents_created, 0)
        self.assertEqual(AlertEvent.objects.count(), 0)

    @patch("documents.services.etl.time.sleep")
    @patch("documents.services.etl.download_pdf_to_file")
    def test_event_capture_failure_never_fails_harvest(
        self, mock_download_pdf_to_file, mock_sleep
    ):
        nbe = source("nbe")
        nbe.backfill_completed = True
        nbe.save(update_fields=["backfill_completed"])
        temp_file = NamedTemporaryFile(delete=False, suffix=".pdf")
        pdf_path = Path(temp_file.name)
        temp_file.close()
        mock_download_pdf_to_file.return_value = pdf_path

        with patch.object(etl, "extract_pdf_to_text", lambda p, title=None: "# md"):
            with patch(
                "documents.services.etl.record_new_document_event",
                side_effect=RuntimeError("boom"),
            ):
                summary = etl.harvest_source(
                    _DiscoveringConnector([_item("https://example.com/x.pdf")])
                )

        self.assertEqual(summary.documents_created, 1)
