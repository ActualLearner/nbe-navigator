"""RagChatBot orchestrator wiring, retrieval shaping, and scoping."""

from datetime import date

from chat.services.rag_chain import RagChatBot
from django.test import TestCase, TransactionTestCase
from documents.models import Document
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from .helpers import drain as _drain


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


class SignatureGuardTests(TestCase):
    """Cheap unit tests that bind the real method signatures so this class of
    TypeError fails loudly next time, rather than silently becoming the generic
    error message."""

    def test_public_methods_accept_explicit_document_ids(self):
        import inspect

        for name in ("ask", "stream_answer"):
            sig = inspect.signature(getattr(RagChatBot, name))
            self.assertIn(
                "explicit_document_ids",
                sig.parameters,
                f"RagChatBot.{name} must accept explicit_document_ids",
            )

    def test_retrieve_accepts_shaping_kwargs(self):
        import inspect

        sig = inspect.signature(RagChatBot._retrieve)
        self.assertIn(
            "group_by_document",
            sig.parameters,
            "_retrieve must accept group_by_document",
        )
        self.assertIn(
            "filter_urls",
            sig.parameters,
            "_retrieve must accept filter_urls",
        )


# ── Content-question reaches retrieval without crashing (fix #38 Bug B) ──────


class OrchestratorContentPathTests(TransactionTestCase):
    """Verify that a content/list question drives the full _retrieve shaping
    path without TypeError.  This is the test that would have caught Bug B."""

    def _bot_with_docs(self, reply: str, fake_docs: list) -> RagChatBot:
        """Build a RagChatBot whose retriever returns *fake_docs* synchronously."""
        llm = GenericFakeChatModel(messages=iter([AIMessage(content=reply)]))

        class _FakeRetriever:
            def get_relevant_documents(self, query):
                return fake_docs

        class _Store:
            def as_retriever(self, **kwargs):
                return _FakeRetriever()

        return RagChatBot(_Store(), llm)

    def _make_doc(self, url: str, text: str = "chunk text") -> object:
        """Return a LangChain-style Document stub with metadata."""
        from types import SimpleNamespace

        return SimpleNamespace(
            page_content=text,
            metadata={"source_url": url},
        )

    def test_content_question_streams_without_type_error(self):
        """A content question must complete with a 'done' event, not raise."""
        docs = [
            self._make_doc(
                "https://nbe.gov.et/files/a.pdf", "capital requirements text"
            ),
            self._make_doc("https://nbe.gov.et/files/b.pdf", "licensing terms text"),
        ]
        bot = self._bot_with_docs("Capital requirements are …", docs)

        events = list(
            _drain(
                bot.stream_answer(
                    "What are the minimum capital requirements for payment issuers?",
                    history=[],
                )
            )
        )

        done = events[-1]
        self.assertTrue(done.get("done"), "stream_answer must emit a done event")
        self.assertFalse(
            done.get("answer", "").startswith("The assistant had trouble"),
            "stream_answer must not emit the generic error string",
        )

    def test_list_question_hits_group_by_document_path(self):
        """A 'list' intent question sets group_by_document=True; retrieval must
        still complete and deduplicate correctly."""
        docs = [
            self._make_doc("https://nbe.gov.et/files/a.pdf", "first chunk from A"),
            self._make_doc("https://nbe.gov.et/files/a.pdf", "second chunk from A"),
            self._make_doc("https://nbe.gov.et/files/b.pdf", "only chunk from B"),
        ]
        bot = self._bot_with_docs("Here are the documents …", docs)

        events = list(
            _drain(
                bot.stream_answer(
                    "List all documents about mobile money",
                    history=[],
                )
            )
        )

        done = events[-1]
        self.assertTrue(done.get("done"))
        # Source URLs must be de-duplicated: only a.pdf and b.pdf, not a.pdf twice.
        source_urls = done.get("source_urls", [])
        self.assertEqual(
            len(source_urls),
            len(set(source_urls)),
            "Duplicate source URLs must not appear in the done event",
        )

    def test_explicit_document_ids_scope_retrieval_to_pinned_document(self):
        """With explicit_document_ids set, only chunks from the pinned
        document's source_url survive retrieval, the pinned document appears
        in the structured payload, and other corpus documents do not leak
        into sources (issues #41/#46)."""
        pinned = Document.objects.create(
            filename="pinned.pdf",
            title="Payment Instrument Issuer Directive",
            category="Directives",
            source_url="https://nbe.gov.et/files/pinned.pdf",
            upload_year=2024,
            upload_month=7,
        )
        Document.objects.create(
            filename="other.pdf",
            title="Negarit Gazeta",
            category="Regulation",
            source_url="https://nbe.gov.et/files/other.pdf",
        )
        docs = [
            self._make_doc("https://nbe.gov.et/files/other.pdf", "unrelated text"),
            self._make_doc("https://nbe.gov.et/files/pinned.pdf", "issuer rules"),
        ]
        bot = self._bot_with_docs("The pinned directive says …", docs)

        events = list(
            _drain(
                bot.stream_answer(
                    "Summarize this document",
                    history=[],
                    explicit_document_ids=(pinned.id,),
                )
            )
        )

        done = events[-1]
        self.assertTrue(done.get("done"))
        self.assertIn("https://nbe.gov.et/files/pinned.pdf", done["source_urls"])
        self.assertNotIn("https://nbe.gov.et/files/other.pdf", done["source_urls"])
        self.assertEqual([d["id"] for d in done["documents"]], [pinned.id])

    def test_pinned_document_without_embedded_chunks_falls_back_to_corpus(self):
        """If the pinned document has no embedded chunks, retrieval must fall
        back to the unfiltered set instead of answering from empty context."""
        pinned = Document.objects.create(
            filename="unembedded.pdf",
            title="Unembedded Directive",
            category="Directives",
            source_url="https://nbe.gov.et/files/unembedded.pdf",
        )
        docs = [self._make_doc("https://nbe.gov.et/files/other.pdf", "corpus text")]
        bot = self._bot_with_docs("Best-effort answer …", docs)

        events = list(
            _drain(
                bot.stream_answer(
                    "Summarize this document",
                    history=[],
                    explicit_document_ids=(pinned.id,),
                )
            )
        )

        done = events[-1]
        self.assertTrue(done.get("done"))
        # The fallback keeps the corpus chunk so the LLM has *some* context.
        self.assertIn("https://nbe.gov.et/files/other.pdf", done["source_urls"])

    def test_qa_prompt_carries_scoped_note_only_when_scoped(self):
        from chat.services.rag_chain import _SCOPED_DOCUMENT_NOTE

        bot = self._bot_with_docs("x", [])
        scoped = bot._qa_prompt(False, is_document_scoped=True)
        unscoped = bot._qa_prompt(False)
        self.assertIn(_SCOPED_DOCUMENT_NOTE.strip(), scoped.messages[0].prompt.template)
        self.assertNotIn(
            _SCOPED_DOCUMENT_NOTE.strip(), unscoped.messages[0].prompt.template
        )


# ── _dedupe_by_document / _apply_filter_urls unit tests (fix #38) ────────────


class RetrievalHelperTests(TestCase):
    """Unit tests for the two static post-retrieval shaping helpers."""

    def _doc(self, url, text="text"):
        """Attribute-style doc (LangChain Document shape)."""
        from types import SimpleNamespace

        return SimpleNamespace(page_content=text, metadata={"source_url": url})

    def _dict_doc(self, url, text="text"):
        """Dict-style doc (some retriever adapters return plain dicts)."""
        return {"page_content": text, "metadata": {"source_url": url}}

    def _no_url_doc(self, text="orphan"):
        """Doc with no source_url in metadata."""
        from types import SimpleNamespace

        return SimpleNamespace(page_content=text, metadata={})

    # _dedupe_by_document ---

    def test_dedupe_keeps_first_chunk_per_url(self):
        docs = [
            self._doc("https://a.pdf", "first"),
            self._doc("https://a.pdf", "second"),  # duplicate — should be dropped
            self._doc("https://b.pdf", "only"),
        ]
        result = RagChatBot._dedupe_by_document(docs)
        urls = [RagChatBot._doc_source_url(d) for d in result]
        self.assertEqual(urls, ["https://a.pdf", "https://b.pdf"])

    def test_dedupe_keeps_none_url_docs(self):
        docs = [self._no_url_doc("orphan1"), self._no_url_doc("orphan2")]
        result = RagChatBot._dedupe_by_document(docs)
        self.assertEqual(len(result), 2, "Docs without source_url must all be kept")

    def test_dedupe_handles_dict_shaped_docs(self):
        docs = [
            self._dict_doc("https://a.pdf", "chunk 1"),
            self._dict_doc("https://a.pdf", "chunk 2"),
        ]
        result = RagChatBot._dedupe_by_document(docs)
        self.assertEqual(len(result), 1)

    # _apply_filter_urls ---

    def test_filter_keeps_only_allowed_urls(self):
        docs = [
            self._doc("https://a.pdf"),
            self._doc("https://b.pdf"),
            self._doc("https://c.pdf"),
        ]
        result = RagChatBot._apply_filter_urls(docs, ["https://a.pdf", "https://c.pdf"])
        urls = [RagChatBot._doc_source_url(d) for d in result]
        self.assertEqual(sorted(urls), ["https://a.pdf", "https://c.pdf"])

    def test_filter_falls_back_to_full_list_when_nothing_matches(self):
        """If filtering would remove everything (e.g. no embedded chunks yet),
        fall back to the unfiltered set to avoid an empty-context answer."""
        docs = [self._doc("https://a.pdf"), self._doc("https://b.pdf")]
        result = RagChatBot._apply_filter_urls(docs, ["https://nonexistent.pdf"])
        self.assertEqual(
            len(result), 2, "Must fall back to full list when filter empties results"
        )

    def test_filter_with_none_is_no_op(self):
        docs = [self._doc("https://a.pdf")]
        result = RagChatBot._apply_filter_urls(docs, None)
        self.assertEqual(result, docs)

    def test_filter_with_empty_list_is_no_op(self):
        docs = [self._doc("https://a.pdf")]
        result = RagChatBot._apply_filter_urls(docs, [])
        self.assertEqual(result, docs)


# ── explicit_document_ids forwarding spy (fix #38 / seam for #41) ─────────────


class ExplicitDocumentIdsForwardingTests(TransactionTestCase):
    """Verify that explicit_document_ids supplied to stream_answer / ask is
    forwarded through to _gather_context without being dropped or altered.
    This keeps issue #41 (scoped retrieval) honest."""

    def _bot(self, reply: str) -> RagChatBot:
        llm = GenericFakeChatModel(messages=iter([AIMessage(content=reply)]))

        class _Store:
            def as_retriever(self, **_):
                class _R:
                    def get_relevant_documents(self, q):
                        return []

                return _R()

        return RagChatBot(_Store(), llm)

    def test_stream_answer_forwards_explicit_document_ids(self):
        bot = self._bot("ok")
        captured = {}

        original = bot._gather_context

        async def spy(question, history, explicit_document_ids=()):
            captured["explicit_document_ids"] = explicit_document_ids
            return await original(question, history, explicit_document_ids)

        bot._gather_context = spy

        list(
            _drain(
                bot.stream_answer(
                    "What are capital requirements?",
                    history=[],
                    explicit_document_ids=(1, 2, 3),
                )
            )
        )

        self.assertEqual(
            captured.get("explicit_document_ids"),
            (1, 2, 3),
            "stream_answer must forward explicit_document_ids to _gather_context",
        )
