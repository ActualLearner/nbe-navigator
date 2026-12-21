"""Accounts for Birr AI: guests and email accounts, owned by this backend.

Since Dec 2026 the backend issues its own tokens (``users.tokens``) instead of
trusting Supabase. A ``User`` is either a guest (``is_guest``: created on the
first chat, no email) or an email account (verified through a 6-digit emailed
code, optionally with a password). ``public_id`` is the stable external id;
it held the Supabase user UUID before the move, so existing rows keep theirs.
"""

import hashlib
import hmac
import uuid
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower
from django.utils import timezone


class User(models.Model):
    class Tier(models.TextChoices):
        FREE = "free", "Free"

    public_id = models.UUIDField(unique=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(blank=True)
    is_guest = models.BooleanField(default=False)
    email_verified_at = models.DateTimeField(null=True, blank=True)
    # Django password hash; empty for guests and code-only accounts.
    password = models.CharField(max_length=128, blank=True)
    full_name = models.CharField(max_length=160, blank=True)
    organization = models.CharField(max_length=160, blank=True)
    role = models.CharField(max_length=120, blank=True)
    # Subscription tier (D35): determines answer-model power via the
    # MODEL_TIERS settings mapping. v2 ships everyone on `free` with
    # admin-only assignment — billing arrives in v3.
    tier = models.CharField(
        max_length=20,
        choices=Tier.choices,
        default=Tier.FREE,
    )
    # Guest lifetime chat usage must survive deletion of chat messages/sessions.
    # The authoritative guest identity still comes from the verified Supabase
    # claim on each request; this counter stores completed replies only.
    guest_messages_used = models.PositiveIntegerField(default=0)
    preferred_home = models.CharField(
        max_length=20,
        choices=[("chat", "Chat"), ("documents", "Documents")],
        default="chat",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "User"
        verbose_name_plural = "Users"
        ordering = ["-last_seen_at"]
        constraints = [
            models.UniqueConstraint(
                Lower("email"),
                condition=Q(is_guest=False) & ~Q(email=""),
                name="users_unique_account_email",
            ),
        ]

    def __str__(self) -> str:
        return self.email or f"guest {self.public_id}"

    @property
    def is_authenticated(self):
        return True

    @property
    def is_anonymous(self):
        return False

    @property
    def auth_is_anonymous(self) -> bool:
        """Guest flag read by chat quota code (name kept from the Supabase era)."""
        return self.is_guest

    def set_password(self, raw_password: str) -> None:
        self.password = make_password(raw_password)

    def check_password(self, raw_password: str) -> bool:
        if not self.password:
            return False
        return check_password(raw_password, self.password)

    def touch(self) -> None:
        """Refresh last_seen_at at most hourly (no write on every request)."""
        if self.last_seen_at < timezone.now() - timedelta(hours=1):
            # last_seen_at is auto_now: saving it is what refreshes it.
            self.save(update_fields=["last_seen_at"])


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


class RefreshToken(models.Model):
    """One link in a rotating refresh-token chain ("family").

    Only a SHA-256 hash of the raw token is stored. Each use rotates the
    token: the presented row is marked used and a new row joins the family.
    Presenting an already-used token means it leaked, so the whole family
    is revoked (RFC 9700 §4.14 refresh-token rotation).
    """

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="+")
    family = models.UUIDField(default=uuid.uuid4, db_index=True)
    token_hash = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    def __str__(self) -> str:
        return f"refresh token {self.token_hash[:8]}… (user {self.user_id})"

    @staticmethod
    def hash(raw_token: str) -> str:
        return hashlib.sha256(raw_token.encode()).hexdigest()


class EmailCode(models.Model):
    """A 6-digit code emailed to prove control of an address.

    Stored as an HMAC (keyed by SECRET_KEY) so a database leak does not
    reveal live codes. A new code for the same address and purpose replaces
    the old one; each code allows a few attempts and expires in minutes.
    """

    class Purpose(models.TextChoices):
        SIGN_IN = "sign_in", "Sign in or sign up"
        RESET = "reset", "Password reset"
        CHANGE_EMAIL = "change_email", "Change email"

    email = models.EmailField()
    purpose = models.CharField(max_length=20, choices=Purpose.choices)
    # The account changing its email (CHANGE_EMAIL only).
    user = models.ForeignKey(User, null=True, blank=True, on_delete=models.CASCADE)
    code_hash = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    consumed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["email", "purpose", "created_at"])]

    def __str__(self) -> str:
        return f"{self.purpose} code for {self.email}"

    @staticmethod
    def hash(code: str) -> str:
        key = settings.SECRET_KEY.encode()
        return hmac.new(key, f"email-code:{code}".encode(), hashlib.sha256).hexdigest()
