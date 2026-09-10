"""Per-tier answer-model resolution (D35, #142)."""

from unittest.mock import patch

from django.test import TestCase, override_settings
from users.models import User


def make_user(**kwargs) -> User:
    import uuid

    kwargs.setdefault("email", "tier@example.com")
    return User.objects.create(supabase_id=uuid.uuid4(), **kwargs)


class ResolveAnswerModelTests(TestCase):
    def test_default_tier_resolves_to_free_model(self):
        user = make_user()
        self.assertEqual(
            user.tier, User.Tier.FREE, "v2 ships everyone on the free tier"
        )
        self.assertEqual(
            resolve(user),
            settings_free_model(),
            "free tier maps to the configured GROQ model",
        )

    def test_guest_user_resolves_to_free_model(self):
        # Guests are ordinary User rows created from anonymous Supabase
        # claims (blank email) — they resolve through the default tier.
        user = make_user(email="")
        self.assertEqual(resolve(user), settings_free_model())

    def test_tier_missing_from_mapping_falls_back_to_free(self):
        user = make_user(tier="enterprise")
        with override_settings(MODEL_TIERS={"free": "free-model"}):
            self.assertEqual(resolve(user), "free-model")

    def test_higher_tier_uses_its_mapped_model(self):
        user = make_user(tier="pro")
        with override_settings(MODEL_TIERS={"free": "free-model", "pro": "pro-model"}):
            self.assertEqual(resolve(user), "pro-model")

    def test_empty_mapping_falls_back_to_groq_model(self):
        user = make_user()
        with override_settings(MODEL_TIERS={}):
            self.assertEqual(resolve(user), settings_groq_model())

    def test_missing_free_key_falls_back_to_groq_model(self):
        user = make_user()
        with override_settings(MODEL_TIERS={"pro": "pro-model"}):
            self.assertEqual(resolve(user), settings_groq_model())


class TierSerializerTests(TestCase):
    def test_account_payload_exposes_tier(self):
        from users.serializers import AccountSerializer

        data = AccountSerializer(make_user()).data
        self.assertEqual(data["tier"], User.Tier.FREE)


class EndpointModelSelectionTests(TestCase):
    def test_ask_endpoint_creates_bot_with_tier_model(self):
        from asgiref.sync import async_to_sync
        from chat.models import ChatSession
        from rest_framework.test import APIClient

        user = make_user()
        session = ChatSession.objects.create(user=user, name="Tiers")
        client = APIClient()
        client.force_authenticate(user=user)

        captured = {}

        class _FakeBot:
            async def stream_answer(self, *args, **kwargs):
                yield {
                    "done": True,
                    "result": type(
                        "R",
                        (),
                        {
                            "answer": "ok",
                            "source_urls": [],
                            "came_from_structured_facts": False,
                        },
                    )(),
                    "session_name": None,
                    "documents": [],
                    "document_tag_ids": [],
                }

        with patch("chat.views.RagChatBot.create") as mock_create:
            mock_create.return_value = _FakeBot()

            response = client.post(
                f"/api/sessions/{session.id}/messages/ask/",
                {"content": "hello"},
                content_type="application/json",
            )
            self.assertIn(response.status_code, (200, 201))
            async_to_sync(_drain)(response)

            self.assertTrue(mock_create.called)
            captured["model_name"] = mock_create.call_args.kwargs.get("model_name")

        self.assertEqual(captured["model_name"], settings_free_model())


def resolve(user):
    from chat.services.tiers import resolve_answer_model

    return resolve_answer_model(user)


def settings_free_model():
    from django.conf import settings

    return settings.MODEL_TIERS["free"]


def settings_groq_model():
    from django.conf import settings

    return settings.GROQ_MODEL


async def _drain(response):
    async for _ in response.streaming_content:
        pass
