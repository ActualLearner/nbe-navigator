"""Organization membership foundation (prd-v2 §8, #145).

A user belongs to at most one organization in v2 (CONTEXT.md). The
foundation is rows + membership management only: nothing shares *content*
across an org (that is v3), so this app never touches retrieval or
``AccessScope`` semantics. ``User.organization`` remains the free-text
Affiliation profile field and is intentionally unrelated.
"""

from __future__ import annotations

import secrets

from django.db import models

JOIN_CODE_LENGTH = 8
# Unambiguous alphabet: no 0/O, 1/I/L to survive hand-typing.
_JOIN_CODE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"


def generate_join_code() -> str:
    return "".join(secrets.choice(_JOIN_CODE_ALPHABET) for _ in range(JOIN_CODE_LENGTH))


class Organization(models.Model):
    name = models.CharField(max_length=160, unique=True)
    join_code = models.CharField(
        max_length=JOIN_CODE_LENGTH,
        unique=True,
        default=generate_join_code,
    )
    join_enabled = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        "users.User",
        on_delete=models.PROTECT,
        related_name="organizations_created",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Membership(models.Model):
    class Role(models.TextChoices):
        OWNER = "owner", "Owner"
        ADMIN = "admin", "Admin"
        MEMBER = "member", "Member"

    org = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="memberships",
    )
    user = models.OneToOneField(
        "users.User",
        on_delete=models.CASCADE,
        related_name="org_membership",
    )
    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.MEMBER,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user"], name="organizations_one_org_per_user"
            ),
        ]
        indexes = [
            models.Index(fields=["org", "role"], name="organizations_org_role_idx"),
        ]
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.user_id} @ {self.org_id} as {self.role}"

    @property
    def is_owner(self) -> bool:
        return self.role == self.Role.OWNER

    @property
    def can_manage(self) -> bool:
        return self.role in {self.Role.OWNER, self.Role.ADMIN}
