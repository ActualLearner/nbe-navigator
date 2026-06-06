import uuid
from unittest.mock import Mock, patch

from django.test import RequestFactory, TestCase, override_settings
from rest_framework.exceptions import AuthenticationFailed
from users.authentication import SupabaseJWTAuthentication
from users.models import User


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
        response.json.return_value = {"id": str(user_id), "email": "auth@example.com"}
        mock_get.return_value = response

        request = self.factory.get("/api/documents/", HTTP_AUTHORIZATION="Bearer token")
        user, token = SupabaseJWTAuthentication().authenticate(request)

        self.assertEqual(token, "token")
        self.assertEqual(user.supabase_id, user_id)
        self.assertEqual(user.email, "auth@example.com")
        mock_get.assert_called_once()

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
