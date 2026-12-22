"""Library search finds what people type, not only exact phrases."""

import re

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from documents.tests.factories import create_document

# As a selected column: '("documents_document"."search_vector") AS "search_vector"'.
SEARCH_VECTOR_SENT = re.compile(r'"search_vector"\)* AS ')


class LibrarySearchTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def _doc(self, title, *, text="", year=None, category="Directives", **fields):
        slug = title.lower().replace(" ", "-").replace("/", "-")
        return create_document(
            filename=fields.pop("filename", f"{slug}.pdf"),
            title=title,
            source_url=f"https://nbe.gov.et/files/{len(title)}-{slug}.pdf",
            category=category,
            extracted_markdown=text,
            upload_year=year,
            upload_month=1 if year else None,
            **fields,
        )

    def _search(self, query, **params):
        response = self.client.get(
            "/api/documents/", {"q": query, "sort": "relevance", **params}
        )
        self.assertEqual(response.status_code, 200)
        return response.data

    def _titles(self, query, **params):
        return [row["title"] for row in self._search(query, **params)["results"]]

    def test_a_reference_is_found_however_it_is_written(self):
        title = "SBB/97/2025 – Reserve Requirements"
        self._doc(title, filename="a.pdf")
        self._doc("SBB/84/2022 – Reserve Requirement", filename="b.pdf")
        for query in ("SBB/97/2025", "SBB 97 2025", "sbb-97-2025", "97/2025", "SBB97"):
            expected = [] if query == "SBB97" else [title]
            with self.subTest(query=query):
                self.assertEqual(self._titles(query), expected)

    def test_words_match_in_any_order_and_form(self):
        title = "Reserve Requirements for Banks"
        self._doc(title)
        self._doc("Reserve Management Report")
        for query in ("requirement reserve", "bank reserves", "reserve requirem"):
            with self.subTest(query=query):
                self.assertEqual(self._titles(query), [title])

    def test_titles_come_first_newest_first_then_the_text(self):
        self._doc("Quarterly Bulletin", text="The reserve requirement was cut.")
        self._doc("Reserve Requirement 8th Replacement", year=2022)
        self._doc("Reserve Requirement 9th Replacement", year=2025)
        results = self._search("reserve requirement")["results"]
        self.assertEqual(
            [(row["title"], row["found_in_text"]) for row in results],
            [
                ("Reserve Requirement 9th Replacement", False),
                ("Reserve Requirement 8th Replacement", False),
                ("Quarterly Bulletin", True),
            ],
        )

    def test_the_text_that_is_most_about_it_comes_first(self):
        self._doc("Annual Report", text="Money laundering. " + "Inflation fell. " * 300)
        self._doc("Suspicious Transactions", text="Money laundering is a crime. " * 9)
        self.assertEqual(
            self._titles("money laundering"),
            ["Suspicious Transactions", "Annual Report"],
        )

    def test_spellings_and_short_names_are_understood(self):
        self._doc("Licensing of Microfinance Institutions")
        self._doc("Value Added Tax Proclamation")
        self._doc("Foreign Exchange Directive")
        for query, title in (
            ("microfinance licence", "Licensing of Microfinance Institutions"),
            ("VAT", "Value Added Tax Proclamation"),
            ("forex", "Foreign Exchange Directive"),
        ):
            with self.subTest(query=query):
                self.assertEqual(self._titles(query), [title])

    def test_amharic_titles_are_found_by_word(self):
        title = "የፌደራል ገቢ ግብር አዋጅ (No. 979)"
        self._doc(title, filename="income.pdf")
        for query in ("ግብር ገቢ", "አዋጅ 979"):
            with self.subTest(query=query):
                self.assertEqual(self._titles(query), [title])

    def test_part_of_a_title_word_is_still_found(self):
        self._doc("Microfinance Business")
        self.assertEqual(self._titles("finance"), ["Microfinance Business"])

    def test_a_short_search_matches_whole_words_only(self):
        self._doc("Derivatives Exchanges", year=2026)
        self._doc("VAT Withholding Declaration", year=2010)
        self.assertEqual(self._titles("VAT"), ["VAT Withholding Declaration"])

    def test_symbols_and_stop_words_never_fail(self):
        self._doc("Reserve Requirement")
        for query in ("&", "a | b", "the", "'); --", "reserve:*A & !", "()", "\\", "–"):
            with self.subTest(query=query):
                self._search(query)
        self.assertEqual(
            self._titles("reserve & (requirement)"), ["Reserve Requirement"]
        )

    def test_counts_and_filters_cover_every_match(self):
        self._doc("Reserve Requirement", category="Directives")
        self._doc("Bulletin", text="reserve requirement", category="Reports")
        self._doc("Something else")
        data = self._search("reserve requirement", page_size=1)
        self.assertEqual((data["count"], len(data["results"])), (2, 1))
        self.assertEqual(data["category_counts"], {"Directives": 1, "Reports": 1})
        self.assertEqual(
            self._titles("reserve requirement", category="Reports"), ["Bulletin"]
        )

    def test_other_orders_still_apply_to_a_search(self):
        self._doc("Reserve B", year=2020)
        self._doc("Reserve A", year=2010)
        self.assertEqual(
            self._titles("reserve", sort="title"), ["Reserve A", "Reserve B"]
        )
        self.assertEqual(
            self._titles("reserve", sort="-upload_year"), ["Reserve B", "Reserve A"]
        )

    def test_a_search_without_an_order_uses_best_match(self):
        self._doc("Bulletin", text="reserve")
        self._doc("Reserve Requirement", year=2010)
        response = self.client.get("/api/documents/", {"q": "reserve"})
        self.assertEqual(
            [row["title"] for row in response.data["results"]],
            ["Reserve Requirement", "Bulletin"],
        )

    def test_best_match_without_a_search_is_newest_first(self):
        self._doc("Old", year=2010)
        self._doc("New", year=2025)
        self.assertEqual(self._titles(""), ["New", "Old"])

    def test_a_very_long_document_can_be_saved_and_searched(self):
        words = " ".join(f"ግብር{number}" for number in range(60_000))
        document = self._doc("Long", text=f"penalty {words}")
        self.assertGreater(len(document.extracted_markdown), 400_000)
        self.assertEqual(self._titles("penalty"), ["Long"])

    def test_the_search_vector_is_never_sent_to_the_app(self):
        self._doc("Reserve Requirement")
        with CaptureQueriesContext(connection) as captured:
            self._search("reserve")
        self.assertTrue(any("search_vector" in query["sql"] for query in captured))
        for query in captured:
            self.assertNotRegex(query["sql"], SEARCH_VECTOR_SENT)
