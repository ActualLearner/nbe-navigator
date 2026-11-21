from datetime import datetime, timezone

from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from users.tests import create_test_user


class RateLimitWindowMigrationTests(TransactionTestCase):
    old_target = [("chat", "0008_chattransfertoken")]
    new_target = [("chat", "0009_ratelimitcounter_window_kind")]

    def _migrate(self, targets):
        executor = MigrationExecutor(connection)
        executor.migrate(targets)
        return executor.loader.project_state(targets).apps

    def test_legacy_usage_is_preserved_and_rollback_keeps_usage(self):
        latest = MigrationExecutor(connection).loader.graph.leaf_nodes()
        self.addCleanup(self._migrate, latest)
        user = create_test_user(email="migration@example.com")
        old_apps = self._migrate(self.old_target)
        OldCounter = old_apps.get_model("chat", "RateLimitCounter")
        midnight = datetime(2026, 11, 21, tzinfo=timezone.utc)
        minute = midnight.replace(hour=12, minute=34)
        for start, count in ((midnight, 7), (minute, 2)):
            OldCounter.objects.create(
                user_id=user.pk,
                action="chat_message",
                window_start=start,
                count=count,
            )

        new_apps = self._migrate(self.new_target)
        Counter = new_apps.get_model("chat", "RateLimitCounter")
        self.assertEqual(
            set(Counter.objects.values_list("window_kind", "window_start", "count")),
            {
                ("per_day", midnight, 7),
                ("per_minute", midnight, 7),
                ("per_minute", minute, 2),
            },
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            Counter.objects.create(
                user_id=user.pk,
                action="chat_message",
                window_kind="per_day",
                window_start=midnight,
            )
        with self.assertRaises(IntegrityError), transaction.atomic():
            Counter.objects.create(
                user_id=user.pk,
                action="chat_message",
                window_kind="unknown",
                window_start=midnight,
            )

        # Even a larger burst count is retained conservatively on rollback.
        Counter.objects.filter(window_start=midnight, window_kind="per_minute").update(
            count=8
        )
        old_apps = self._migrate(self.old_target)
        Counter = old_apps.get_model("chat", "RateLimitCounter")
        self.assertEqual(
            set(Counter.objects.values_list("window_start", "count")),
            {(midnight, 8), (minute, 2)},
        )
