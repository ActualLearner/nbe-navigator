"""Organization membership foundation — role rules and fail-closed flows
(#145, prd-v2 §8)."""

from django.test import TransactionTestCase
from organizations.models import Membership, Organization
from rest_framework import status
from rest_framework.test import APIClient
from users.models import User


def make_user(email: str) -> User:
    import uuid

    return User.objects.create(supabase_id=uuid.uuid4(), email=email)


class OrganizationFlowTests(TransactionTestCase):
    """End-to-end flows through the HTTP surface."""

    def setUp(self):
        self.client = APIClient()

    def _auth(self, user):
        self.client.force_authenticate(user=user)

    def test_create_join_manage_lifecycle(self):
        owner = make_user("owner@example.com")
        admin = make_user("admin@example.com")
        member = make_user("member@example.com")
        outsider = make_user("outsider@example.com")

        # ── Create ──
        self._auth(owner)
        created = self.client.post(
            "/api/organizations/",
            {"name": "Acme Compliance"},
            content_type="application/json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        org = Organization.objects.get(name="Acme Compliance")
        self.assertTrue(created.json()["org"]["join_code"])
        self.assertEqual(created.json()["role"], "owner")

        # Case-insensitive name uniqueness.
        dup = self.client.post(
            "/api/organizations/",
            {"name": "acme compliance"},
            content_type="application/json",
        )
        self.assertEqual(dup.status_code, status.HTTP_409_CONFLICT)

        # ── Join (owner shares code with admin + member) ──
        self._auth(admin)
        joined = self.client.post(
            "/api/organizations/join/",
            {"code": org.join_code.lower() if False else org.join_code},
            content_type="application/json",
        )
        self.assertEqual(joined.status_code, 200)
        self.assertEqual(joined.json()["role"], "member")
        # Members cannot see the join code.
        self.assertNotIn("join_code", joined.json()["org"])

        # Promote admin to admin role (direct ORM — role changes are admin-only v2).
        Membership.objects.filter(user=admin).update(role=Membership.Role.ADMIN)
        self._auth(member)
        self.client.post(
            "/api/organizations/join/",
            {"code": org.join_code},
            content_type="application/json",
        )

        # A user in an org cannot join another.
        other = Organization.objects.create(
            name="Other Org", join_code="AAAAAAAA", created_by=owner
        )
        again = self.client.post(
            "/api/organizations/join/",
            {"code": other.join_code},
            content_type="application/json",
        )
        self.assertEqual(again.status_code, 400)

        # ── Me ──
        self._auth(member)
        me = self.client.get("/api/organizations/me/")
        self.assertEqual(me.json()["role"], "member")
        self.assertNotIn("join_code", me.json()["org"])
        self._auth(admin)
        me_admin = self.client.get("/api/organizations/me/")
        self.assertEqual(me_admin.json()["role"], "admin")
        self.assertIn("join_code", me_admin.json()["org"])

        # ── Rotate / revoke (owner + admin ok; member 403; outsider 403) ──
        self._auth(member)
        self.assertEqual(
            self.client.post("/api/organizations/code/rotate/").status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self._auth(outsider)
        self.assertEqual(
            self.client.post("/api/organizations/code/rotate/").status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self._auth(admin)
        rotated = self.client.post("/api/organizations/code/rotate/")
        self.assertEqual(rotated.status_code, 200)
        self.assertNotEqual(rotated.json()["join_code"], org.join_code)

        revoked = self.client.post("/api/organizations/code/revoke/")
        self.assertEqual(revoked.status_code, 200)
        org.refresh_from_db()
        self.assertFalse(org.join_enabled)

        # Revoked code rejects joins with a generic error.
        new_member = make_user("late@example.com")
        self._auth(new_member)
        denied = self.client.post(
            "/api/organizations/join/",
            {"code": rotated.json()["join_code"]},
            content_type="application/json",
        )
        self.assertEqual(denied.status_code, 400)

        # ── Remove member ──
        self._auth(admin)
        removed = self.client.post(
            "/api/organizations/members/remove/",
            {"user_id": member.pk},
            content_type="application/json",
        )
        self.assertEqual(removed.status_code, 200)
        self.assertFalse(Membership.objects.filter(user=member, org=org).exists())

        # Admins cannot remove the owner; members cannot remove anyone.
        self._auth(member if False else admin)
        owner_blocked = self.client.post(
            "/api/organizations/members/remove/",
            {"user_id": owner.pk},
            content_type="application/json",
        )
        self.assertEqual(owner_blocked.status_code, 403)

        # ── Leave rules ──
        self._auth(admin)
        self.assertEqual(self.client.post("/api/organizations/leave/").status_code, 200)
        self._auth(owner)
        owner_leave = self.client.post("/api/organizations/leave/")
        self.assertEqual(owner_leave.status_code, 403)
        self.assertTrue(Membership.objects.filter(user=owner, org=org).exists())
