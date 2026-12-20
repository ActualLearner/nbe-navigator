"""The embedding lock owns a distinct PostgreSQL session for its lifetime."""

from unittest import skipUnless
from unittest.mock import MagicMock, call, patch

from django.db import connection
from django.test import SimpleTestCase, TransactionTestCase

from documents.services.embedding_lock import EMBEDDING_LOCK_KEY, embedding_run_lock


class PostgresEmbeddingLockTests(SimpleTestCase):
    def setUp(self):
        self.database = MagicMock(vendor="postgresql")
        self.session = self.database.copy.return_value
        self.cursor = self.session.cursor.return_value.__enter__.return_value
        self.cursor.fetchone.return_value = (True,)
        self.connections = patch(
            "documents.services.embedding_lock.connections",
            {"default": self.database},
        )
        self.connections.start()
        self.addCleanup(self.connections.stop)

    def test_lock_remains_on_its_dedicated_session_until_work_finishes(self):
        with embedding_run_lock() as acquired:
            self.assertTrue(acquired)
            self.database.copy.assert_called_once_with(alias="embedding_run_lock")
            self.cursor.execute.assert_called_once_with(
                "SELECT pg_try_advisory_lock(%s)", [EMBEDDING_LOCK_KEY]
            )
            self.session.close.assert_not_called()

        self.assertEqual(
            self.cursor.execute.call_args_list,
            [
                call("SELECT pg_try_advisory_lock(%s)", [EMBEDDING_LOCK_KEY]),
                call("SELECT pg_advisory_unlock(%s)", [EMBEDDING_LOCK_KEY]),
            ],
        )
        self.session.close.assert_called_once_with()

    def test_busy_session_does_not_unlock_another_workers_lock(self):
        self.cursor.fetchone.return_value = (False,)

        with embedding_run_lock() as acquired:
            self.assertFalse(acquired)

        self.cursor.execute.assert_called_once_with(
            "SELECT pg_try_advisory_lock(%s)", [EMBEDDING_LOCK_KEY]
        )
        self.session.close.assert_called_once_with()

    def test_failed_work_releases_the_lock_and_closes_the_session(self):
        with self.assertRaisesRegex(RuntimeError, "quota"):
            with embedding_run_lock():
                raise RuntimeError("quota")

        self.cursor.execute.assert_called_with(
            "SELECT pg_advisory_unlock(%s)", [EMBEDDING_LOCK_KEY]
        )
        self.session.close.assert_called_once_with()

    def test_unlock_error_still_closes_the_session(self):
        self.cursor.execute.side_effect = [None, RuntimeError("connection lost")]

        with self.assertRaisesRegex(RuntimeError, "connection lost"):
            with embedding_run_lock():
                pass

        self.session.close.assert_called_once_with()


@skipUnless(connection.vendor == "postgresql", "PostgreSQL advisory-lock integration")
class PostgresEmbeddingLockIntegrationTests(TransactionTestCase):
    def test_independent_sessions_contend_and_released_lock_can_be_acquired(self):
        with embedding_run_lock() as first:
            self.assertTrue(first)
            with embedding_run_lock() as second:
                self.assertFalse(second)

        with embedding_run_lock() as retry:
            self.assertTrue(retry)
