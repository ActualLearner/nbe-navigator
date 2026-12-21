"""Production settings refuse to boot with configuration that fails silently."""

import os
import subprocess
import sys
from pathlib import Path

from django.test import SimpleTestCase

SRC = Path(__file__).resolve().parent.parent
EMAIL_VARS = (
    "EMAIL_HOST_PASSWORD",
    "EMAIL_PASSWORD",
    "RESEND_API_KEY",
    "EMAIL_BACKEND",
)


def boot_production_settings(**env: str) -> subprocess.CompletedProcess:
    """Import settings as a production process would (DEBUG off, no 'test' argv)."""
    environ = {k: v for k, v in os.environ.items() if k not in EMAIL_VARS}
    environ.update(DEBUG="False", **env)
    code = (
        "import config.settings as s; "
        "print('password-read' if s.EMAIL_HOST_PASSWORD == 'resend-key' else 'other')"
    )
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=SRC,
        env=environ,
        capture_output=True,
        text=True,
        timeout=60,
    )


class EmailPasswordGuardTests(SimpleTestCase):
    def test_heroku_config_var_name_is_read(self):
        result = boot_production_settings(EMAIL_HOST_PASSWORD="resend-key")
        self.assertEqual(result.returncode, 0, result.stderr[-500:])
        self.assertEqual(result.stdout.strip(), "password-read")

    def test_aliases_still_work(self):
        for name in ("EMAIL_PASSWORD", "RESEND_API_KEY"):
            result = boot_production_settings(**{name: "resend-key"})
            self.assertEqual(result.stdout.strip(), "password-read", name)

    def test_missing_password_fails_startup_instead_of_every_email(self):
        result = boot_production_settings()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("EMAIL_HOST_PASSWORD", result.stderr)

    def test_console_backend_needs_no_password(self):
        result = boot_production_settings(
            EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend"
        )
        self.assertEqual(result.returncode, 0, result.stderr[-500:])
