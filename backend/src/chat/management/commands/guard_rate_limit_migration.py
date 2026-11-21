"""Block an unsafe rolling deployment of the quota-counter identity change."""

from os import getenv

from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.db.migrations.recorder import MigrationRecorder


class Command(BaseCommand):
    help = "Require drained writers before the one-time rate-limit migration."
    requires_system_checks = []

    def handle(self, *args, **options):
        migration = ("chat", "0009_ratelimitcounter_window_kind")
        if migration in MigrationRecorder(connection).applied_migrations():
            return
        if getenv("RATE_LIMIT_MIGRATION_DRAINED") != "true":
            raise CommandError(
                "Stop and drain all old web/one-off writers before applying "
                "chat.0009. Follow docs/reference/deployment.md, then explicitly "
                "set RATE_LIMIT_MIGRATION_DRAINED=true for this deployment. "
                "No migrations have been run."
            )
