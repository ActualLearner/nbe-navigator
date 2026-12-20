"""Serializer contracts: message output shape and input hardening."""

import uuid

from django.test import TestCase

from chat.models import ChatMessage, ChatSession
from chat.serializers import MessageSerializer
from users.models import User


class ChatMessageSourceTests(TestCase):
    def test_message_serializer_includes_source_urls(self):
        user = User.objects.create(supabase_id=uuid.uuid4(), email="chat@example.com")
        session = ChatSession.objects.create(user=user, name="Sources")
        message = ChatMessage.objects.create(
            session=session,
            role=ChatMessage.Role.AI,
            content="Answer with source.",
            source_urls=["https://nbe.gov.et/files/source.pdf"],
        )

        data = MessageSerializer(message).data

        self.assertEqual(data["source_urls"], ["https://nbe.gov.et/files/source.pdf"])


class ChatInputSerializerTests(TestCase):
    """Hardening added after the robustness audit: bounded/deduped
    document_ids and no empty-after-stripping content."""

    def _validate(self, payload):
        from chat.serializers import ChatMessageInputSerializer

        serializer = ChatMessageInputSerializer(data=payload)
        return serializer, serializer.is_valid()

    def test_control_character_only_content_is_rejected(self):
        serializer, valid = self._validate({"content": "\x00\x01\x02"})
        self.assertFalse(valid)
        self.assertIn("content", serializer.errors)

    def test_document_ids_are_deduped(self):
        serializer, valid = self._validate(
            {"content": "Summarize this document", "document_ids": [7, 7, 3]}
        )
        self.assertTrue(valid, serializer.errors)
        self.assertEqual(serializer.validated_data["document_ids"], [7, 3])

    def test_document_ids_capped_at_ten(self):
        serializer, valid = self._validate(
            {"content": "hi", "document_ids": list(range(1, 13))}
        )
        self.assertFalse(valid)
        self.assertIn("document_ids", serializer.errors)

    def test_non_positive_document_ids_rejected(self):
        serializer, valid = self._validate({"content": "hi", "document_ids": [0]})
        self.assertFalse(valid)
