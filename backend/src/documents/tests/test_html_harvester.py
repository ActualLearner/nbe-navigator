"""HTML page harvesting: trafilatura extraction, hash, short-circuit."""

import hashlib
from unittest.mock import patch

import requests
from django.test import TestCase
from documents.services.html_harvester import (
    MIN_EXTRACT_CHARS,
    extract_markdown,
    harvest_html_page,
)
from documents.tests.factories import create_document
from documents.tests.test_language_filter import AMHARIC_BLOCK

PAGE_HTML = """
<html><body>
<nav><a href="/">Home</a><a href="/news/">News</a>አማርኛ</nav>
<main><h1>Vision, Mission and Mandates</h1>
<p>The National Bank of Ethiopia is the central bank of the country. It was
established in 1963 and has carried the mandate of monetary policy ever
since, regulating banks and insurers across the federation.</p>
</main>
<footer>Copyright NBE</footer>
</body></html>
"""

# Long enough to clear MIN_EXTRACT_CHARS once boilerplate is stripped.
BOILERPLATE_PAGE = """
<html><body>
<nav>Skip to content Foreign Exchange Reform Consumer Protection Search አማርኛ</nav>
<article><h2>Mandate of the Bank</h2><p>Over the course of past six decades,
which have seen several changes and reforms, the National Bank of Ethiopia
has discharged its responsibilities, promoted monetary stability and a
sound financial system, and fostered a payments system that people trust.</p></article>
<footer>Footer nav links here</footer>
</body></html>
"""


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class _FakeResponse:
    def __init__(self, text: str):
        self.text = text

    def raise_for_status(self):
        return None


class _FakeSession:
    def __init__(self, pages: dict[str, str]):
        self.pages = pages

    def get(self, url, timeout=None, **kwargs):
        return _FakeResponse(self.pages[url])


class ExtractMarkdownTests(TestCase):
    def test_strips_nav_and_boilerplate(self):
        markdown = extract_markdown(PAGE_HTML)
        self.assertIsNotNone(markdown)
        self.assertIn("central bank", markdown)
        self.assertNotIn("Skip to content", markdown)
        self.assertNotIn("Copyright NBE", markdown)

    def test_returns_none_for_empty_extraction(self):
        self.assertIsNone(extract_markdown("<html><body></body></html>"))

    def test_returns_none_when_below_min_chars(self):
        with patch("documents.services.html_harvester.MIN_EXTRACT_CHARS", 10_000):
            self.assertIsNone(extract_markdown(BOILERPLATE_PAGE))

    def test_caps_oversized_extraction(self):
        with patch("documents.services.html_harvester.MAX_EXTRACT_CHARS", 100):
            markdown = extract_markdown(BOILERPLATE_PAGE)
        self.assertIsNotNone(markdown)
        self.assertLessEqual(len(markdown), 100)


class HarvestHtmlPageTests(TestCase):
    URL = "https://nbe.gov.et/vision-mission-and-mandates-of-nbe/"

    def _doc(self, **kwargs):
        defaults = dict(
            filename="page.html",
            title="Vision Mission",
            source_url=self.URL,
            doc_kind="html_page",
        )
        defaults.update(kwargs)
        return create_document(**defaults)

    def test_first_harvest_persists_markdown_and_hash(self):
        doc = self._doc()
        session = _FakeSession({self.URL: BOILERPLATE_PAGE})

        status, error = harvest_html_page(doc, session=session)

        self.assertEqual(status, "updated")
        self.assertIsNone(error)
        doc.refresh_from_db()
        self.assertIn("Mandate of the Bank", doc.extracted_markdown)
        self.assertEqual(doc.content_hash, _sha(doc.extracted_markdown))
        # Not yet embedded — the embed stage picks it up.
        self.assertFalse(doc.embedded)

    def test_unchanged_page_skips_reembed(self):
        doc = self._doc()
        session = _FakeSession({self.URL: BOILERPLATE_PAGE})
        harvest_html_page(doc, session=session)
        doc.refresh_from_db()
        doc.embedded = True
        doc.save(update_fields=["embedded"])

        status, error = harvest_html_page(doc, session=session)

        self.assertEqual(status, "unchanged")
        doc.refresh_from_db()
        # Short-circuit: embedded flag untouched — no re-embedding queued.
        self.assertTrue(doc.embedded)

    def test_changed_page_resets_embedded_flag(self):
        doc = self._doc()
        harvest_html_page(doc, session=_FakeSession({self.URL: BOILERPLATE_PAGE}))
        doc.refresh_from_db()
        doc.embedded = True
        doc.save(update_fields=["embedded"])
        old_hash = doc.content_hash

        revised = BOILERPLATE_PAGE.replace(
            "payments system that people trust",
            "payments system Ethiopians rely on every day",
        )
        status, error = harvest_html_page(
            doc, session=_FakeSession({self.URL: revised})
        )

        self.assertEqual(status, "updated")
        doc.refresh_from_db()
        self.assertNotEqual(doc.content_hash, old_hash)
        self.assertIn("rely on every day", doc.extracted_markdown)
        # Re-embed queued via upsert semantics in embed_document.
        self.assertFalse(doc.embedded)

    def test_fetch_failure_is_a_failsafe_error(self):
        doc = self._doc()

        class _BrokenSession:
            def get(self, url, timeout=None, **kwargs):
                raise requests.RequestException("connection reset")

        status, error = harvest_html_page(doc, session=_BrokenSession())

        self.assertEqual(status, "error")
        self.assertIn("connection reset", error)
        doc.refresh_from_db()
        self.assertIsNone(doc.extracted_markdown)

    def test_too_short_extraction_is_skipped_with_warning(self):
        doc = self._doc()
        session = _FakeSession({self.URL: "<html><body><p>Hi</p></body></html>"})

        with patch("documents.services.html_harvester.logger") as mock_logger:
            status, error = harvest_html_page(doc, session=session)

        self.assertEqual(status, "skipped")
        self.assertIn(self.URL, error)
        mock_logger.warning.assert_called_once()
        doc.refresh_from_db()
        self.assertIsNone(doc.extracted_markdown)


class MinExtractConstantTests(TestCase):
    def test_min_extract_chars_is_positive(self):
        self.assertGreater(MIN_EXTRACT_CHARS, 0)


class EnglishOnlyHtmlHarvestTests(TestCase):
    """Amharic blocks are stripped from HTML pages too (#69, D4/D5)."""

    URL = "https://nbe.gov.et/amharic-notice/"

    BILINGUAL_PAGE = """
<html><body>
<main><h1>Public Notice</h1>
<p>%s</p>
<p>The National Bank of Ethiopia hereby informs the public that the license
of the institution has been revoked with effect from today, and all
customers are advised to settle their outstanding matters directly with
the appointed liquidator at the head office in Addis Ababa.</p>
</main>
</body></html>
""" % (
        (AMHARIC_BLOCK + " ") * 8
    )

    ALL_AMHARIC_PAGE = """
<html><body>
<main><h1>የባንክ መግለጫ</h1>
<p>%s</p>
</main>
</body></html>
""" % (
        (AMHARIC_BLOCK + " ") * 8
    )

    def _doc(self):
        return create_document(
            filename="notice.html",
            title="Notice",
            source_url=self.URL,
            doc_kind="html_page",
        )

    def test_bilingual_page_stores_english_only(self):
        doc = self._doc()
        session = _FakeSession({self.URL: self.BILINGUAL_PAGE})

        status, error = harvest_html_page(doc, session=session)

        self.assertEqual(status, "updated")
        self.assertIsNone(error)
        doc.refresh_from_db()
        self.assertNotIn(AMHARIC_BLOCK[:10], doc.extracted_markdown)
        self.assertIn("appointed liquidator", doc.extracted_markdown)
        self.assertTrue(doc.english_extracted)
        # Hash stays consistent with the stored (filtered) markdown.
        self.assertEqual(doc.content_hash, _sha(doc.extracted_markdown))

    def test_all_amharic_page_is_flagged(self):
        doc = self._doc()
        session = _FakeSession({self.URL: self.ALL_AMHARIC_PAGE})

        status, error = harvest_html_page(doc, session=session)

        self.assertEqual(status, "updated")
        doc.refresh_from_db()
        self.assertFalse(doc.english_extracted)
        self.assertEqual(doc.extracted_markdown, "")

    def test_amharic_page_is_not_queued_for_embedding(self):
        doc = self._doc()
        harvest_html_page(doc, session=_FakeSession({self.URL: self.ALL_AMHARIC_PAGE}))

        from documents.services import etl

        embed_ok, _ = etl.embed_pending_documents()
        self.assertEqual(embed_ok, 0)
