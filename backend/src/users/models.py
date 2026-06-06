"""
User model for NBE Navigator.

What we store here is a lightweight profile record, keyed on the Supabase user
UUID, which gives us a stable FK target for ChatSession and anything else that
needs to be scoped to a user.  It is created on first verified request and
never duplicated (get_or_create on supabase_id).

Fields deliberately kept minimal — Supabase is the source of truth for email,
name, and auth metadata.
"""

import uuid

from django.db import models


class User(models.Model):
    supabase_id = models.UUIDField(unique=True, db_index=True)
    email = models.EmailField(blank=True)
    full_name = models.CharField(max_length=160, blank=True)
    organization = models.CharField(max_length=160, blank=True)
    role = models.CharField(max_length=120, blank=True)
    preferred_home = models.CharField(
        max_length=20,
        choices=[("chat", "Chat"), ("documents", "Documents")],
        default="chat",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField(auto_now=True)

    @property
    def is_authenticated(self):
        return True

    @property
    def is_anonymous(self):
        return False

    class Meta:
        verbose_name = "User"
        verbose_name_plural = "Users"
        ordering = ["-last_seen_at"]

    def __str__(self) -> str:
        return self.email or str(self.supabase_id)

    @classmethod
    def get_or_create_from_claims(cls, claims: dict) -> "User":
        """
        Upsert a User from a verified JWT payload.

        Called by SupabaseJWTAuthentication on every authenticated request.
        The `sub` claim is the Supabase user UUID and is the only required
        field — `email` is best-effort.
        """
        supabase_id = uuid.UUID(claims["sub"])
        email = claims.get("email", "")

        user, created = cls.objects.get_or_create(
            supabase_id=supabase_id,
            defaults={"email": email},
        )

        # Keep the cached email fresh if it changed in Supabase.
        if not created and email and user.email != email:
            user.email = email
            user.save(update_fields=["email", "last_seen_at"])

        return user
