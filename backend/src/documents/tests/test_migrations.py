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
