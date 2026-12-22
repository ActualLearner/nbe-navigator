"""Base for tests that run migrations."""

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


def restore_schema():
    """Bring every app back to its newest migration.

    Starts before 0005, which creates the sources: a flush has deleted those
    rows, and later migrations need them.
    """
    MigrationExecutor(connection).migrate(
        [("documents", "0004_document_publication_date")]
    )
    executor = MigrationExecutor(connection)
    executor.migrate(executor.loader.graph.leaf_nodes())


class MigrationTestCase(TransactionTestCase):
    """Leaves the newest schema behind, whatever a test migrated to.

    The next test on this database would otherwise run on old tables.
    """

    def setUp(self):
        super().setUp()
        self.addCleanup(restore_schema)

    def _migrate(self, targets):
        executor = MigrationExecutor(connection)
        executor.migrate(targets)
        return executor.loader.project_state(targets).apps
