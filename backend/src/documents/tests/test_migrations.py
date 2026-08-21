from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


class SourceBackfillMigrationTests(TransactionTestCase):
    migrate_from = [("documents", "0004_document_publication_date")]
    migrate_to = [("documents", "0005_source_document_source_doc_kind")]

    def _migrate(self, targets):
        executor = MigrationExecutor(connection)
        executor.migrate(targets)
        return executor.loader.project_state(targets).apps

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


class HarvestRunMigrationTests(TransactionTestCase):
    migrate_from = [("documents", "0005_source_document_source_doc_kind")]
    migrate_to = [("documents", "0006_harvestrun")]

    def _migrate(self, targets):
        executor = MigrationExecutor(connection)
        executor.migrate(targets)
        return executor.loader.project_state(targets).apps

    def test_harvestrun_table_is_created(self):
        # Ensure the Source row exists regardless of test ordering: 0005's data
        # migration may not have re-run if a prior migration test left the
        # documents app at 0005 with a flushed Source table.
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
