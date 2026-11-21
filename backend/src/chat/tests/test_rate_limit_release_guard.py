"""Release safety for the one-time quota-counter identity migration."""

import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.db.migrations.recorder import MigrationRecorder
from django.test import SimpleTestCase, TestCase

GUARD = "chat.management.commands.guard_rate_limit_migration.getenv"


class RateLimitReleaseGuardTests(TestCase):
    def _mark_pending(self):
        MigrationRecorder(connection).migration_qs.filter(
            app="chat", name="0009_ratelimitcounter_window_kind"
        ).delete()

    @patch(GUARD, return_value=None)
    def test_applied_migration_needs_no_confirmation(self, getenv):
        call_command("guard_rate_limit_migration")
        getenv.assert_not_called()

    @patch(GUARD, return_value=None)
    def test_pending_migration_is_blocked_without_confirmation(self, getenv):
        self._mark_pending()
        with self.assertRaisesRegex(CommandError, "Stop and drain"):
            call_command("guard_rate_limit_migration")

    @patch(GUARD, return_value="true")
    def test_pending_migration_allows_explicit_operator_confirmation(self, getenv):
        self._mark_pending()
        call_command("guard_rate_limit_migration")
        getenv.assert_called_once_with("RATE_LIMIT_MIGRATION_DRAINED")

    @patch(GUARD, return_value="false")
    def test_false_confirmation_is_still_blocked(self, getenv):
        self._mark_pending()
        with self.assertRaisesRegex(CommandError, "Stop and drain"):
            call_command("guard_rate_limit_migration")


class MigrationScriptGuardTests(SimpleTestCase):
    def test_guard_failure_stops_release_and_entrypoint_before_migrate(self):
        scripts = Path(settings.BASE_DIR).parent / "scripts"
        with TemporaryDirectory() as directory:
            directory = Path(directory)
            python = directory / "python"
            python.write_text(
                '#!/bin/sh\nprintf "%s\\n" "$*" >> "$GUARD_CALL_LOG"\n'
                'case "$*" in *guard_rate_limit_migration*) exit 1;; esac\n'
            )
            python.chmod(0o755)
            # The entrypoint's unrelated /tmp cleanup must not touch real
            # files while the test exercises its migration dispatch.
            rm = directory / "rm"
            rm.write_text("#!/bin/sh\nexit 0\n")
            rm.chmod(0o755)
            log = directory / "calls"
            for name, shell in (("release.sh", "sh"), ("entrypoint.sh", "bash")):
                with self.subTest(script=name):
                    log.write_text("")
                    result = subprocess.run(
                        [shell, str(scripts / name)],
                        env={
                            **os.environ,
                            "PATH": f"{directory}:{os.environ['PATH']}",
                            "GUARD_CALL_LOG": str(log),
                            "SKIP_MIGRATE": "false",
                        },
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual(
                        log.read_text().splitlines(),
                        ["src/manage.py guard_rate_limit_migration"],
                    )
