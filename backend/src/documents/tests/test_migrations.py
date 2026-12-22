from documents.tests.migration_case import MigrationTestCase


class SourceBackfillMigrationTests(MigrationTestCase):
    migrate_from = [("documents", "0004_document_publication_date")]
    migrate_to = [("documents", "0005_source_document_source_doc_kind")]

    def test_existing_documents_are_backfilled_to_nbe_source(self):
        old_apps = self._migrate(self.migrate_from)
        OldDocument = old_apps.get_model("documents", "Document")
        OldDocument.objects.create(
            filename="legacy.pdf",
            title="Legacy Directive",
            source_url="https://nbe.gov.et/files/legacy.pdf",
        )

        new_apps = self._migrate(self.migrate_to)
        Source = new_apps.get_model("documents", "Source")
        Document = new_apps.get_model("documents", "Document")

        nbe = Source.objects.get(slug="nbe")
        document = Document.objects.get(
            source_url="https://nbe.gov.et/files/legacy.pdf"
        )

        self.assertEqual(document.source_id, nbe.pk)
        self.assertEqual(document.doc_kind, "file")
        self.assertEqual(
            set(Source.objects.values_list("slug", flat=True)),
            {"nbe", "esx", "ecma", "mor"},
        )


class HarvestRunMigrationTests(MigrationTestCase):
    migrate_from = [("documents", "0005_source_document_source_doc_kind")]
    migrate_to = [("documents", "0006_harvestrun")]

    def test_harvestrun_table_is_created(self):
        # A flush after an earlier test may have deleted the source rows.
        old_apps = self._migrate(self.migrate_from)
        OldSource = old_apps.get_model("documents", "Source")
        OldSource.objects.get_or_create(
            slug="nbe",
            defaults={
                "name": "National Bank of Ethiopia",
                "institution": "National Bank of Ethiopia",
                "homepage_url": "https://nbe.gov.et",
            },
        )

        new_apps = self._migrate(self.migrate_to)
        HarvestRun = new_apps.get_model("documents", "HarvestRun")
        Source = new_apps.get_model("documents", "Source")
        nbe = Source.objects.get(slug="nbe")

        run = HarvestRun.objects.create(
            source=nbe, trigger="cli", discovered=3, new_documents=2
        )
        run.refresh_from_db()

        self.assertEqual(run.trigger, "cli")
        self.assertEqual(run.discovered, 3)
        self.assertEqual(run.new_documents, 2)
        self.assertIsNotNone(run.started_at)
        self.assertIsNone(run.finished_at)


class MovedHostMigrationTests(MigrationTestCase):
    migrate_from = [("documents", "0016_document_ocr_at")]
    migrate_to = [("documents", "0017_nbe_moved_host")]

    def test_copies_are_marked_and_the_only_copy_moves(self):
        apps = self._migrate(self.migrate_from)
        nbe, _ = apps.get_model("documents", "Source").objects.get_or_create(
            slug="nbe", defaults={"name": "NBE", "institution": "NBE"}
        )
        Document = apps.get_model("documents", "Document")
        live, dead = "https://nbe.gov.et/up", "https://ebn.unravelplc.com/up"
        www = "https://www.nbe.gov.et/up"
        for url in (
            f"{live}/a.pdf",
            f"{dead}/a.pdf",
            f"{www}/b.pdf",
            f"{dead}/b.pdf",
            f"{dead}/only.pdf",
        ):
            Document.objects.create(source=nbe, source_url=url, fetch_failures=3)

        Document = self._migrate(self.migrate_to).get_model("documents", "Document")
        self.assertEqual(
            {
                d.source_url: (d.doc_kind, d.fetch_failures)
                for d in Document.objects.all()
            },
            {
                f"{live}/a.pdf": ("file", 3),
                f"{dead}/a.pdf": ("duplicate", 3),
                f"{www}/b.pdf": ("file", 3),
                f"{dead}/b.pdf": ("duplicate", 3),
                f"{live}/only.pdf": ("file", 0),
            },
        )
        # Undone, the copies are listed again.
        Document = self._migrate(self.migrate_from).get_model("documents", "Document")
        self.assertFalse(Document.objects.exclude(doc_kind="file").exists())


class ReadableTitlesMigrationTests(MigrationTestCase):
    migrate_from = [("documents", "0020_document_rough_vectors")]
    migrate_to = [("documents", "0021_readable_titles")]

    def test_link_texts_become_titles(self):
        apps = self._migrate(self.migrate_from)
        esx, _ = apps.get_model("documents", "Source").objects.get_or_create(
            slug="esx", defaults={"name": "ESX", "institution": "ESX"}
        )
        Document = apps.get_model("documents", "Document")
        for name, title in (
            ("ESX-Quarterly-Newsletter-Q4.pdf", "Read Here"),
            ("ESX-Fees.pdf", "View Fees (First-Amendment)"),
            ("SBB-97.pdf", "SBB/97/2025 Corporate Governance"),
        ):
            Document.objects.create(
                source=esx, source_url=f"https://x/{name}", filename=name, title=title
            )

        Document = self._migrate(self.migrate_to).get_model("documents", "Document")

        self.assertEqual(
            list(Document.objects.order_by("pk").values_list("title", flat=True)),
            [
                "ESX Quarterly Newsletter Q4",
                "ESX Fees",
                "SBB/97/2025 Corporate Governance",
            ],
        )


class TitlesWithoutCapitalsMigrationTests(MigrationTestCase):
    migrate_from = [("documents", "0023_reread_thin_texts")]
    migrate_to = [("documents", "0024_titles_without_capitals")]

    def test_stored_titles_lose_their_capitals(self):
        apps = self._migrate(self.migrate_from)
        nbe, _ = apps.get_model("documents", "Source").objects.get_or_create(
            slug="nbe", defaults={"name": "NBE", "institution": "NBE"}
        )
        Document = apps.get_model("documents", "Document")
        for name, title in (("a.pdf", "SBB/87/2024 LARGE EXPOSURES"), ("b.pdf", "NBE")):
            Document.objects.create(
                source=nbe, source_url=f"https://x/{name}", filename=name, title=title
            )

        Document = self._migrate(self.migrate_to).get_model("documents", "Document")

        titles = Document.objects.order_by("pk").values_list("title", flat=True)
        self.assertEqual(list(titles), ["SBB/87/2024 Large Exposures", "NBE"])


class OriginalTitleMigrationTests(MigrationTestCase):
    migrate_from = [("documents", "0021_readable_titles")]
    migrate_to = [("documents", "0022_original_title")]

    def test_only_the_ministrys_newspapers_lose_their_upload_date(self):
        apps = self._migrate(self.migrate_from)
        sources = apps.get_model("documents", "Source").objects
        Document = apps.get_model("documents", "Document")
        for slug, category in (
            ("mor", "Gazette"),
            ("mor", "Directives"),
            ("ecma", "Gazette"),
        ):
            source, _ = sources.get_or_create(
                slug=slug, defaults={"name": slug, "institution": slug}
            )
            Document.objects.create(
                source=source,
                source_url=f"https://{slug}/{category}",
                category=category,
                publication_date="2026-05-22",
                upload_year=2026,
                upload_month=5,
            )

        Document = self._migrate(self.migrate_to).get_model("documents", "Document")

        self.assertEqual(
            list(
                Document.objects.order_by("pk").values_list(
                    "original_title", "publication_date__year", "upload_year"
                )
            ),
            [("", None, None), ("", 2026, 2026), ("", 2026, 2026)],
        )


class RereadThinTextsMigrationTests(MigrationTestCase):
    migrate_from = [("documents", "0022_original_title")]
    migrate_to = [("documents", "0023_reread_thin_texts")]

    def test_scans_go_to_ocr_and_poor_summaries_are_redone(self):
        apps = self._migrate(self.migrate_from)
        nbe, _ = apps.get_model("documents", "Source").objects.get_or_create(
            slug="nbe", defaults={"name": "NBE", "institution": "NBE"}
        )
        Document = apps.get_model("documents", "Document")
        rule = "\n\n".join(f"Banks report item {n} every month." for n in range(40))
        good, thin = (
            f"# T\n\n## Page 1\n\n{rule}",
            "# T\n\n## Page 1\n\n1\n\n## Page 2\n\n2",
        )
        for name, text, summary, ocr_at in (
            ("good", good, "Banks report monthly.", None),
            ("scan", thin, "It appears to be empty.", None),
            ("read by OCR", thin, "Mostly blank pages.", "2026-12-22T10:00Z"),
            ("amharic summary", good, "ባንኮች በየወሩ ሪፖርት ያደርጋሉ", None),
            ("advert", good, "The document is a spam PDF.", None),
        ):
            Document.objects.create(
                source=nbe,
                source_url=f"https://x/{name}",
                title=name,
                extracted_markdown=text,
                summary=summary,
                ocr_at=ocr_at,
                embedded=True,
            )

        Document = self._migrate(self.migrate_to).get_model("documents", "Document")

        self.assertEqual(
            {
                d.title: (bool(d.extracted_markdown), d.summary, d.embedded)
                for d in Document.objects.all()
            },
            {
                "good": (True, "Banks report monthly.", True),
                "scan": (False, None, False),
                "read by OCR": (True, None, True),
                "amharic summary": (True, None, True),
                "advert": (True, None, True),
            },
        )
