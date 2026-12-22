"""Chunks know the PDF pages they came from (#269)."""

import random

import fitz
from django.test import SimpleTestCase

from documents.services.chunking import _splitter, split_markdown
from documents.services.extractor import extract_bytes_to_text, markdown_has_content


def _page(number: int, body: str) -> str:
    return f"## Page {number}\n\n{body}"


def _sentences(tag: str, count: int) -> str:
    return "\n\n".join(f"{tag} sentence {i} about banking rules." for i in range(count))


class SplitMarkdownTests(SimpleTestCase):
    def test_a_chunk_reports_the_pages_it_starts_and_ends_on(self):
        markdown = "\n\n".join(
            ["# Directive", _page(1, _sentences("one", 30)), _page(2, "Short page.")]
            + [_page(3, _sentences("three", 30))]
        )
        for chunk in split_markdown(markdown):
            tags = {
                tag
                for tag, page in (("one", 1), ("Short", 2), ("three", 3))
                if tag in chunk.text and chunk.page <= page <= chunk.page_end
            }
            with self.subTest(chunk=chunk.text[:40]):
                self.assertEqual(
                    tags, {t for t in ("one", "Short", "three") if t in chunk.text}
                )
        pages = [(c.page, c.page_end) for c in split_markdown(markdown)]
        self.assertEqual(pages[0], (1, 1))  # begins on the title line
        self.assertIn((1, 3), pages)
        self.assertEqual(pages[-1], (3, 3))

    def test_repeated_text_gets_its_own_page(self):
        body = _sentences("same", 24)  # one chunk per page, identical every time
        markdown = "\n\n".join(_page(n, body) for n in range(1, 6))
        starts = [chunk.page for chunk in split_markdown(markdown)]
        self.assertEqual(starts, sorted(starts))
        self.assertEqual(set(starts), {1, 2, 3, 4, 5})

    def test_a_heading_that_ends_a_chunk_does_not_count(self):
        # Page 2 is one long paragraph, so its heading is left behind.
        markdown = "\n\n".join([_page(1, "First page."), _page(2, "x" * 1500)])
        first = split_markdown(markdown)[0]
        self.assertTrue(first.text.endswith("## Page 2"))
        self.assertEqual((first.page, first.page_end), (1, 1))

    def test_text_without_pages_has_none(self):
        (chunk,) = split_markdown("# History\n\nModern banking began in 1906.")
        self.assertEqual((chunk.page, chunk.page_end), (None, None))
        self.assertEqual(chunk.page_metadata(), {})

    def test_every_chunk_of_any_text_can_be_located(self):
        rng = random.Random(269)
        words = ["a", "bank", "x" * 40, "y" * 1100, "\n", "\n\n", "  ", "1.", "bank\n"]
        for _ in range(60):
            pages = [
                _page(n, " ".join(rng.choices(words, k=rng.randint(0, 60))))
                for n in range(1, rng.randint(2, 8))
            ]
            markdown = "\n\n".join(pages)
            chunks = split_markdown(markdown)
            self.assertEqual([c.text for c in chunks], _splitter.split_text(markdown))
            starts = [c.page for c in chunks]
            self.assertEqual(starts, sorted(starts))
            self.assertTrue(all(c.page <= c.page_end for c in chunks))


class ExtractedPageNumberTests(SimpleTestCase):
    def _pdf(self, *texts: str) -> bytes:
        pdf = fitz.open()
        for text in texts:
            pdf.new_page().insert_text((72, 72), text)
        return pdf.tobytes()

    def test_pages_are_numbered_as_a_pdf_viewer_numbers_them(self):
        text = "Every bank shall hold the reserves that are named on the"
        markdown = extract_bytes_to_text(
            self._pdf(f"{text} first sheet.", "", f"{text} third sheet."), "T"
        )
        self.assertEqual(
            markdown,
            f"# T\n\n## Page 1\n\n{text} first sheet.\n\n"
            f"## Page 3\n\n{text} third sheet.",
        )

    def test_a_scan_with_a_watermark_counts_as_a_scan(self):
        """SBB/94/2025: 72 scanned pages, each with a page number as its only text."""
        self.assertEqual(extract_bytes_to_text(self._pdf("www.law.com", "2", "3")), "")

    def test_a_pdf_without_text_yields_nothing(self):
        self.assertFalse(markdown_has_content(extract_bytes_to_text(self._pdf("", ""))))
