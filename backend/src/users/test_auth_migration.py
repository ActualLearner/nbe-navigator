"""users.0005: Supabase-era rows become guests and verified accounts.

Calls the migration's data step directly instead of driving
MigrationExecutor: older migration tests leave apps half-migrated with
flushed seed rows, which makes re-migrating order-dependent.
"""

import importlib
import uuid
from datetime import UTC, datetime

from django.apps import apps
from django.db import connection
from django.test import TestCase

from chat.models import ChatSession
from users.models import User

migration = importlib.import_module("users.migrations.0005_own_auth")
UNIQUE_EMAIL = next(
    c for c in User._meta.constraints if c.name == "users_unique_account_email"
)


class AdoptSupabaseUsersTests(TestCase):
    def test_rows_are_adopted_and_duplicate_emails_merge_into_the_oldest(self):
        # Supabase compared emails case-sensitively, so case duplicates may
        # exist before the constraint does.
        with connection.schema_editor() as editor:
            editor.remove_constraint(User, UNIQUE_EMAIL)
        anon_id = uuid.uuid4()
        User.objects.create(public_id=anon_id, email="")
        oldest = User.objects.create(email=" Ana@Example.com")
        dupe = User.objects.create(email="ana@example.com")
        ChatSession.objects.create(user=dupe, name="Moved")
        User.objects.filter(pk=oldest.pk).update(
            created_at=datetime(2026, 9, 1, tzinfo=UTC)
        )

        migration.adopt_supabase_users(apps, None)
        with connection.schema_editor() as editor:
            editor.add_constraint(User, UNIQUE_EMAIL)  # the adopted data satisfies it

        guest = User.objects.get(public_id=anon_id)
        self.assertTrue(guest.is_guest)
        self.assertIsNone(guest.email_verified_at)
        kept = User.objects.get(pk=oldest.pk)
        self.assertEqual((kept.email, kept.is_guest), ("ana@example.com", False))
        self.assertEqual(kept.email_verified_at, datetime(2026, 9, 1, tzinfo=UTC))
        self.assertEqual(kept.password, "")
        self.assertEqual(ChatSession.objects.get(name="Moved").user_id, kept.pk)
        merged = User.objects.get(pk=dupe.pk)
        self.assertEqual((merged.email, merged.is_guest), ("", True))
