"""Guest → account chat transfer via one-time tokens (#144)."""

from datetime import timedelta

from django.test import TransactionTestCase
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from chat.models import ChatSession, ChatTransferToken
from chat.services.transfer import claim_transfer_token, mint_transfer_token
from documents.models import SavedDocument
from documents.tests.factories import create_document
from users.tests import create_test_user as make_user


class TransferTokenMintViewTests(TransactionTestCase):
    def setUp(self):
        self.client = APIClient()

    def test_guest_can_mint_and_hash_is_stored(self):
        guest = make_user("mint@example.com", anonymous=True)
        self.client.force_authenticate(user=guest)

        response = self.client.post("/api/sessions/transfer-token/")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        raw = response.json()["token"]
        self.assertTrue(raw)
        token = ChatTransferToken.objects.get(anonymous_user=guest)
        # Only the SHA-256 hash is stored; the raw token never lands in the DB.
        self.assertNotEqual(token.token_hash, raw)
        self.assertEqual(len(token.token_hash), 64)
        self.assertIsNone(token.used_at)

    def test_permanent_user_cannot_mint(self):
        user = make_user("perm@example.com")
        self.client.force_authenticate(user=user)

        response = self.client.post("/api/sessions/transfer-token/")

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(ChatTransferToken.objects.count(), 0)

    def test_mint_requires_authentication(self):
        response = self.client.post("/api/sessions/transfer-token/")
        self.assertIn(
            response.status_code,
            {status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN},
        )


class TransferClaimViewTests(TransactionTestCase):
    def setUp(self):
        self.client = APIClient()
        self.guest = make_user("guest@example.com", anonymous=True)
        self.permanent = make_user("real@example.com")
        self.session_a = ChatSession.objects.create(user=self.guest, name="A")
        self.session_b = ChatSession.objects.create(user=self.guest, name="B")
        self.saved = SavedDocument.objects.create(
            user=self.guest,
            document=create_document(
                filename="d.pdf",
                title="D",
                source_url="https://nbe.gov.et/files/d.pdf",
            ),
        )

    def _mint(self) -> str:
        return mint_transfer_token(self.guest)

    def _claim(self, token: str):
        self.client.force_authenticate(user=self.permanent)
        return self.client.post(
            "/api/sessions/claim/", {"token": token}, content_type="application/json"
        )

    def test_claim_moves_guest_sessions_and_saved_docs(self):
        raw = self._mint()

        response = self._claim(raw)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["sessions"], 2)
        self.session_a.refresh_from_db()
        self.session_b.refresh_from_db()
        self.saved.refresh_from_db()
        self.assertEqual(self.session_a.user, self.permanent)
        self.assertEqual(self.session_b.user, self.permanent)
        self.assertEqual(self.saved.user, self.permanent)
        token = ChatTransferToken.objects.get(anonymous_user=self.guest)
        self.assertIsNotNone(token.used_at)

    def test_claim_merges_duplicate_saved_documents(self):
        SavedDocument.objects.create(
            user=self.permanent,
            document=self.saved.document,
            note="Existing bookmark",
        )
        raw = self._mint()

        response = self._claim(raw)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            SavedDocument.objects.filter(
                user=self.permanent, document=self.saved.document
            ).count(),
            1,
        )
        self.assertFalse(SavedDocument.objects.filter(user=self.guest).exists())
        self.assertIsNotNone(
            ChatTransferToken.objects.get(anonymous_user=self.guest).used_at
        )

    def test_token_is_single_use(self):
        raw = self._mint()
        self.assertEqual(self._claim(raw).status_code, 200)

        second = self._claim(raw)

        self.assertEqual(second.status_code, 400)

    def test_expired_token_is_rejected(self):
        raw = self._mint()
        token = ChatTransferToken.objects.get(anonymous_user=self.guest)
        token.expires_at = timezone.now() - timedelta(minutes=1)
        token.save(update_fields=["expires_at"])

        response = self._claim(raw)

        self.assertEqual(response.status_code, 400)

    def test_unknown_token_is_rejected_with_generic_error(self):
        response = self._claim("not-a-real-token")

        self.assertEqual(response.status_code, 400)

    def test_missing_token_body_is_rejected(self):
        self.client.force_authenticate(user=self.permanent)
        response = self.client.post(
            "/api/sessions/claim/", {}, content_type="application/json"
        )
        self.assertEqual(response.status_code, 400)

    def test_anonymous_caller_cannot_claim(self):
        raw = self._mint()
        # A guest attempting to claim gets 403 and the token stays redeemable.
        self.client.force_authenticate(user=self.guest)
        response = self.client.post(
            "/api/sessions/claim/", {"token": raw}, content_type="application/json"
        )
        self.assertEqual(response.status_code, 403)
        self.assertIsNone(
            ChatTransferToken.objects.get(anonymous_user=self.guest).used_at
        )

    def test_claim_moves_only_the_token_owner_rows(self):
        other_guest = make_user("other-guest@example.com", anonymous=True)
        other_session = ChatSession.objects.create(user=other_guest, name="Other")
        raw = self._mint()

        self._claim(raw)

        other_session.refresh_from_db()
        self.assertEqual(other_session.user, other_guest)

    def test_service_claim_is_atomic_under_double_redemption(self):
        raw = self._mint()

        first = claim_transfer_token(raw, self.permanent)
        with self.assertRaises(ValueError):
            claim_transfer_token(raw, self.permanent)
        self.assertEqual(first, 2)
        self.assertEqual(ChatSession.objects.filter(user=self.permanent).count(), 2)
