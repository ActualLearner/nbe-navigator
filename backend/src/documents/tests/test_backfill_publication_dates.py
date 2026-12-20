"""backfill_publication_dates re-derivation behaviour (#94).

After the #94 parser re-ranking, rows whose publication_date was derived
from a title listing-date must be re-parsed on the next idempotent pass:
corrected to the content/path value, or cleared when nothing supports them.
"""

from datetime import date

from django.core.management import call_command
from django.test import TestCase

from documents.tests.factories import create_document


class BackfillPublicationDatesTests(TestCase):
    def _run(self, dry_run=False):
        call_command("backfill_publication_dates", dry_run=dry_run)

    def test_listing_signal_date_downgrades_to_content_date(self):
        doc = create_document(
            filename="fis.pdf",
            title="FIS/02/2020",
            source_url="https://nbe.gov.et/uploads/2023/04/fis.pdf",
            upload_year=2023,
            upload_month=4,
            publication_date=date(2023, 4, 25),
            extracted_markdown="# FIS\n\n## Page 1\n\nIssued December 5, 2020.",
        )

        self._run()
        doc.refresh_from_db()
        self.assertEqual(doc.publication_date, date(2020, 12, 5))

    def test_unsupported_date_is_cleared(self):
        doc = create_document(
            filename="notice.pdf",
            title="Notice",
            source_url="https://nbe.gov.et/uploads/notice.pdf",
            publication_date=date(2023, 4, 25),
            extracted_markdown="# Notice\n\n## Page 1\n\nNo date here.",
        )

        self._run()
        doc.refresh_from_db()
        self.assertIsNone(doc.publication_date)

    def test_undated_documents_stay_undated(self):
        doc = create_document(
            filename="scan.pdf",
            title="Scanned notice",
            source_url="https://nbe.gov.et/uploads/scan.pdf",
            extracted_markdown="",
        )

        self._run()
        doc.refresh_from_db()
        self.assertIsNone(doc.publication_date)

    def test_correct_values_are_left_alone(self):
        doc = create_document(
            filename="dated.pdf",
            title="Directive",
            source_url="https://nbe.gov.et/uploads/2025/12/dated.pdf",
            publication_date=date(2025, 12, 31),
            extracted_markdown="# D\n\n## Page 1\n\nIssued December 31, 2025.",
        )

        self._run()
        doc.refresh_from_db()
        self.assertEqual(doc.publication_date, date(2025, 12, 31))

    def test_second_run_makes_no_changes(self):
        doc = create_document(
            filename="fis2.pdf",
            title="FIS/02/2020",
            source_url="https://nbe.gov.et/uploads/2023/04/fis2.pdf",
            publication_date=date(2023, 4, 25),
            extracted_markdown="# FIS\n\n## Page 1\n\nNo date.",
        )
        self._run()
        doc.refresh_from_db()
        first = doc.updated_at, doc.publication_date

        self._run()
        doc.refresh_from_db()
        self.assertEqual((doc.updated_at, doc.publication_date), first)

    def test_dry_run_writes_nothing(self):
        doc = create_document(
            filename="fis3.pdf",
            title="FIS/02/2020",
            source_url="https://nbe.gov.et/uploads/2023/04/fis3.pdf",
            publication_date=date(2023, 4, 25),
            extracted_markdown="# FIS\n\n## Page 1\n\nNo date.",
        )

        self._run(dry_run=True)
        doc.refresh_from_db()
        self.assertEqual(doc.publication_date, date(2023, 4, 25))
