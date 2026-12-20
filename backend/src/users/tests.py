import uuid
from unittest.mock import Mock, patch

from django.test import RequestFactory, TestCase, override_settings
from rest_framework.exceptions import AuthenticationFailed

from users.authentication import _REJECTED, SupabaseJWTAuthentication
from users.models import User


def create_test_user(
    email: str | None = None, *, anonymous: bool = False, **kwargs
) -> User:
    """Shared test factory for the app that owns :class:`User`.

    Other apps' test suites import this instead of re-implementing user
    creation (DRY) — ``anonymous=True`` simulates an anonymous Supabase
    session the way the authentication layer marks one.
    """
    user = User.objects.create(
        supabase_id=uuid.uuid4(),
        email=email or f"{uuid.uuid4()}@example.test",
        **kwargs,
    )
    if anonymous:
        user.auth_is_anonymous = True
    return user


class SupabaseJWTAuthenticationTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()

    @override_settings(
        SUPABASE_URL="https://example.supabase.co", SUPABASE_ANON_KEY="anon"
    )
    @patch("users.authentication._decode_token_with_jwks", return_value=None)
    @patch("users.authentication.requests.get")
    def test_falls_back_to_supabase_user_endpoint(self, mock_get, _mock_jwks):
        user_id = uuid.uuid4()
        response = Mock(status_code=200)
        response.json.return_value = {
            "id": str(user_id),
            "email": "auth@example.com",
            "is_anonymous": True,
        }
        mock_get.return_value = response

        request = self.factory.get("/api/documents/", HTTP_AUTHORIZATION="Bearer token")
        user, token = SupabaseJWTAuthentication().authenticate(request)

        self.assertEqual(token, "token")
        self.assertEqual(user.supabase_id, user_id)
        self.assertEqual(user.email, "auth@example.com")
        self.assertTrue(user.auth_is_anonymous)
        mock_get.assert_called_once()

    @patch("users.authentication._decode_token")
    def test_anonymous_claim_stashed_on_user(self, mock_decode):
        """Supabase anonymous sessions carry is_anonymous=true; the auth layer
        must surface that on the user for guest-quota enforcement (#133)."""
        sub = uuid.uuid4()
        mock_decode.return_value = {"sub": str(sub), "is_anonymous": True}
        request = self.factory.get("/api/documents/", HTTP_AUTHORIZATION="Bearer t")

        user, _ = SupabaseJWTAuthentication().authenticate(request)
        self.assertTrue(user.auth_is_anonymous)

        mock_decode.return_value = {"sub": str(sub)}
        user2, _ = SupabaseJWTAuthentication().authenticate(request)
        self.assertFalse(user2.auth_is_anonymous)

    @override_settings(
        SUPABASE_URL="https://example.supabase.co", SUPABASE_ANON_KEY="anon"
    )
    @patch("users.authentication._decode_token_with_jwks", return_value=None)
    @patch("users.authentication.requests.get")
    def test_rejects_invalid_supabase_user_endpoint_token(self, mock_get, _mock_jwks):
        mock_get.return_value = Mock(status_code=401)

        request = self.factory.get("/api/documents/", HTTP_AUTHORIZATION="Bearer bad")

        with self.assertRaises(AuthenticationFailed):
            SupabaseJWTAuthentication().authenticate(request)

        self.assertFalse(User.objects.exists())

    @override_settings(
        SUPABASE_URL="https://example.supabase.co", SUPABASE_ANON_KEY="anon"
    )
    @patch("users.authentication._decode_token_with_jwks", return_value=_REJECTED)
    @patch("users.authentication.requests.get")
    def test_jwks_rejection_does_not_call_supabase_auth(self, mock_get, _mock_jwks):
        """A token the JWKS path definitively rejected (expired, bad signature)
        must fail closed without an outbound HTTP request — otherwise every bad
        token becomes a Supabase Auth call (request amplification)."""
        request = self.factory.get(
            "/api/documents/", HTTP_AUTHORIZATION="Bearer expired"
        )

        with self.assertRaises(AuthenticationFailed):
            SupabaseJWTAuthentication().authenticate(request)

        mock_get.assert_not_called()

    @override_settings(SUPABASE_URL="https://example.supabase.co")
    def test_jwks_expired_token_returns_rejected_sentinel(self):
        import jwt as pyjwt

        from users.authentication import _decode_token_with_jwks

        with patch("users.authentication._get_jwks_client") as mock_client:
            mock_client.return_value.get_signing_key_from_jwt.side_effect = (
                pyjwt.ExpiredSignatureError("expired")
            )
            self.assertIs(_decode_token_with_jwks("token"), _REJECTED)

    @override_settings(SUPABASE_URL="https://example.supabase.co")
    def test_jwks_unavailable_returns_none_for_fallback(self):
        import jwt as pyjwt

        from users.authentication import _decode_token_with_jwks

        with patch("users.authentication._get_jwks_client") as mock_client:
            mock_client.return_value.get_signing_key_from_jwt.side_effect = (
                pyjwt.PyJWKClientError("no key")
            )
            self.assertIsNone(_decode_token_with_jwks("token"))


class UserUpsertTests(TestCase):
    def test_last_seen_at_refreshes_when_stale(self):
        from datetime import timedelta

        from django.utils import timezone

        sub = uuid.uuid4()
        user = User.objects.create(supabase_id=sub, email="seen@example.com")
        stale = timezone.now() - timedelta(hours=2)
        User.objects.filter(pk=user.pk).update(last_seen_at=stale)

        User.get_or_create_from_claims({"sub": str(sub), "email": "seen@example.com"})

        user.refresh_from_db()
        self.assertGreater(user.last_seen_at, stale + timedelta(hours=1))

    def test_email_update_persists(self):
        sub = uuid.uuid4()
        User.objects.create(supabase_id=sub, email="old@example.com")

        user = User.get_or_create_from_claims(
            {"sub": str(sub), "email": "new@example.com"}
        )

        user.refresh_from_db()
        self.assertEqual(user.email, "new@example.com")


class AccountApiTests(TestCase):
    def setUp(self):
        from rest_framework.test import APIClient

        self.user = User.objects.create(
            supabase_id=uuid.uuid4(), email="account@example.com"
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def test_account_get_and_patch_profile(self):
        get_response = self.client.get("/api/account/")

        self.assertEqual(get_response.status_code, 200)
        self.assertEqual(get_response.data["email"], "account@example.com")
        self.assertEqual(get_response.data["stats"]["saved_documents"], 0)

        patch_response = self.client.patch(
            "/api/account/",
            {
                "full_name": "NBE Researcher",
                "organization": "Example Fintech",
                "role": "Compliance",
                "preferred_home": "documents",
                "email": "ignored@example.com",
            },
            format="json",
        )

        self.assertEqual(patch_response.status_code, 200)
        self.assertEqual(patch_response.data["full_name"], "NBE Researcher")
        self.assertEqual(patch_response.data["preferred_home"], "documents")
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "account@example.com")

    def test_invalid_preferred_home_returns_friendly_payload(self):
        response = self.client.patch(
            "/api/account/", {"preferred_home": "dashboard"}, format="json"
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("user_message", response.data)
