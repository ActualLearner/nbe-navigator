"""Link texts and file names found on the official sites, Dec 2026."""

from django.test import SimpleTestCase, TestCase

from documents.models import Document
from documents.services.pdf_harvester import register_document
from documents.services.titles import readable_title
from documents.tests.factories import source
from documents.tests.test_etl import _item


class ReadableTitleTests(SimpleTestCase):
    def test_link_phrases_give_way_to_the_file_name(self):
        for link_text, file_name, title in (
            (
                "Read Here",
                "ESX-Quarterly-Newsletter-Q4.pdf",
                "ESX Quarterly Newsletter Q4",
            ),
            (
                "ReAD the report",
                "Financial-Stability-Report_MARCH_2026_.pdf",
                "Financial Stability Report MARCH 2026",
            ),
            ("View Fees", "ESX-Fees.pdf", "ESX Fees"),
            (
                "View Fees (First-Amendment)",
                "Fees-Schedule-–-First-Amendment-May-2026.pdf",
                "Fees Schedule – First Amendment May 2026",
            ),
            # One run-together word says less than the link does.
            (
                "View Rulebook (English)",
                "RULEBOOKOFTHEETHIOPIANSECURITIESEXCHANGE2024.pdf",
                "Rulebook (English)",
            ),
            (
                "Read Here: List of Selected Candidates",
                "List-of-Selected-Candidates.pdf",
                "List of Selected Candidates",
            ),
            ("Read Here", "Annual%20Report%202024.pdf", "Annual Report 2024"),
            ("Read Here", "", "Read Here"),
        ):
            with self.subTest(link_text=link_text, file_name=file_name):
                self.assertEqual(readable_title(link_text, file_name), title)

    def test_file_names_become_words(self):
        for name, title in (
            ("Birritu_138.pdf", "Birritu 138"),
            ("Draft-Insurance-Proclamation-.pdf", "Draft Insurance Proclamation"),
            ("CustomerFraudMessagingCampaign.pdf", "Customer Fraud Messaging Campaign"),
            ("የባለአክሲዮኖች-ጠቅላላ-ጉባዔ-Template.pdf", "የባለአክሲዮኖች ጠቅላላ ጉባዔ Template"),
        ):
            with self.subTest(name=name):
                self.assertEqual(readable_title(name, name), title)

    def test_capitals_become_words_but_numbers_and_abbreviations_stay(self):
        for shouted, title in (
            (
                "SBB/97/2025 – RESERVE REQUIREMENTS (9TH – REPLACEMENT)",
                "SBB/97/2025 – Reserve Requirements (9th – Replacement)",
            ),
            (
                "SBB/98/2025 A DIRECTIVE TO REPEAL INVESTMENT ON DBE BONDS NO. SBB/81/2021",
                "SBB/98/2025 A Directive to Repeal Investment on DBE Bonds No. SBB/81/2021",
            ),
            (
                "NOTICE-of-REGISTRATION-of-SECURITIES-of-BERHAN-BANK-S.C",
                "Notice of Registration of Securities of Berhan Bank S.C",
            ),
            (
                "WARNING TO THE PUBLIC: ECMA’S AML/CFT GUIDANCE, PART II",
                "Warning to the Public: ECMA’s AML/CFT Guidance, Part II",
            ),
        ):
            with self.subTest(title=shouted):
                self.assertEqual(readable_title(shouted, "some-file.pdf"), title)
                self.assertEqual(readable_title(title, "some-file.pdf"), title)

    def test_real_titles_are_untouched(self):
        for title in (
            "Financial Stability Report MARCH 2026",
            "NBE and ESX sign MoU",
            "FIS-03-2020",
            "Open Market Operations and Standing Facilities",
            "Opening,Relocation and Closure of Branch",
            "Reading List",
            "",
        ):
            with self.subTest(title=title):
                self.assertEqual(readable_title(title, "some-file.pdf"), title)


class RegisteredTitleTests(TestCase):
    def setUp(self):
        self.source = source("esx")

    def test_the_next_full_harvest_corrects_a_stored_title(self):
        item = _item("https://esx.et/files/ESX-Fees.pdf", title="View Fees")
        document, _ = register_document(item, source=self.source)
        self.assertEqual(document.title, "ESX Fees")
        Document.objects.filter(pk=document.pk).update(title="View Fees")
        register_document(item, source=self.source)
        document.refresh_from_db()
        self.assertEqual(document.title, "ESX Fees")
