"""What's new: library order, freshness and the RSS feed (#267)."""

from datetime import date, timedelta
from xml.etree import ElementTree

from django.test import TestCase, override_settings
from django.utils import timezone

from documents.models import Document, HarvestRun
from documents.tests.factories import create_document, seed_sources, source


def _document(title: str, *, found_days_ago: int = 0, **fields) -> Document:
    document = create_document(
        title=title, source_url=f"https://nbe.gov.et/{title}.pdf", **fields
    )
    Document.objects.filter(pk=document.pk).update(
        created_at=timezone.now() - timedelta(days=found_days_ago)
    )
    return document


class LibraryStatusTests(TestCase):
    def setUp(self):
        seed_sources()

    def _status(self) -> dict:
        response = self.client.get("/api/documents/status/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Cache-Control"], "public, max-age=60")
        return response.json()

    def _run(self, slug: str, *, minutes_ago: int, discovered: int):
        finished = timezone.now() - timedelta(minutes=minutes_ago)
        HarvestRun.objects.create(
            source=source(slug), finished_at=finished, discovered=discovered
        )
        return finished

    def test_counts_library_documents_per_source(self):
        _document("a", embedded=True)
        _document("b")
        _document("c", source=source("mor"), embedded=True)
        _document("page", embedded=True, doc_kind=Document.DocKind.HTML_PAGE)
        copy = _document("copy", doc_kind=Document.DocKind.DUPLICATE)
        self.assertEqual(self.client.get(f"/api/documents/{copy.pk}/").status_code, 404)
        self.assertEqual(self.client.get("/api/documents/").json()["count"], 3)
        status = self._status()
        self.assertEqual((status["documents"], status["searchable"]), (3, 2))
        by_slug = {s["slug"]: s for s in status["sources"]}
        self.assertEqual(
            (by_slug["nbe"]["documents"], by_slug["nbe"]["searchable"]), (2, 1)
        )
        self.assertEqual(by_slug["esx"]["documents"], 0)

    def test_only_a_run_that_saw_the_source_counts_as_a_check(self):
        self.assertIsNone(self._status()["last_checked_at"])
        seen = self._run("esx", minutes_ago=90, discovered=11)
        self._run("esx", minutes_ago=30, discovered=0)  # the site was down
        self._run("nbe", minutes_ago=5, discovered=0)  # only read scans
        status = self._status()
        expected = seen.isoformat().replace("+00:00", "Z")
        self.assertEqual(status["last_checked_at"], expected)
        by_slug = {s["slug"]: s["last_checked_at"] for s in status["sources"]}
        self.assertEqual((by_slug["esx"], by_slug["nbe"]), (expected, None))


class PublicationDateTests(TestCase):
    def test_a_date_that_only_names_a_month_is_not_shown_as_a_day(self):
        for stored, shown in (
            (date(2026, 12, 1), "2026-12"),
            (date(2025, 6, 25), "2025-06-25"),
        ):
            document = _document(shown, publication_date=stored)
            detail = self.client.get(f"/api/documents/{document.pk}/").json()
            self.assertEqual(detail["publication_date"], shown)


@override_settings(SITE_URL="https://birrai.tech")
class FeedTests(TestCase):
    def _items(self) -> list[dict]:
        response = self.client.get("/feed.xml")
        self.assertEqual(response.status_code, 200)
        self.assertIn("application/rss+xml", response["Content-Type"])
        channel = ElementTree.fromstring(response.content).find("channel")
        assert channel is not None
        self.assertEqual(channel.findtext("link"), "https://birrai.tech/new")
        return [{e.tag: e.text for e in item} for item in channel.iter("item")]

    def test_newest_first_then_what_the_library_found_last(self):
        december = {"publication_date": date(2026, 12, 1)}
        _document("old", publication_date=date(2020, 1, 1))
        _document("undated")
        _document("a-found-first", found_days_ago=9, **december)
        _document("b-found-last", found_days_ago=1, **december)
        _document("page", doc_kind=Document.DocKind.HTML_PAGE, **december)
        expected = ["b-found-last", "a-found-first", "old", "undated"]
        self.assertEqual([item["title"] for item in self._items()], expected)
        listed = self.client.get("/api/documents/?sort=-upload_year").json()["results"]
        self.assertEqual([d["title"] for d in listed], expected)

    def test_text_from_a_pdf_cannot_break_the_feed(self):
        document = _document(
            "Fees & <charges>\x0c", category="Directives", summary="Banks\x0b pay."
        )
        (item,) = self._items()
        self.assertEqual(item["title"], "Fees & <charges>")
        self.assertEqual(
            item["description"], "National Bank of Ethiopia, Directives. Banks pay."
        )
        self.assertEqual(item["link"], f"https://birrai.tech/documents/{document.pk}")
