import uuid
from datetime import date

from asgiref.sync import async_to_sync
from chat.models import ChatMessage, ChatSession
from chat.serializers import MessageSerializer
from chat.services.question_signals import analyze_question, analyze_question_plan
from chat.services.rag_chain import RagChatBot
from chat.services.structured_retrieval import build_structured_context
from django.test import TestCase, TransactionTestCase
from documents.models import Document
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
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


# A fixed "today" keeps relative date phrases deterministic in tests.
_TODAY = date(2026, 6, 23)


class QuestionSignalsTests(TestCase):
    def test_pure_count_is_not_a_content_question(self):
        s = analyze_question("How many documents do you have?", today=_TODAY)
        self.assertTrue(s.wants_count)
        self.assertFalse(s.is_content_question)
        self.assertTrue(s.has_structured_intent)

    def test_count_with_content_marker_stays_content_question(self):
        s = analyze_question(
            "How many directives are there and what do they require?", today=_TODAY
        )
        self.assertTrue(s.wants_count)
        self.assertIn("Directives", s.categories)
        # "what ... require" is a content marker → semantic retrieval should run.
        self.assertTrue(s.is_content_question)

    def test_availability_and_category_detection(self):
        s = analyze_question(
            "Do you have any public notices about mobile money?", today=_TODAY
        )
        self.assertTrue(s.wants_availability)
        self.assertIn("Public Notice", s.categories)

    def test_quarterly_reports_map_to_quarterly_bulletin(self):
        s = analyze_question("How many of them are quarterly reports?", today=_TODAY)
        self.assertTrue(s.wants_count)
        self.assertEqual(s.categories, ("Quarterly Bulletin",))

    def test_annual_reports_alias(self):
        s = analyze_question("How many annual reports has NBE published?", today=_TODAY)
        self.assertTrue(s.wants_count)
        self.assertIn("Annual Report", s.categories)

    def test_financial_stability_alias(self):
        s = analyze_question(
            "Do you have a financial stability report from 2022?", today=_TODAY
        )
        self.assertTrue(s.wants_availability)
        self.assertIn("Financial Stability Report", s.categories)

    def test_last_month_window(self):
        s = analyze_question(
            "How many documents were released last month?", today=_TODAY
        )
        self.assertIsNotNone(s.date_window)
        self.assertEqual(
            (s.date_window.start_year, s.date_window.start_month), (2026, 5)
        )
        self.assertEqual((s.date_window.end_year, s.date_window.end_month), (2026, 5))

    def test_this_quarter_window_capped_at_current_month(self):
        s = analyze_question("Which directives came out this quarter?", today=_TODAY)
        self.assertEqual(s.date_window.start_month, 4)  # Q2 starts in April
        self.assertEqual(s.date_window.end_month, 6)  # capped at June (today)

    def test_explicit_year(self):
        s = analyze_question("Show me regulations from 2023", today=_TODAY)
        self.assertEqual(s.date_window.start_year, 2023)
        self.assertEqual(s.date_window.end_year, 2023)

    def test_plain_content_question_has_no_structured_intent(self):
        s = analyze_question(
            "What are the minimum capital requirements for payment issuers?",
            today=_TODAY,
        )
        self.assertFalse(s.has_structured_intent)
        self.assertTrue(s.is_content_question)


class StructuredRetrievalTests(TestCase):
    def _make(self, **kwargs):
        defaults = dict(filename="d.pdf", title="Doc", category="Directives")
        defaults.update(kwargs)
        # source_url must be unique per row.
        defaults.setdefault(
            "source_url", f"https://nbe.gov.et/files/{uuid.uuid4().hex}.pdf"
        )
        return Document.objects.create(**defaults)

    def test_counts_only_matching_category_and_window(self):
        self._make(category="Directives", upload_year=2026, upload_month=5, title="A")
        self._make(category="Directives", upload_year=2026, upload_month=5, title="B")
        self._make(category="Directives", upload_year=2026, upload_month=3, title="Old")
        self._make(category="Regulation", upload_year=2026, upload_month=5, title="Reg")

        plan = analyze_question_plan(
            "How many directives were released last month?", today=_TODAY
        )
        ctx = build_structured_context(plan)

        # Last month = May 2026, category Directives → only A and B.
        self.assertEqual(ctx.total_count, 2)
        titles = {d.title for d in ctx.matched_documents}
        self.assertEqual(titles, {"A", "B"})
        self.assertIn("May 2026", ctx.as_prompt_block())

    def test_empty_match_reports_zero(self):
        self._make(category="Directives", upload_year=2020, upload_month=1)
        plan = analyze_question_plan(
            "Do you have any guidelines from 2023?", today=_TODAY
        )
        ctx = build_structured_context(plan)
        self.assertTrue(ctx.is_empty)
        self.assertIn("No documents", ctx.as_prompt_block())


class OrchestratorWiringTests(TransactionTestCase):
    """End-to-end wiring with a fake LLM and the in-memory vector adapter.

    Uses TransactionTestCase (not TestCase) so that Documents created in the
    test body are committed to the database and visible to the worker thread
    that sync_to_async dispatches build_structured_context to.
    """

    def _bot(self, reply: str) -> RagChatBot:
        llm = GenericFakeChatModel(messages=iter([AIMessage(content=reply)]))

        # vector_store is unused for pure-count questions; pass a stub retriever.
        class _Store:
            def as_retriever(self, **kwargs):
                class _R:
                    def get_relevant_documents(self, query):
                        return []

                return _R()

        return RagChatBot(_Store(), llm)

    def test_count_question_returns_structured_documents_and_skips_retrieval(self):
        # Compute the real "last month" so the fixture matches whatever date.today()
        # resolves when stream_answer calls analyze_question internally.
        today = date.today()
        if today.month == 1:
            last_year, last_month = today.year - 1, 12
        else:
            last_year, last_month = today.year, today.month - 1

        Document.objects.create(
            filename="x.pdf",
            title="Directive X",
            category="Directives",
            source_url="https://nbe.gov.et/files/x.pdf",
            upload_year=last_year,
            upload_month=last_month,
        )
        bot = self._bot("There is 1 directive from last month.")

        events = list(
            _drain(bot.stream_answer("How many directives last month?", history=[]))
        )
        done = events[-1]

        self.assertTrue(done["done"])
        # Structured documents surfaced for the navigation UI.
        self.assertEqual(len(done["documents"]), 1)
        self.assertEqual(done["documents"][0]["title"], "Directive X")
        self.assertEqual(done["source_urls"], ["https://nbe.gov.et/files/x.pdf"])


def _drain(async_gen):
    """Collect an async generator into a list synchronously for tests."""

    async def _collect():
        return [item async for item in async_gen]

    return async_to_sync(_collect)()


class ChatEndpointTests(TransactionTestCase):
    def setUp(self):
        import uuid

        self.user = User.objects.create(
            email="test@example.com", supabase_id=uuid.uuid4()
        )
        self.user2 = User.objects.create(
            email="other@example.com", supabase_id=uuid.uuid4()
        )
        self.session = ChatSession.objects.create(user=self.user, name="My session")

    def test_ask_requires_auth(self):
        response = self.client.post(
            f"/api/sessions/{self.session.id}/messages/ask/",
            {"content": "hello"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 401)

    def test_ask_enforces_ownership(self):
        self.client.force_authenticate(user=self.user2)
        response = self.client.post(
            f"/api/sessions/{self.session.id}/messages/ask/",
            {"content": "hello"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 404)

    def test_ask_sse_streaming(self):
        self.client.force_authenticate(user=self.user)
        # Mock RagChatBot.create or mock bot
        from unittest.mock import AsyncMock, patch

        with patch("chat.views.RagChatBot.create") as mock_create:
            mock_bot = AsyncMock()

            async def mock_stream(content, history, explicit_document_ids=()):
                yield {
                    "done": True,
                    "answer": "There are 5 documents.",
                    "documents": [],
                    "source_urls": [],
                }

            mock_bot.stream_answer = mock_stream
            mock_create.return_value = mock_bot

            response = self.client.post(
                f"/api/sessions/{self.session.id}/messages/ask/",
                {"content": "how many directives"},
                content_type="application/json",
            )
            self.assertEqual(response.status_code, 200)

            content = response.streaming_content
            # collect streaming content
            output = b"".join(list(content))
            self.assertIn(b"done", output)
            self.assertIn(b"documents", output)
