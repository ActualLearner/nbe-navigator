"""Own sign-in (Dec 2026): Supabase Auth is replaced by backend-issued tokens.

- ``supabase_id`` becomes ``public_id``. Existing rows keep their UUID.
- Rows without an email were Supabase anonymous sessions: they become guests.
- Rows with an email were confirmed by Supabase: they count as verified.
  Their owners sign in once with an emailed code; Supabase never shared
  password hashes, and none are copied.
- Emails are normalized and made unique among accounts. A duplicate address
  (possible under Supabase, which compared case-sensitively) is merged into
  the oldest account, chats and saved documents included.
"""

import uuid

import django.db.models.deletion
import django.db.models.functions.text
from django.db import migrations, models


def adopt_supabase_users(apps, schema_editor):
    User = apps.get_model("users", "User")
    ChatSession = apps.get_model("chat", "ChatSession")
    SavedDocument = apps.get_model("documents", "SavedDocument")

    User.objects.filter(email="").update(is_guest=True)
    kept_by_email = {}
    for user in User.objects.exclude(email="").order_by("created_at", "pk"):
        email = user.email.strip().lower()
        kept = kept_by_email.get(email)
        if kept is None:
            kept_by_email[email] = user
            User.objects.filter(pk=user.pk).update(
                email=email, email_verified_at=user.created_at
            )
            continue
        ChatSession.objects.filter(user=user).update(user=kept)
        already = SavedDocument.objects.filter(user=kept).values("document_id")
        SavedDocument.objects.filter(user=user, document_id__in=already).delete()
        SavedDocument.objects.filter(user=user).update(user=kept)
        User.objects.filter(pk=user.pk).update(email="", is_guest=True)


class Migration(migrations.Migration):
    # The earliest migrations defining the models adopt_supabase_users uses.
    # Depending on later ones would let other apps' migration tests, which
    # migrate their app backwards, unapply this migration too.
    dependencies = [
        ("users", "0004_user_guest_messages_used"),
        ("chat", "0001_initial"),
        ("documents", "0003_saveddocument"),
    ]

    operations = [
        migrations.RenameField("user", "supabase_id", "public_id"),
        migrations.AlterField(
            model_name="user",
            name="public_id",
            field=models.UUIDField(default=uuid.uuid4, editable=False, unique=True),
        ),
        migrations.AddField(
            model_name="user",
            name="is_guest",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="user",
            name="email_verified_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="user",
            name="password",
            field=models.CharField(blank=True, max_length=128),
        ),
        migrations.RunPython(adopt_supabase_users, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name="user",
            constraint=models.UniqueConstraint(
                django.db.models.functions.text.Lower("email"),
                condition=models.Q(("is_guest", False), models.Q(("email", ""), _negated=True)),
                name="users_unique_account_email",
            ),
        ),
        migrations.CreateModel(
            name="RefreshToken",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("family", models.UUIDField(db_index=True, default=uuid.uuid4)),
                ("token_hash", models.CharField(max_length=64, unique=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("expires_at", models.DateTimeField()),
                ("used_at", models.DateTimeField(blank=True, null=True)),
                ("revoked_at", models.DateTimeField(blank=True, null=True)),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="+",
                        to="users.user",
                    ),
                ),
            ],
        ),
        migrations.CreateModel(
            name="EmailCode",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("email", models.EmailField(max_length=254)),
                (
                    "purpose",
                    models.CharField(
                        choices=[
                            ("sign_in", "Sign in or sign up"),
                            ("reset", "Password reset"),
                            ("change_email", "Change email"),
                        ],
                        max_length=20,
                    ),
                ),
                ("code_hash", models.CharField(max_length=64)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("expires_at", models.DateTimeField()),
                ("attempts", models.PositiveSmallIntegerField(default=0)),
                ("consumed_at", models.DateTimeField(blank=True, null=True)),
                (
                    "user",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.CASCADE,
                        to="users.user",
                    ),
                ),
            ],
            options={
                "indexes": [
                    models.Index(
                        fields=["email", "purpose", "created_at"],
                        name="users_email_email_453f15_idx",
                    )
                ],
            },
        ),
    ]
