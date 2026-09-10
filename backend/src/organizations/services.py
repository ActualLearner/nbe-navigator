"""Membership rules for the organization foundation (#145).

All rules are fail-closed: anything not explicitly permitted raises
``PermissionDenied`` (role rules) or ``ValueError``/``IntegrityError``
(state rules). The view layer maps those to HTTP responses.
"""

from __future__ import annotations

import secrets

from django.db import transaction
from django.db.models import Q

from .models import JOIN_CODE_LENGTH, Membership, Organization

MAX_ORG_NAME_LENGTH = 160


class PermissionDenied(Exception):
    """The actor's role does not permit the operation."""


class StateError(Exception):
    """The operation conflicts with current state (already in org, etc.)."""


def _membership_for(user) -> Membership | None:
    return Membership.objects.select_related("org").filter(user=user).first()


def my_membership(user) -> Membership | None:
    return _membership_for(user)


@transaction.atomic
def create_organization(user, name: str) -> Organization:
    name = (name or "").strip()
    if not name:
        raise StateError("An organization name is required.")
    name = name[:MAX_ORG_NAME_LENGTH]
    if _membership_for(user) is not None:
        raise StateError("You already belong to an organization — leave it first.")
    if Organization.objects.filter(
        name__iexact=name
    ).exists():  # case-insensitive uniqueness
        raise StateError("An organization with that name already exists.")
    org = Organization.objects.create(name=name, created_by=user)
    Membership.objects.create(org=org, user=user, role=Membership.Role.OWNER)
    return org


@transaction.atomic
def join_organization(user, code: str) -> Membership:
    code = (code or "").strip().upper()
    if len(code) != JOIN_CODE_LENGTH:
        raise StateError("That join code is invalid.")
    if _membership_for(user) is not None:
        raise StateError("You already belong to an organization — leave it first.")
    org = Organization.objects.filter(Q(join_code=code) & Q(join_enabled=True)).first()
    if org is None:
        # Invalid, revoked, or disabled codes are indistinguishable (generic).
        raise StateError("That join code is invalid.")
    return Membership.objects.create(org=org, user=user, role=Membership.Role.MEMBER)


def _require_manageable(actor, org: Organization) -> Membership:
    membership = Membership.objects.filter(user=actor, org=org).first()
    if membership is None or not membership.can_manage:
        raise PermissionDenied("Only owners and admins can manage the organization.")
    return membership


@transaction.atomic
def rotate_join_code(actor, org: Organization) -> str:
    _require_manageable(actor, org)
    org.join_code = "".join(
        secrets.choice("23456789ABCDEFGHJKMNPQRSTUVWXYZ") for _ in range(8)
    )
    org.join_enabled = True
    org.save(update_fields=["join_code", "join_enabled"])
    return org.join_code


@transaction.atomic
def revoke_join_code(actor, org: Organization) -> None:
    _require_manageable(actor, org)
    org.join_enabled = False
    org.save(update_fields=["join_enabled"])


@transaction.atomic
def enable_join_code(actor, org: Organization) -> None:
    _require_manageable(actor, org)
    org.join_enabled = True
    org.save(update_fields=["join_enabled"])


@transaction.atomic
def remove_member(actor, org: Organization, target_user_id: int) -> None:
    actor_membership = _require_manageable(actor, org)
    target = (
        Membership.objects.select_related("org")
        .filter(org=org, user_id=target_user_id)
        .first()
    )
    if target is None:
        raise StateError("That user is not a member of this organization.")
    if target.is_owner:
        raise PermissionDenied("The owner cannot be removed.")
    if target.role == Membership.Role.ADMIN and not actor_membership.is_owner:
        raise PermissionDenied("Only the owner can remove an admin.")
    target.delete()


@transaction.atomic
def leave_organization(actor, org: Organization) -> None:
    membership = Membership.objects.filter(user=actor, org=org).first()
    if membership is None:
        raise StateError("You are not a member of this organization.")
    if membership.is_owner:
        raise PermissionDenied(
            "The owner cannot leave — transfer ownership first (v3)."
        )
    membership.delete()
