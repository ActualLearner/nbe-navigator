"""ORM-backed structured retrieval (counts, availability, explicit ids)."""

import uuid
from dataclasses import replace
from datetime import date

from django.test import TestCase

from chat.services.question_signals import DateWindow, QueryPlan, build_plan
from chat.services.structured_retrieval import build_structured_context
from documents.models import Document
from documents.tests.factories import create_document

from .helpers import TODAY as _TODAY


class StructuredRetrievalTests(TestCase):
    def _make(self, **kwargs):
        defaults = dict(filename="d.pdf", title="Doc", category="Directives")
        defaults.update(kwargs)
        # source_url must be unique per row.
        defaults.setdefault(
            "source_url", f"https://nbe.gov.et/files/{uuid.uuid4().hex}.pdf"
        )
        return create_document(**defaults)

    def test_counts_only_matching_category_and_window(self):
        self._make(category="Directives", upload_year=2026, upload_month=5, title="A")
        self._make(category="Directives", upload_year=2026, upload_month=5, title="B")
        self._make(category="Directives", upload_year=2026, upload_month=3, title="Old")
        self._make(category="Regulation", upload_year=2026, upload_month=5, title="Reg")

        plan = build_plan("How many directives were released last month?", today=_TODAY)
        ctx = build_structured_context(plan)

        # Last month = May 2026, category Directives → only A and B.
        self.assertEqual(ctx.total_count, 2)
        titles = {d.title for d in ctx.matched_documents}
        self.assertEqual(titles, {"A", "B"})
        self.assertIn("May 2026", ctx.as_prompt_block())

    def test_empty_match_reports_zero(self):
        self._make(category="Directives", upload_year=2020, upload_month=1)
        plan = build_plan("Do you have any guidelines from 2023?", today=_TODAY)
        ctx = build_structured_context(plan)
        self.assertTrue(ctx.is_empty)
        self.assertIn("No documents", ctx.as_prompt_block())

    def test_explicit_ids_win_over_category_and_date_filters(self):
        # The selected document is a Regulation from 2020; the question's
        # phrasing implies Directives + 2023. Explicit selection must win.
        picked = self._make(
            category="Regulation", upload_year=2020, upload_month=1, title="Picked"
        )
        self._make(
            category="Directives", upload_year=2023, upload_month=6, title="Decoy"
        )
        plan = build_plan(
            "Summarize this directive from 2023",
            today=_TODAY,
            explicit_document_ids=(picked.id,),
        )
        ctx = build_structured_context(plan)
        self.assertEqual(ctx.total_count, 1)
        self.assertEqual([d.id for d in ctx.matched_documents], [picked.id])
        self.assertEqual(ctx.source_urls(), [picked.source_url])

    def test_named_availability_does_not_return_category_decoys(self):
        self._make(title="FX Directive A", category="Directives")
        self._make(title="FX Directive B", category="Directives")

        plan = build_plan("Do you have the Space Laser directive?", today=_TODAY)
        ctx = build_structured_context(plan)

        self.assertEqual(plan.subject, "space laser")
        self.assertEqual(ctx.total_count, 0)
        self.assertEqual(ctx.matched_documents, ())

    def test_generic_category_availability_keeps_category_matches(self):
        self._make(title="FX Directive A", category="Directives")
        self._make(title="FX Directive B", category="Directives")

        plan = build_plan("Do you have any directives?", today=_TODAY)
        ctx = build_structured_context(plan)

        self.assertIsNone(plan.subject)
        self.assertEqual(ctx.total_count, 2)

    def test_named_availability_matches_document_title(self):
        document = self._make(title="Space Laser Directive", category="Directives")

        ctx = build_structured_context(
            build_plan("Do you have the Space Laser directive?", today=_TODAY)
        )

        self.assertEqual(ctx.total_count, 1)
        self.assertEqual([doc.id for doc in ctx.matched_documents], [document.id])

    def test_named_availability_with_content_clause_matches_subject(self):
        document = self._make(title="Foreign Exchange Directive")
        self._make(title="Capital Requirements Directive")

        plan = build_plan(
            "Do you have a directive about foreign exchange, "
            "and explain its requirements?",
            today=_TODAY,
        )
        ctx = build_structured_context(plan)

        self.assertTrue(plan.is_content_question)
        self.assertEqual(plan.subject, "foreign exchange")
        self.assertEqual(ctx.total_count, 1)
        self.assertEqual([doc.id for doc in ctx.matched_documents], [document.id])

    def test_dated_category_availability_does_not_treat_month_as_subject(self):
        document = self._make(
            title="Foreign Exchange Directive", upload_year=2024, upload_month=3
        )
        self._make(title="Older Directive", upload_year=2023, upload_month=3)

        for question in (
            "Do you have any directives released in March 2024?",
            "Do you have any directives released on 15 March 2024?",
            "Do you have any directives released on March 15, 2024?",
        ):
            with self.subTest(question=question):
                plan = build_plan(question, today=_TODAY)
                ctx = build_structured_context(plan)

                self.assertIsNone(plan.subject)
                self.assertEqual(ctx.total_count, 1)
                self.assertEqual(
                    [doc.id for doc in ctx.matched_documents], [document.id]
                )

    def test_multiword_category_availability_keeps_category_matches(self):
        document = self._make(title="Economic Review", category="Annual Report")
        self._make(title="Foreign Exchange Directive")

        plan = build_plan("Do you have any annual reports?", today=_TODAY)
        ctx = build_structured_context(plan)

        self.assertIsNone(plan.subject)
        self.assertEqual(ctx.total_count, 1)
        self.assertEqual([doc.id for doc in ctx.matched_documents], [document.id])

    def test_named_availability_preserves_subject_conjunction(self):
        document = self._make(
            title="Foreign Exchange and Capital Requirements Directive"
        )
        self._make(title="Foreign Exchange Directive")

        ctx = build_structured_context(
            build_plan(
                "Do you have a directive about foreign exchange "
                "and capital requirements?",
                today=_TODAY,
            )
        )

        self.assertEqual(ctx.total_count, 1)
        self.assertEqual([doc.id for doc in ctx.matched_documents], [document.id])

    def test_named_availability_preserves_words_inside_subject(self):
        document = self._make(title="Capital Requirements for Banks Directive")
        self._make(title="Capital Requirements for Insurers Directive")

        ctx = build_structured_context(
            build_plan(
                "Do you have a directive about capital requirements for banks?",
                today=_TODAY,
            )
        )

        self.assertEqual(ctx.total_count, 1)
        self.assertEqual([doc.id for doc in ctx.matched_documents], [document.id])

    def test_named_availability_preserves_filename_identifier(self):
        document = self._make(filename="SBB-90-2024.pdf", title="Licensing Rules")
        self._make(filename="SBB-91-2024.pdf", title="Other Licensing Rules")

        plan = build_plan("Do you have SBB-90-2024.pdf?", today=_TODAY)
        ctx = build_structured_context(plan)

        self.assertEqual(plan.subject, "sbb-90-2024.pdf")
        self.assertIsNone(plan.date_window)
        self.assertEqual(ctx.total_count, 1)
        self.assertEqual([doc.id for doc in ctx.matched_documents], [document.id])

    def test_filename_availability_does_not_normalize_identifier_words(self):
        self._make(filename="OTHER-2024.pdf", title="Unrelated Rules")
        self._make(filename="unrelated.pdf", title="Other Rules")

        for filename in (
            "MAR-2024.pdf",
            "APR/2024.pdf",
            "March.pdf",
            "report.pdf",
            "directive.pdf",
        ):
            with self.subTest(filename=filename):
                self._make(filename=f"OTHER-{filename}", title="Suffix Match Decoy")
                plan = build_plan(f"Do you have {filename}?", today=_TODAY)
                missing = build_structured_context(plan)

                self.assertEqual(plan.subject, filename.lower())
                self.assertIsNone(plan.date_window)
                self.assertEqual(missing.total_count, 0)
                self.assertEqual(missing.matched_documents, ())

                document = self._make(filename=filename, title="Requested Rules")
                present = build_structured_context(plan)

                self.assertEqual(present.total_count, 1)
                self.assertEqual(
                    [doc.id for doc in present.matched_documents], [document.id]
                )

    def test_slash_separated_categories_are_not_literal_identifiers(self):
        self._make(title="Foreign Exchange Directive")
        self._make(title="Banking Regulation", category="Regulation")

        plan = build_plan("Do you have any directives/regulations?", today=_TODAY)
        ctx = build_structured_context(plan)

        self.assertIn("Directives", plan.categories)
        self.assertIn("Regulation", plan.categories)
        self.assertIsNone(plan.subject)
        self.assertEqual(ctx.total_count, 2)

    def test_structured_facts_include_document_ids_for_inline_tags(self):
        document = self._make(title="Tagged Directive", category="Directives")
        ctx = build_structured_context(build_plan("List all directives", today=_TODAY))

        self.assertIn(f"document id {document.id}", ctx.as_prompt_block().lower())

    def test_latest_comparison_returns_two_documents(self):
        older = self._make(title="Older", upload_year=2025, upload_month=1)
        latest = self._make(title="Latest", upload_year=2026, upload_month=1)
        self._make(title="Oldest", upload_year=2024, upload_month=1)

        ctx = build_structured_context(
            build_plan("Compare the latest two directives", today=_TODAY)
        )

        self.assertEqual(ctx.total_count, 3)
        self.assertEqual(
            [doc.id for doc in ctx.matched_documents], [latest.id, older.id]
        )


class SubjectTests(TestCase):
    """Counts and lists cover what the question is about, not the whole category."""

    def _make(self, title, summary="", month=1, category="Directives"):
        return create_document(
            filename=f"{title}.pdf",
            title=title,
            summary=summary,
            category=category,
            upload_year=2024,
            upload_month=month,
            source_url=f"https://nbe.gov.et/files/{uuid.uuid4().hex}.pdf",
        )

    def _context(self, question):
        return build_structured_context(build_plan(question, today=_TODAY))

    def test_count_covers_only_documents_about_the_subject(self):
        named = self._make("Micro-Finance Licensing")
        summarized = self._make("MFI/01/2024", "Rules for microfinance institutions.")
        self._make("Reserve Requirements", "Rules for banks.")
        self._make("Microfinance Proclamation", category="Proclamation")

        ctx = self._context("How many directives are there about microfinance?")
        self.assertEqual(
            {doc.id for doc in ctx.matched_documents}, {named.id, summarized.id}
        )
        self.assertEqual(
            ctx.as_answer(),
            "The collection has 2 documents in Directives or Domestic Directives that"
            " mention “microfinance” in their title or summary:",
        )

    def test_a_subject_nothing_mentions_still_gives_the_total(self):
        self._make("Reserve Requirements")
        self._make("Capital Adequacy")
        ctx = self._context("How many directives are there about space lasers?")
        self.assertEqual(ctx.matched_documents, ())
        self.assertEqual(
            ctx.as_answer(),
            "No documents in Directives or Domestic Directives mention “space lasers” in"
            " their title or summary. The collection has 2 in Directives or Domestic"
            " Directives in all.",
        )

    def test_a_directive_number_matches_however_it_is_written(self):
        wanted = self._make("SBB-90-2024 Capital Rules")
        self._make("SBB-91-2024 Other Rules")
        for number in ("SBB/90/2024", "SBB-90-2024", "SBB 90 2024"):
            with self.subTest(number=number):
                plan = QueryPlan(
                    intent="availability",
                    temporal_selection=None,
                    categories=(),
                    subject=number.lower(),
                    wants_availability=True,
                )
                ctx = build_structured_context(plan)
                self.assertEqual([d.id for d in ctx.matched_documents], [wanted.id])

    def test_latest_document_on_a_subject(self):
        wanted = self._make("Foreign Exchange Directive", month=3)
        self._make("Capital Directive", "Mentions foreign exchange.", month=5)
        ctx = self._context("What is the latest directive on foreign exchange?")
        self.assertEqual([doc.id for doc in ctx.matched_documents], [wanted.id])

    def test_a_subject_inside_the_latest_document_does_not_hide_it(self):
        self._make("Annual Report 2022", category="Annual Report")
        latest = self._make("Annual Report 2023", month=6, category="Annual Report")
        ctx = self._context("What does the latest annual report say about inflation?")
        self.assertEqual([doc.id for doc in ctx.matched_documents], [latest.id])

    def test_questions_without_a_subject(self):
        for question in (
            "How many directives are there?",
            "How many directives do you have in total?",
            "List all directives",
            "Show me the directives issued in the last 3 years",
            "What directives were published in March 2024?",
            "List directives from February or April 2026",
            "What do the directives from last month require?",
            "Compare the latest two directives",
        ):
            with self.subTest(question=question):
                self.assertIsNone(build_plan(question, today=_TODAY).subject)

    def test_newest_documents_are_several_and_the_newest_document_is_one(self):
        for month in range(1, 8):
            self._make(f"Directive {month}", month=month)
        copy = self._make("Directive 7", month=7)
        Document.objects.filter(pk=copy.pk).update(doc_kind=Document.DocKind.DUPLICATE)
        undated = self._make("Undated")
        Document.objects.filter(pk=undated.pk).update(
            upload_year=None, upload_month=None
        )
        dated = self._make("Directive with its own date", month=1)
        Document.objects.filter(pk=dated.pk).update(publication_date=date(2024, 6, 20))

        several = self._context("What are the newest directives?")
        self.assertEqual(
            [(doc.title, doc.publication_label) for doc in several.matched_documents],
            [
                ("Directive 7", "July 2024"),
                ("Directive with its own date", "June 2024"),
                ("Directive 6", "June 2024"),
                ("Directive 5", "May 2024"),
                ("Directive 4", "April 2024"),
            ],
        )
        self.assertEqual(
            several.as_answer(),
            "The collection has 9 documents in Directives or Domestic Directives."
            " The 5 most recent:",
        )
        one = self._context("What is the newest directive?")
        self.assertEqual([d.title for d in one.matched_documents], ["Directive 7"])
        self.assertEqual(
            one.as_answer(),
            "The most recent document in Directives or Domestic Directives:",
        )


class MultiWindowRetrievalTests(TestCase):
    """D21: the plan may carry several date windows; retrieval unions them."""

    def _make(self, title, year, month, **kwargs):
        import uuid as _uuid

        defaults = dict(
            filename=f"{title}.pdf",
            title=title,
            category="Directives",
            upload_year=year,
            upload_month=month,
            source_url=f"https://nbe.gov.et/files/{_uuid.uuid4().hex}.pdf",
        )
        defaults.update(kwargs)
        return create_document(**defaults)

    def test_windows_union_across_months(self):
        self._make("Feb doc", 2026, 2)
        self._make("April doc", 2026, 4)
        march = self._make("March doc", 2026, 3)

        plan = build_plan("List directives from February or April 2026", today=_TODAY)
        # The regex planner only detects one window; simulate what the LLM
        # router produces by extending the plan's windows.
        plan = replace(
            plan,
            date_windows=(
                DateWindow("February 2026", 2026, 2, 2026, 2),
                DateWindow("April 2026", 2026, 4, 2026, 4),
            ),
        )
        ctx = build_structured_context(plan)

        titles = {d.title for d in ctx.matched_documents}
        self.assertEqual(titles, {"Feb doc", "April doc"})
        self.assertEqual(ctx.total_count, 2)
        self.assertNotIn(march.id, [d.id for d in ctx.matched_documents])
        self.assertIn("February 2026", ctx.window_label or "")

    def test_a_fiscal_year_finds_the_report_named_after_it(self):
        self._make("Annual Report 2023-2024", 2025, 6)
        self._make("Annual Report 2023/24 (Amharic)", 2025, 8)
        self._make("Published in it", 2023, 9)
        self._make("Annual Report 2022-2023", 2024, 8)
        self._make("Circular 2023-245", 2025, 6)
        plan = replace(
            build_plan("What does the 2024 directive say?", today=_TODAY),
            date_windows=(DateWindow("2023/24", 2023, 7, 2024, 6),),
        )
        titles = {d.title for d in build_structured_context(plan).matched_documents}
        self.assertEqual(
            titles,
            {
                "Annual Report 2023-2024",
                "Annual Report 2023/24 (Amharic)",
                "Published in it",
            },
        )

    def test_single_window_behavior_unchanged(self):
        inside = self._make("In window", 2026, 5)
        outside = self._make("Outside", 2026, 1)
        plan = build_plan("How many documents last month?", today=_TODAY)
        ctx = build_structured_context(plan)
        ids = [d.id for d in ctx.matched_documents]
        self.assertIn(inside.id, ids)
        self.assertNotIn(outside.id, ids)
        self.assertEqual(ctx.total_count, 1)


class ListCapTests(TestCase):
    """Structured retrieval surfaces up to 20 matched documents."""

    def test_cap_at_twenty_with_exact_total(self):
        for i in range(25):
            create_document(
                filename=f"doc-{i}.pdf",
                title=f"Doc {i}",
                category="Directives",
                source_url=f"https://nbe.gov.et/files/{uuid.uuid4().hex}.pdf",
            )
        plan = build_plan("List all directives", today=_TODAY)
        ctx = build_structured_context(plan)
        self.assertEqual(ctx.total_count, 25)
        self.assertEqual(len(ctx.matched_documents), 20)
