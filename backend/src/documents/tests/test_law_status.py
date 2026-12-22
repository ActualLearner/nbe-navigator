"""A law's status follows from what later laws in the library say about it."""

import uuid
from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from rest_framework.test import APIClient

from alerts.models import WatchlistEntry
from documents.models import Document
from documents.services.etl import persist_extracted_markdown
from documents.tests.factories import create_document
from users.models import User

REPEALS = "Repeal Directive No. {} is hereby repealed and replaced by this Directive."


class LawStatusTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def _law(self, title, text="Some rule.", *, category="Directives", **fields):
        document = create_document(
            filename=f"{title}.pdf",
            title=title,
            source_url=f"https://nbe.gov.et/{Document.objects.count()}.pdf",
            category=category,
            **fields,
        )
        persist_extracted_markdown(document, text)
        return document

    def _detail(self, document):
        response = self.client.get(f"/api/documents/{document.pk}/")
        self.assertEqual(response.status_code, 200)
        return response.data

    def _related(self, document):
        law = self._detail(document)["law"]
        return {
            key: [] if links is True else [link["reference"] for link in links]
            for key, links in law.items()
            if links
        }

    def test_a_repealed_law_is_replaced_by_the_newer_one(self):
        old = self._law("SBB/84/2022 Reserve Requirement")
        new = self._law(
            "SBB/97/2025 Reserve Requirement", REPEALS.format("SBB/84/2022")
        )
        self.assertEqual(self._related(old), {"replaced_by": ["SBB/97/2025"]})
        self.assertEqual(self._related(new), {"replaces": ["SBB/84/2022"]})
        self.assertEqual(
            self._detail(old)["law"]["replaced_by"][0],
            {"id": new.pk, "title": new.title, "reference": "SBB/97/2025"},
        )

    def test_a_draft_is_labelled_and_replaces_nothing(self):
        """In December 2026 the chat gave a draft's 15 billion birr as today's rule."""
        old = self._law("SBB/78/2021 Minimum Capital")
        drafts = [
            self._law(
                "SBB/99/2026 Minimum Capital DRAFT", REPEALS.format("SBB/78/2021")
            ),
            self._law("Crowdfunding_Draft_Directive"),
            self._law("Investment Regulation", category="Draft Directives"),
            self._law("የክራውድ ፈንዲንግ ረቂቅ መመሪያ"),
        ]
        self.assertEqual(self._related(old), {})
        for draft in drafts:
            with self.subTest(title=draft.title):
                detail = self._detail(draft)
                self.assertEqual(detail["status"], "draft")
                self.assertEqual(self._related(draft), {"draft": []})
                self.assertFalse(detail["can_follow"])
        # Bank drafts are a means of payment.
        rule = self._law("FXD/43/2013 Overdraft and Bankdrafts", "Pay by bank draft.")
        self.assertEqual(self._detail(rule)["status"], "")

    def test_the_list_says_replaced_or_amended(self):
        self._law("SBB/84/2022 Reserve Requirement")
        self._law("SBB/97/2025 Reserve Requirement", REPEALS.format("SBB/84/2022"))
        self._law("ONPS/09/2023 Payment Instrument Issuer")
        self._law("ONPS/10/2025 Payment Amendment to ONPS/09/2023")
        results = self.client.get("/api/documents/").data["results"]
        self.assertEqual(
            {row["title"].split()[0]: row["status"] for row in results},
            {
                "SBB/84/2022": "replaced",
                "SBB/97/2025": "",
                "ONPS/09/2023": "amended",
                "ONPS/10/2025": "",
            },
        )

    def test_an_amendment_that_was_replaced_stops_counting(self):
        base = self._law("FIS/01/2016 Agents")
        self._law("FIS/02/2020 Amendment to FIS/01/2016")
        self._law("FIS/03/2021 Agents", REPEALS.format("FIS/02/2020"))
        self.assertEqual(self._detail(base)["status"], "")

    def test_a_law_published_as_two_files_is_named_once(self):
        old = self._law("SBB/84/2022 Reserve Requirement")
        text = REPEALS.format("SBB/84/2022")
        first = self._law("SBB/97/2025 Reserve Requirement", text)
        second = self._law("SBB-97-2025", text)
        self.assertEqual(self._related(old), {"replaced_by": ["SBB/97/2025"]})
        for copy in (first, second):
            self.assertEqual(self._detail(copy)["status"], "")

    def test_an_older_law_never_replaces_a_newer_one(self):
        newer = self._law("SBB/97/2025 Reserve Requirement")
        self._law("SBB/84/2022 Reserve Requirement", REPEALS.format("SBB/97/2025"))
        self.assertEqual(self._detail(newer)["status"], "")

    def test_the_foreign_exchange_directive_replaced_every_earlier_one(self):
        text = "All foreign exchange directives hitherto issued are hereby repealed."
        earlier = self._law("FXD/82/2022 External Loan")
        same_year = self._law(
            "FXD/87/2024 Limits on Birr", upload_year=2024, upload_month=2
        )
        self._law(
            "FXD/01/2024 Foreign Exchange", text, upload_year=2024, upload_month=7
        )
        later = self._law("FXD/02/2024 Forex Bureaus", upload_year=2024, upload_month=9)
        other = self._law("SBB/84/2022 Reserve Requirement")
        for document, status in (
            (earlier, "replaced"),
            (same_year, "replaced"),
            (later, ""),
            (other, ""),
        ):
            with self.subTest(title=document.title):
                self.assertEqual(self._detail(document)["status"], status)

    def test_only_a_law_in_force_can_be_followed(self):
        old = self._law("SBB/84/2022 Reserve Requirement")
        new = self._law(
            "SBB/97/2025 Reserve Requirement", REPEALS.format("SBB/84/2022")
        )
        report = self._law("Annual report", category="Reports")
        self.assertEqual(
            [self._detail(d)["can_follow"] for d in (old, new, report)],
            [False, True, False],
        )
        self.assertIsNone(self._detail(new)["follow_id"])

        user = User.objects.create(public_id=uuid.uuid4(), email="r@example.com")
        self.client.force_authenticate(user)
        entry = WatchlistEntry.objects.create(user=user, document=new)
        self.assertEqual(self._detail(new)["follow_id"], entry.pk)

    def test_reports_that_quote_a_repeal_change_nothing(self):
        law = self._law("SBB/84/2022 Reserve Requirement")
        self._law(
            "Annual Report 2025",
            REPEALS.format("SBB/84/2022"),
            category="Annual Report",
        )
        self.assertEqual(self._detail(law)["status"], "")

    def test_the_command_reads_stored_laws_again(self):
        old = self._law("SBB/84/2022 Reserve Requirement")
        self._law("SBB/97/2025 Reserve Requirement", REPEALS.format("SBB/84/2022"))
        Document.objects.update(reference="", repeals=[], amends=[])

        out = StringIO()
        call_command("read_law_references", "--dry-run", stdout=out)
        self.assertIn("Read 2 laws, would change 2.", out.getvalue())
        self.assertEqual(self._detail(old)["status"], "")

        call_command("read_law_references", stdout=StringIO())
        self.assertEqual(self._detail(old)["status"], "replaced")

        out = StringIO()
        call_command("read_law_references", stdout=out)
        self.assertIn("Read 2 laws, changed 0.", out.getvalue())
