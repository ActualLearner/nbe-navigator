from datetime import date

from django.test import SimpleTestCase, TestCase
from documents.models import Document
from documents.serializers import DocumentSerializer
from documents.services import etl
from documents.services.extractor import markdown_has_content
from documents.services.publication_date import parse_publication_date


class ParsePublicationDateTests(SimpleTestCase):
    def test_month_day_year_in_title(self):
        title = "SBB/98/2025 – Investment on DBE Bonds December 31, 2025"
        self.assertEqual(parse_publication_date("", title=title), date(2025, 12, 31))

    def test_day_of_month_year_in_first_page(self):
        markdown = (
            "# Directive\n\n## Page 1\n\n"
            "This Directive shall enter into force as of the 21st day of July, 2026."
        )
        self.assertEqual(parse_publication_date(markdown), date(2026, 7, 21))

    def test_month_year_only_defaults_to_first_of_month(self):
        self.assertEqual(
            parse_publication_date("", title="Financial literacy July 2024"),
            date(2024, 7, 1),
        )

    def test_day_precision_beats_month_precision_across_sources(self):
        markdown = "# Doc\n\n## Page 1\n\nIssued on 12 March 2025 in Addis Ababa."
        # Title only has month precision; the page-1 full date must win.
        self.assertEqual(
            parse_publication_date(markdown, title="Directive March 2025"),
            date(2025, 3, 12),
        )

    def test_only_first_page_is_searched(self):
        markdown = "# Doc\n\n## Page 1\n\nNo dates here.\n\n## Page 2\n\nMay 4, 2021"
        self.assertIsNone(parse_publication_date(markdown))

    def test_implausible_years_rejected(self):
        self.assertIsNone(parse_publication_date("", title="January 1, 1200"))
        self.assertIsNone(parse_publication_date("", title="January 1, 2300"))

    def test_invalid_calendar_day_rejected(self):
        self.assertIsNone(parse_publication_date("", title="February 30, 2025"))

    def test_no_date_returns_none(self):
        self.assertIsNone(parse_publication_date("# Doc\n\nBody text only."))
        self.assertIsNone(parse_publication_date(None))


class MarkdownHasContentTests(SimpleTestCase):
    def test_heading_skeleton_is_not_content(self):
        skeleton = "# Title\n\n## Page 1\n\n## Page 2\n\n## Page 3"
        self.assertFalse(markdown_has_content(skeleton))

    def test_body_text_is_content(self):
        self.assertTrue(markdown_has_content("# Title\n\n## Page 1\n\nReal text."))

    def test_empty_and_none_are_not_content(self):
        self.assertFalse(markdown_has_content(""))
        self.assertFalse(markdown_has_content(None))


class PersistExtractedMarkdownTests(TestCase):
    def test_persist_sets_publication_date_from_content(self):
        doc = Document.objects.create(
            filename="dated.pdf",
            title="Directive",
            source_url="https://example.com/dated.pdf",
        )
        etl.persist_extracted_markdown(
            doc, "# Directive\n\n## Page 1\n\nIssued December 31, 2025."
        )
        doc.refresh_from_db()
        self.assertEqual(doc.publication_date, date(2025, 12, 31))

    def test_persist_leaves_date_null_when_unparsable(self):
        doc = Document.objects.create(
            filename="undated.pdf",
            title="Notice",
            source_url="https://example.com/undated.pdf",
        )
        etl.persist_extracted_markdown(doc, "# Notice\n\n## Page 1\n\nNo date.")
        doc.refresh_from_db()
        self.assertIsNone(doc.publication_date)


class PublicationDateSerializationTests(TestCase):
    def test_serializer_prefers_parsed_date_over_upload_path(self):
        doc = Document.objects.create(
            filename="doc.pdf",
            title="Doc",
            source_url="https://example.com/doc.pdf",
            upload_year=2024,
            upload_month=5,
            publication_date=date(2026, 7, 21),
        )
        data = DocumentSerializer(doc, context={}).data
        self.assertEqual(data["publication_date"], "2026-07-21")
        self.assertEqual(data["metadata"]["publication_year"], 2026)
        self.assertEqual(data["metadata"]["publication_month"], 7)

    def test_serializer_falls_back_to_upload_path(self):
        doc = Document.objects.create(
            filename="doc2.pdf",
            title="Doc 2",
            source_url="https://example.com/doc2.pdf",
            upload_year=2024,
            upload_month=5,
        )
        data = DocumentSerializer(doc, context={}).data
        self.assertEqual(data["publication_date"], "2024-05")


class NewestPublishedSortTests(TestCase):
    def test_sort_prefers_parsed_dates_and_mixes_fallback(self):
        older = Document.objects.create(
            filename="older.pdf",
            title="Older",
            source_url="https://example.com/older.pdf",
            upload_year=2026,
            upload_month=1,
        )
        newer = Document.objects.create(
            filename="newer.pdf",
            title="Newer",
            source_url="https://example.com/newer.pdf",
            upload_year=2025,
            upload_month=3,
            publication_date=date(2026, 7, 21),
        )
        undated = Document.objects.create(
            filename="undated.pdf",
            title="Undated",
            source_url="https://example.com/undated.pdf",
        )

        response = self.client.get("/api/documents/", {"sort": "-upload_year"})
        self.assertEqual(response.status_code, 200)
        ids = [row["id"] for row in response.data["results"]]
        self.assertEqual(ids, [newer.pk, older.pk, undated.pk])

    def test_year_filter_uses_effective_publication_year(self):
        Document.objects.create(
            filename="a.pdf",
            title="A",
            source_url="https://example.com/a.pdf",
            upload_year=2024,
            upload_month=5,
            publication_date=date(2026, 7, 21),
        )
        Document.objects.create(
            filename="b.pdf",
            title="B",
            source_url="https://example.com/b.pdf",
            upload_year=2024,
            upload_month=5,
        )
        response = self.client.get("/api/documents/", {"year_from": "2026"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["filename"], "a.pdf")
