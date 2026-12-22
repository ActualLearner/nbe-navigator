"""Reading scanned PDFs by OCR (#301)."""

import subprocess
import tempfile
from contextlib import contextmanager
from datetime import timedelta
from io import StringIO
from pathlib import Path
from unittest import skipUnless
from unittest.mock import patch

import fitz
import requests
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from documents.models import Document, HarvestRun, Source
from documents.services import ocr
from documents.services.embedding_lock import ocr_run_lock
from documents.services.etl import read_scanned_documents

from .factories import create_document, seed_sources

HEADER = "\t".join(
    "level page_num block_num par_num line_num word_num"
    " left top width height conf text".split()
)


def _tsv(*words: tuple[int, int, int, float, str]) -> str:
    """Tesseract's table from (block, paragraph, line, confidence, word) rows."""
    rows = [
        f"5\t1\t{block}\t{par}\t{line}\t1\t0\t0\t9\t9\t{conf}\t{word}"
        for block, par, line, conf, word in words
    ]
    return "\n".join([HEADER, "4\t1\t1\t1\t1\t0\t0\t0\t9\t9\t-1\t", *rows])


def _text(tsv: str) -> str:
    return ocr.text_from_words(ocr.words_from_tsv(tsv))


class TextFromWordsTests(SimpleTestCase):
    def test_lines_and_paragraphs_are_kept_apart(self):
        text = _text(
            _tsv(
                (1, 1, 1, 96, "Short"),
                (1, 1, 1, 95, "Title"),
                (1, 2, 1, 96, "This"),
                (1, 2, 1, 96, "Directive"),
                (1, 2, 2, 93, "may"),
                (2, 1, 1, 91, '"SBB/97/2025"'),
            )
        )
        self.assertEqual(text, 'Short Title\n\nThis Directive\nmay\n\n"SBB/97/2025"')

    def test_noise_is_dropped(self):
        text = _text(
            _tsv(
                # Dots that lead to a page number in a table of contents.
                (1, 1, 1, 95, "Definitions"),
                (1, 1, 1, 12, "cccccccsees"),
                # A stamp: every word is a guess.
                (2, 1, 1, 48, "PRATPEE"),
                (2, 1, 1, 55, "V3h"),
            )
        )
        self.assertEqual(text, "Definitions")

    def test_a_doubtful_number_in_a_clear_line_is_kept(self):
        words = [(95, "Articles"), (92, "29(3),"), (31, "31(1/a)"), (96, "and")]
        rows = [(1, 1, 1, conf, word) for conf, word in words]
        self.assertEqual(_text(_tsv(*rows)), "Articles 29(3), 31(1/a) and")

    def test_an_empty_page_has_no_text(self):
        self.assertEqual(_text(HEADER), "")


class OcrPdfTests(SimpleTestCase):
    @contextmanager
    def _pdf(self, *page_texts: str):
        """A PDF of page images, like a scanner makes."""
        with tempfile.TemporaryDirectory() as folder, fitz.open() as scan:
            for text in page_texts:
                with fitz.open() as typed:
                    page = typed.new_page()
                    page.insert_text((72, 100), text, fontsize=14)
                    image = page.get_pixmap(dpi=200).tobytes("png")
                scan.new_page().insert_image(fitz.paper_rect("a4"), stream=image)
            path = Path(folder) / "scan.pdf"
            scan.save(path)
            yield path

    def _read(self, *results) -> tuple[str, list[str]]:
        """Read a scan with these Tesseract results; return its text and languages."""
        results = [
            subprocess.CompletedProcess([], 0, stdout=r.encode())
            if isinstance(r, str)
            else r
            for r in results
        ]
        with (
            self._pdf("One", "Two") as path,
            patch.object(ocr.subprocess, "run", side_effect=results) as run,
        ):
            text = ocr.ocr_pdf(path, "T")
        return text, [call.args[0][4] for call in run.call_args_list]

    def test_a_page_that_takes_too_long_is_left_out(self):
        text, _ = self._read(
            subprocess.TimeoutExpired("tesseract", 120),
            _tsv((1, 1, 1, 96, "Second")),
        )
        self.assertEqual(text, "# T\n\n## Page 2\n\nSecond")

    def test_amharic_is_added_only_when_english_is_uncertain(self):
        text, languages = self._read(
            _tsv((1, 1, 1, 95, "Directive")),
            _tsv((1, 1, 1, 61, "NAC")),
            _tsv((1, 1, 1, 93, "ብሔራዊ")),
        )
        self.assertEqual(languages, ["eng", "eng", "eng+amh"])
        self.assertEqual(text, "# T\n\n## Page 1\n\nDirective\n\n## Page 2\n\nብሔራዊ")

    def test_english_is_kept_when_amharic_is_not_clearly_better(self):
        text, _ = self._read(
            _tsv((1, 1, 1, 70, "SBB/97/2025")),
            _tsv((1, 1, 1, 74, "588/97/2025")),
            HEADER,
        )
        self.assertEqual(text, "# T\n\n## Page 1\n\nSBB/97/2025")

    @skipUnless(ocr.is_available(), "needs Tesseract")
    def test_reads_a_real_scan(self):
        first = "Reserve requirements for commercial banks"
        with self._pdf(first, "Effective date of the directive") as path:
            text = ocr.ocr_pdf(path, "SBB/97/2025")
        self.assertEqual(
            text,
            f"# SBB/97/2025\n\n## Page 1\n\n{first}\n\n"
            "## Page 2\n\nEffective date of the directive",
        )


class ReadScannedDocumentsTests(TestCase):
    def setUp(self):
        seed_sources()
        self.addCleanup(patch.stopall)
        patch("documents.services.etl.INTER_REQUEST_DELAY", 0).start()
        patch.object(ocr, "is_available", return_value=True).start()
        self.download = patch(
            "documents.services.etl.download_pdf_to_file",
            side_effect=lambda url, **_: Path(tempfile.mkstemp(suffix=".pdf")[1]),
        ).start()
        self.read = patch.object(
            ocr, "ocr_pdf", return_value="# T\n\n## Page 1\n\nBanks shall hold 7%."
        ).start()

    def _scan(self, name="scan", **fields) -> Document:
        fields = {"extracted_markdown": "", "category": "Directives"} | fields
        return create_document(
            filename=f"{name}.pdf",
            source_url=f"https://nbe.gov.et/{name}.pdf",
            **fields,
        )

    def test_a_scan_gets_text_and_is_queued_for_indexing(self):
        document = self._scan(summary="Appears to be an empty template.", embedded=True)
        self.assertEqual(read_scanned_documents(), (1, 0))
        document.refresh_from_db()
        self.assertIn("Banks shall hold 7%.", document.extracted_markdown)
        self.assertIsNone(document.summary)
        self.assertFalse(document.embedded)
        self.assertIsNotNone(document.ocr_at)
        self.assertFalse(self.read.call_args.args[0].exists(), "temporary PDF is kept")

    def test_only_scans_are_read_and_only_once(self):
        self._scan("has-text", extracted_markdown="# Text")
        self._scan("never-harvested", extracted_markdown=None)
        self._scan("amharic", english_extracted=False)
        self._scan("tried", ocr_at=timezone.now())
        self._scan("waiting", next_fetch_at=timezone.now() + timedelta(hours=1))
        self._scan("page", doc_kind=Document.DocKind.HTML_PAGE)
        self.assertEqual(read_scanned_documents(), (0, 0))
        self.download.assert_not_called()

    def test_a_scan_without_readable_text_is_not_tried_again(self):
        document = self._scan()
        self.read.return_value = ""
        self.assertEqual(read_scanned_documents(), (1, 0))
        document.refresh_from_db()
        self.assertEqual(document.extracted_markdown, "")
        self.assertEqual(read_scanned_documents(), (0, 0))

    def test_an_amharic_scan_keeps_no_text(self):
        document = self._scan()
        self.read.return_value = "# T\n\n## Page 1\n\n" + "የኢትዮጵያ ብሔራዊ ባንክ መመሪያ " * 20
        read_scanned_documents()
        document.refresh_from_db()
        self.assertEqual(document.extracted_markdown, "")
        self.assertFalse(document.english_extracted)

    def test_a_failed_download_waits_before_the_next_try(self):
        document = self._scan()
        self.download.side_effect = requests.ConnectionError("down")
        # An institution's site that is down is no fault of ours: no error report.
        with self.assertNoLogs("documents.services.etl", "ERROR"):
            self.assertEqual(read_scanned_documents(), (0, 1))
        document.refresh_from_db()
        self.assertIsNone(document.ocr_at)
        self.assertGreater(document.next_fetch_at, timezone.now())
        self.assertEqual(read_scanned_documents(), (0, 0))

    def test_rules_are_read_first_then_the_newest(self):
        self._scan("report", category="Annual Report", upload_year=2026)
        self._scan("old-law", upload_year=2010, category="Proclamation")
        self._scan("new-law", upload_year=2025)
        read_scanned_documents()
        self.assertEqual(
            [call.args[0].rsplit("/", 1)[1] for call in self.download.call_args_list],
            ["new-law.pdf", "old-law.pdf", "report.pdf"],
        )

    def test_the_deadline_stops_new_documents(self):
        self._scan()
        self.assertEqual(read_scanned_documents(deadline=0.0), (0, 0))
        self.download.assert_not_called()

    def test_two_passes_do_not_read_the_same_scans(self):
        self._scan()
        with ocr_run_lock():
            self.assertEqual(read_scanned_documents(), (0, 0))
        self.assertEqual(read_scanned_documents(), (1, 0))

    def test_the_sync_command_reads_scans_and_counts_them(self):
        self._scan()
        call_command(
            "sync_docs", "--source", "nbe", "--stage", "ocr", stdout=StringIO()
        )
        self.assertEqual(HarvestRun.objects.get().extracted, 1)

    def test_reads_one_source_when_asked(self):
        self._scan()
        mor = Source.objects.get(slug="mor")
        self.assertEqual(read_scanned_documents(source=mor), (0, 0))

    def test_without_tesseract_nothing_is_marked_as_read(self):
        document = self._scan()
        ocr.is_available.return_value = False
        self.assertEqual(read_scanned_documents(), (0, 0))
        document.refresh_from_db()
        self.assertIsNone(document.ocr_at)

    def test_the_api_says_when_text_comes_from_a_scan(self):
        document = self._scan()
        url = reverse("document-detail", args=[document.pk])
        self.assertFalse(self.client.get(url).data["text_from_scan"])
        read_scanned_documents()
        self.assertTrue(self.client.get(url).data["text_from_scan"])
