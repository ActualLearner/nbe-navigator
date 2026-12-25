"""Language separation (D4): deterministic Ethiopic block filtering.

Fixtures are shaped like real pymupdf4llm output — a title heading, page
headings, and content blocks separated by double newlines — per #69's
acceptance criteria ("unit tests with real-shaped fixtures").
"""

from django.test import TestCase

from documents.services.language_filter import (
    NON_ENGLISH_RATIO,
    ethiopic_ratio,
    filter_english_blocks,
    has_english,
    lacks_text_layer,
    readable_text,
    without_amharic_lines,
)

AMHARIC_BLOCK = "ይህ የአማርኛ መግለጫ ነው። ሁሉም ቃላት የኢትዮጵያ ፊደል ይጠቀማሉ።"
ENGLISH_BLOCK = (
    "This directive is issued by the National Bank of Ethiopia pursuant "
    "to Article 25 of the Monetary Proclamation."
)

BILINGUAL_MARKDOWN = "\n\n".join(
    [
        "# Reserve Requirement Directive",
        "## Page 1",
        AMHARIC_BLOCK,
        ENGLISH_BLOCK,
        "## Page 2",
        "የገንዘብ ተቀማጭ ትእዛዝ ቁጥር አንድ የተሰጠ ነው።",
        "1. Every bank shall hold reserves with the Bank at the prescribed ratio.",
    ]
)

ALL_AMHARIC_MARKDOWN = "\n\n".join(
    [
        "# የገንዘብ ተቀማጭ ትእዛዝ",
        "## Page 1",
        AMHARIC_BLOCK,
        "የባንክ ሥራ አስኪያጅ ጽሑፍ በአማርኛ ብቻ የተጻፈ ነው።",
    ]
)


def has_ethiopic(text: str) -> bool:
    return any("\u1200" <= ch <= "\u137f" for ch in text)


class EthiopicRatioTests(TestCase):
    def test_all_ethiopic_is_one(self):
        self.assertEqual(ethiopic_ratio("የገንዘብ ተቀማጭ"), 1.0)

    def test_no_ethiopic_is_zero(self):
        self.assertEqual(ethiopic_ratio(ENGLISH_BLOCK), 0.0)

    def test_whitespace_is_excluded_from_denominator(self):
        # 2 Ethiopic of 4 non-whitespace codepoints.
        self.assertEqual(ethiopic_ratio("ሀሁcd"), 0.5)

    def test_empty_text_is_zero(self):
        self.assertEqual(ethiopic_ratio(""), 0.0)
        self.assertEqual(ethiopic_ratio("   \n  "), 0.0)


class HasEnglishTests(TestCase):
    def test_what_a_question_can_find(self):
        for text, expected in (
            ("The registration threshold is 2,000,000 Birr.", True),
            ("የምዝገባ ወሰን The registration threshold is 2,000,000 Birr.", True),
            ("ታክስ የሚከፈልበት አቅርቦት VAT", False),
            # Amharic in a font from before Unicode, as extracted from a gazette.
            ("¾T>cÖ¨< ¾¨<k“ ðnÉ፡ G) ¾}sS<” eU“ ›É^h”' K) ¾}sS<” Å[Í'", False),
            ("121.6 129.1 113.0 144.8 130.8 93.1 137.9 89.4", False),
            ("Coffee 121.6 129.1 113.0 Oilseeds 130.8 93.1", True),
            ("", False),
        ):
            with self.subTest(text=text):
                self.assertEqual(has_english(text), expected)


class WithoutAmharicLinesTests(TestCase):
    def test_a_law_in_both_languages_keeps_its_english(self):
        english = "The rate of value added tax is 15 percent."
        self.assertEqual(
            without_amharic_lines(f"የተጨማሪ እሴት ታክስ ነው\n{english}\n፲፭ በመቶ ይሆናል"), english
        )

    def test_text_in_amharic_alone_stays(self):
        self.assertEqual(without_amharic_lines("ታክስ ከፋይ\n12"), "ታክስ ከፋይ\n12")


class FilterEnglishBlocksTests(TestCase):
    def test_english_only_passes_through_byte_identical(self):
        markdown = "\n\n".join(
            [
                "# Reserve Requirement Directive",
                "## Page 1",
                ENGLISH_BLOCK,
                "Issued December 31, 2025.",
            ]
        )
        result = filter_english_blocks(markdown)
        self.assertEqual(result.markdown, markdown)
        self.assertTrue(result.is_english)
        self.assertEqual(result.dropped_blocks, 0)

    def test_amharic_blocks_are_dropped_english_kept(self):
        result = filter_english_blocks(BILINGUAL_MARKDOWN)
        self.assertFalse(has_ethiopic(result.markdown))
        self.assertIn("National Bank of Ethiopia", result.markdown)
        self.assertIn("prescribed ratio", result.markdown)
        self.assertEqual(result.dropped_blocks, 2)
        self.assertTrue(result.is_english)

    def test_all_amharic_document_is_flagged(self):
        result = filter_english_blocks(ALL_AMHARIC_MARKDOWN)
        self.assertFalse(result.is_english)
        self.assertFalse(has_ethiopic(result.markdown))
        # Only the extractor's structural heading (no Ethiopic) survives.
        self.assertEqual(result.markdown, "## Page 1")

    def test_heavily_ethiopic_document_is_flagged(self):
        # >90% Ethiopic overall: flagged non-English even though a small
        # English block survives filtering (D4/D5).
        markdown = "\n\n".join([AMHARIC_BLOCK * 5, "Signed: the Governor."])
        result = filter_english_blocks(markdown)
        self.assertFalse(result.is_english)
        self.assertEqual(result.markdown, "Signed: the Governor.")

    def test_block_at_half_ratio_is_kept(self):
        result = filter_english_blocks("ሀሁcd")
        self.assertEqual(result.markdown, "ሀሁcd")

    def test_block_above_half_ratio_is_dropped(self):
        # 3 Ethiopic of 5 non-whitespace codepoints = 0.6.
        result = filter_english_blocks("ሀሁሂcd\n\nplain text")
        self.assertEqual(result.markdown, "plain text")
        self.assertEqual(result.dropped_blocks, 1)

    def test_ratio_threshold_constant(self):
        self.assertEqual(NON_ENGLISH_RATIO, 0.9)

    def test_empty_input(self):
        result = filter_english_blocks("")
        self.assertEqual(result.markdown, "")
        self.assertTrue(result.is_english)

    def test_none_input(self):
        result = filter_english_blocks(None)
        self.assertEqual(result.markdown, "")
        self.assertTrue(result.is_english)

    def test_filtering_is_idempotent(self):
        once = filter_english_blocks(BILINGUAL_MARKDOWN)
        twice = filter_english_blocks(once.markdown)
        self.assertEqual(twice.markdown, once.markdown)


class ReadableTextTests(TestCase):
    def test_keeps_english_and_amharic_lines_once_without_headings(self):
        # The third line is Amharic in a font from before Unicode.
        lines = [
            ENGLISH_BLOCK,
            AMHARIC_BLOCK,
            "f r-g-t^^q &qohailfq L'F.nl[h",
            "12 | 7.5",
        ]
        markdown = "# Title\n\n" + "\n\n".join(
            f"## Page {n}\n\n" + "\n\n".join(lines) for n in (1, 2)
        )
        self.assertEqual(readable_text(markdown), f"{ENGLISH_BLOCK}\n{AMHARIC_BLOCK}")

    def test_only_a_file_with_next_to_nothing_on_its_pages_lacks_a_text_layer(self):
        page = "## Page {}\n\n{}"
        for text, expected in (
            (ENGLISH_BLOCK, False),
            (AMHARIC_BLOCK, False),
            ("7", True),
        ):
            with self.subTest(text=text):
                self.assertEqual(
                    lacks_text_layer(f"# Title\n\n{page.format(1, text)}"), expected
                )
        # Without page headings it is a web page or an older text: never a scan.
        self.assertFalse(lacks_text_layer("# Title"))
