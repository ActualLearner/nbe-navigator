"""Repeal and amendment clauses as the official documents word them."""

from django.test import SimpleTestCase

from documents.services.law_references import own_reference, read_references


class OwnReferenceTests(SimpleTestCase):
    def test_references_are_written_one_way(self):
        for title, reference in (
            ("SBB/97/2025 – RESERVE REQUIREMENTS (9TH – REPLACEMENT)", "SBB/97/2025"),
            ("FXD/3/2025 – AMENDEMENT TO DIRECTIVE NO. FXD/01/2024", "FXD/3/2025"),
            ("SBB/3/95 Contribution in Kind", "SBB/3/1995"),
            ("SBB/27/01 Open Foreign Currency Position", "SBB/27/2001"),
            ("FIS-03-2020", "FIS/3/2020"),
            ("SIB 24 2004 – Certain Types of Bonds", "SIB/24/2004"),
            ("MFAD/IBM/03/2024 Interbank Money Market", "MFAD/IBM/3/2024"),
            ("Operational Modality Directives N0. CGFB/10/2019", "CGFB/10/2019"),
            ("Banking Business Proclamation No. 1360/2025", "PROCLAMATION/1360"),
            ("Capital Market Proclamation No.1248-2021", "PROCLAMATION/1248"),
            # A title names its own law first.
            ("MFI/14/2002Penalty under Proclamation No. 40/1996", "MFI/14/2002"),
            ("Rules, First Amendment, May 6 2026", ""),
            ("1755175195171-pdf-114-2008", ""),
            ("National Digital Payment Strategy", ""),
            ("Annual Report 2023/24", ""),
        ):
            with self.subTest(title=title):
                self.assertEqual(
                    own_reference(title, "x.pdf", "Directives", ""), reference
                )

    def test_a_proclamation_is_known_by_its_number(self):
        heading = "Proclamation No. 592/2008 amends Proclamation No. 84/1994. "
        page = "Banking Business Proclamation No. 592/2008 page 2"
        for title, category, text, reference in (
            (
                "የገቢ ግብር አዋጅ (No. 979)",
                "Federal Income Tax Proclamation",
                "",
                "PROCLAMATION/979",
            ),
            ("Banking Business", "Proclamation", heading + page, "PROCLAMATION/592"),
            # Named once: it may be some other law.
            ("Public Notice", "Proclamation", heading, ""),
            ("የገቢ ግብር መመሪያ (No. 979)", "Income Tax Directives", "", ""),
        ):
            with self.subTest(title=title):
                self.assertEqual(
                    own_reference(title, "x.pdf", category, text), reference
                )


class ReadReferencesTests(SimpleTestCase):
    def assert_reads(self, text, *, repeals=(), amends=(), own="", title=""):
        found = read_references(text, own=own, title=title)
        self.assertEqual((found.repeals, found.amends), (repeals, amends))

    def test_a_whole_law_is_repealed(self):
        for text, repeals in (
            (
                "10. Repeal Reserve Requirement - (8th Replacement) Directive No. "
                "SBB/84/2022 is hereby repealed and replaced by this Directive.",
                ("SBB/84/2022",),
            ),
            (
                "Directives No. SIB/42/2015 and SIB/47/2018 are hereby repealed.",
                ("SIB/42/2015", "SIB/47/2018"),
            ),
            (
                "Directives No. FXD/52 /2017 is hereby **repealed** and replaced.",
                ("FXD/52/2017",),
            ),
            (
                "3/ Without prejudice to Article 74 of this Proclamation, the Value "
                "Added Tax Proclamation No. 285/2002 is hereby repealed.",
                ("PROCLAMATION/285",),
            ),
        ):
            with self.subTest(text=text):
                self.assert_reads(text, repeals=repeals)

    def test_repealing_some_articles_only_amends(self):
        for text, amends in (
            (
                "Repeal Article 9 of Directive No. CGFB/02/2013 is hereby repealed.",
                ("CGFB/2/2013",),
            ),
            (
                "The provisions of articles 1-3, and 6-12 of the NBE Directives No. "
                "SBB/39/2006 are hereby repealed and replaced by these directives.",
                ("SBB/39/2006",),
            ),
        ):
            with self.subTest(text=text):
                self.assert_reads(text, amends=amends)

    def test_a_clause_can_do_both(self):
        self.assert_reads(
            "Article 4 of Directive No. FXD/07/1998 and Directive No. FXD/13/2000 "
            "are hereby repealed.",
            repeals=("FXD/13/2000",),
            amends=("FXD/7/1998",),
        )

    def test_a_law_mentioned_before_the_clause_is_not_repealed(self):
        self.assert_reads(
            "Penalties follow Directive No. SBB/35/2004. 7. Repeal Limitation on "
            "Investment Directive No. SBB/60/2015 is hereby repealed.",
            repeals=("SBB/60/2015",),
        )

    def test_a_repeal_that_has_not_happened_yet_is_left_out(self):
        self.assert_reads(
            "Directive No. SBB/9/95 shall be repealed and replaced by this Directive "
            "at the end of the transition period."
        )

    def test_amendments_are_read_from_the_text_and_the_title(self):
        self.assert_reads(
            "2. Amendment Directive No. ONPS/09/2023 is hereby amended as follows: 1.",
            own="ONPS/10/2025",
            amends=("ONPS/9/2023",),
        )
        self.assert_reads(
            "",
            own="FXD/4/2026",
            title="FXD/04/2026 – Amendment to Directive No. FXD/01/2024",
            amends=("FXD/1/2024",),
        )

    def test_the_foreign_exchange_directive_replaced_all_earlier_ones(self):
        self.assert_reads(
            "25.2.1 All foreign exchange directives and circulars hitherto issued by "
            "the National Bank are hereby repealed and replaced by this Directive.",
            own="FXD/1/2024",
            repeals=("FXD/*/2024",),
        )

    def test_scrambled_clauses_are_known_from_reading_them(self):
        self.assert_reads(
            "",
            own="PROCLAMATION/1360",
            repeals=("PROCLAMATION/592", "PROCLAMATION/1159"),
        )

    def test_a_law_never_repeals_itself(self):
        self.assert_reads(
            "Directive No. SBB/97/2025 is hereby repealed.", own="SBB/97/2025"
        )
