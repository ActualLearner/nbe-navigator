"""RagChatBot orchestrator wiring, retrieval shaping, and scoping."""

from datetime import date

from django.test import TestCase, TransactionTestCase

from chat.services.rag_chain import RETRIEVAL_K, RagChatBot
from core.document import Chunk as LCDocument
from core.llm import FakeLLMClient
from documents.tests import factories
from documents.tests.factories import create_document

from .helpers import drain as _drain


class FakeVectorAdapter:
    """In-memory fake implementing the adapter's scoped-search interface.

    Emulates the production contract: the scope filters *inside* the search
    and fails closed. Records every call for assertions.
    """

    def __init__(self, docs: list | None = None):
        self.docs = docs or []
        self.calls: list[dict] = []

    async def asearch(self, query, *, k=5, source_urls=None, metadata_filter=None):
        self.calls.append(
            {
                "query": query,
                "k": k,
                "source_urls": source_urls,
                "metadata_filter": metadata_filter,
            }
        )
        allowed = set(source_urls) if source_urls else None
        out = []
        for d in self.docs:
            if allowed is not None and d.metadata["source_url"] not in allowed:
                continue
            out.append(d)
        return out[:k]


class OrchestratorWiringTests(TransactionTestCase):
    """End-to-end wiring with a fake LLM and an empty fake vector adapter.

    Uses TransactionTestCase (not TestCase) so that Documents created in the
    test body are committed to the database and visible to the worker thread
    that sync_to_async dispatches build_structured_context to.
    """

    def setUp(self):
        factories.seed_sources()

    def _bot(self, reply: str) -> tuple[RagChatBot, FakeVectorAdapter]:
        llm = FakeLLMClient(responses=[reply])
        adapter = FakeVectorAdapter()
        return RagChatBot(adapter, llm), adapter

    def test_count_question_returns_structured_documents_and_skips_retrieval(self):
        # Compute the real "last month" so the fixture matches whatever date.today()
        # resolves when stream_answer calls build_plan internally.
        today = date.today()
        if today.month == 1:
            last_year, last_month = today.year - 1, 12
        else:
            last_year, last_month = today.year, today.month - 1

        create_document(
            filename="x.pdf",
            title="Directive X",
            category="Directives",
            source_url="https://nbe.gov.et/files/x.pdf",
            upload_year=last_year,
            upload_month=last_month,
        )
        bot, adapter = self._bot("There is 1 directive from last month.")

        events = list(
            _drain(bot.stream_answer("How many directives last month?", history=[]))
        )
        done = events[-1]

        self.assertTrue(done["done"])
        # Structured documents surfaced for the navigation UI.
        self.assertEqual(len(done["documents"]), 1)
        self.assertEqual(done["documents"][0]["title"], "Directive X")
        result = done["result"]
        self.assertEqual(result.source_urls, ["https://nbe.gov.et/files/x.pdf"])
        self.assertTrue(result.came_from_structured_facts)
        # Pure structural question — semantic search never runs.
        self.assertEqual(adapter.calls, [])

        # No prompt-header artifact may leak into the user-facing answer.
        self.assertNotIn("STRUCTURED DOCUMENT FACTS", result.answer)
        self.assertIn(
            "1 document in Directives or Domestic Directives (last month)",
            result.answer,
        )
        self.assertNotIn("document id", result.answer)

    def test_named_availability_does_not_add_unrelated_semantic_matches(self):
        unrelated = OrchestratorContentPathTests._make_doc(
            "https://nbe.gov.et/files/decoy.pdf", "space laser is an unrelated phrase"
        )
        adapter = FakeVectorAdapter([unrelated])
        bot = RagChatBot(adapter, FakeLLMClient(["No exact title match."]))

        events = list(
            _drain(
                bot.stream_answer(
                    "Do you have a document about Space Laser?", history=[]
                )
            )
        )

        self.assertTrue(events[-1]["done"])
        self.assertEqual(adapter.calls, [])
        self.assertEqual(events[-1]["result"].source_urls, [])

    def test_named_availability_with_content_miss_is_deterministic(self):
        llm = FakeLLMClient(["Unsafe unsupported answer"])
        adapter = FakeVectorAdapter()
        bot = RagChatBot(adapter, llm)

        events = list(
            _drain(
                bot.stream_answer(
                    "Do you have a document about Space Laser, "
                    "and explain its requirements?",
                    history=[],
                )
            )
        )

        self.assertIn("No documents", events[-1]["result"].answer)
        self.assertTrue(events[-1]["result"].came_from_structured_facts)
        self.assertEqual(llm._call_count, 0)
        self.assertEqual(adapter.calls, [])


# ── Content-question reaches retrieval without crashing (fix #38 Bug B) ──────


class OrchestratorContentPathTests(TransactionTestCase):
    """Verify that a content/list question drives the full scoped-retrieval
    path without TypeError.  This is the test that would have caught Bug B."""

    def _bot_with_docs(self, reply: str, fake_docs: list) -> RagChatBot:
        """Build a RagChatBot whose scoped search returns *fake_docs*."""
        llm = FakeLLMClient(responses=[reply])
        return RagChatBot(FakeVectorAdapter(fake_docs), llm)

    @staticmethod
    def _make_doc(url: str, text: str = "chunk text") -> LCDocument:
        return LCDocument(page_content=text, metadata={"source_url": url})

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
        result = done["result"]
        self.assertFalse(result.came_from_structured_facts)
        self.assertIn("Capital requirements are …", result.answer)

    def test_unscoped_content_question_searches_without_a_scope(self):
        docs = [
            self._make_doc("https://nbe.gov.et/files/a.pdf", "capital rules"),
        ]
        bot = self._bot_with_docs("Answer …", docs)
        list(
            _drain(
                bot.stream_answer(
                    "What are the minimum capital requirements?", history=[]
                )
            )
        )
        # Unscoped retrieval passes no source_urls into the search call.
        self.assertIsNone(bot.vector_store.calls[0]["source_urls"])

    def test_content_question_searches_every_document_of_the_category(self):
        """A category says where to look: in all of it, not in its newest 20,
        whose titles are not sources of the answer either."""
        urls = [f"https://nbe.gov.et/files/{n}.pdf" for n in range(25)]
        for n, url in enumerate(urls):
            create_document(
                filename=f"{n}.pdf",
                title=f"Directive {n}",
                category="Directives",
                source_url=url,
                upload_year=2000 + n,
                upload_month=1,
            )
        bot = self._bot_with_docs(
            "Bureaus need a licence [1].", [self._make_doc(urls[0], "bureau rules")]
        )
        events = list(
            _drain(
                bot.stream_answer(
                    "Explain the directive on exchange bureaus", history=[]
                )
            )
        )
        done = events[-1]
        self.assertEqual(set(bot.vector_store.calls[0]["source_urls"]), set(urls))
        self.assertEqual([d["title"] for d in done["documents"]], ["Directive 0"])
        self.assertEqual(done["result"].source_urls, [urls[0]])
        self.assertEqual([c["source_url"] for c in done["citations"]], [urls[0]])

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
        source_urls = done["result"].source_urls
        self.assertEqual(
            len(source_urls),
            len(set(source_urls)),
            "Duplicate source URLs must not appear in the done event",
        )

    def test_explicit_document_ids_scope_search_to_pinned_document(self):
        """With explicit_document_ids set, the pinned document's source_url is
        passed INTO the search call, only chunks from it come back, and other
        corpus documents never surface (issues #41/#46)."""
        pinned = create_document(
            filename="pinned.pdf",
            title="Payment Instrument Issuer Directive",
            category="Directives",
            source_url="https://nbe.gov.et/files/pinned.pdf",
            upload_year=2024,
            upload_month=7,
        )
        create_document(
            filename="other.pdf",
            title="Negarit Gazeta",
            category="Regulation",
            source_url="https://nbe.gov.et/files/other.pdf",
        )
        docs = [
            self._make_doc("https://nbe.gov.et/files/other.pdf", "unrelated text"),
            self._make_doc("https://nbe.gov.et/files/pinned.pdf", "issuer rules"),
        ]
        bot = self._bot_with_docs("The pinned directive says … [1]", docs)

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
        # Scoping happens inside the search, not as post-trimming.
        self.assertEqual(
            bot.vector_store.calls[0]["source_urls"],
            ["https://nbe.gov.et/files/pinned.pdf"],
        )
        result = done["result"]
        self.assertIn("https://nbe.gov.et/files/pinned.pdf", result.source_urls)
        self.assertNotIn("https://nbe.gov.et/files/other.pdf", result.source_urls)
        self.assertEqual([d["id"] for d in done["documents"]], [pinned.id])

    def test_stale_conversation_pin_does_not_fall_back_to_global_search(self):
        decoy = self._make_doc("https://nbe.gov.et/files/decoy.pdf", "capital rules")
        llm = FakeLLMClient(["Unsafe fallback answer"])
        adapter = FakeVectorAdapter([decoy])
        bot = RagChatBot(adapter, llm)

        events = list(
            _drain(
                bot.stream_answer(
                    "What does it say about capital requirements?",
                    history=[],
                    fallback_document_ids=(987654321,),
                )
            )
        )
        done = events[-1]

        self.assertTrue(done["done"])
        self.assertIn("no longer available", done["result"].answer)
        self.assertEqual(done["result"].source_urls, [])
        self.assertEqual(done["documents"], [])
        self.assertEqual(llm._call_count, 0)
        self.assertEqual(adapter.calls, [])

    def test_scoped_search_matching_nothing_stays_empty(self):
        """A pinned document with no embedded chunks yields an honest empty
        scoped result — no silent fallback to unfiltered corpus chunks."""
        pinned = create_document(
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
        result = done["result"]
        # Fail closed: the unrelated corpus chunk must NOT leak in.
        self.assertNotIn("https://nbe.gov.et/files/other.pdf", result.source_urls)
        self.assertEqual(bot.vector_store.calls[0]["k"], RETRIEVAL_K)

    def test_qa_prompt_carries_scoped_note_only_when_scoped(self):
        from chat.services.rag_chain import _SCOPED_DOCUMENT_NOTE

        bot = self._bot_with_docs("x", [])
        scoped = bot._qa_prompt(False, is_document_scoped=True)
        unscoped = bot._qa_prompt(False)
        self.assertIn(_SCOPED_DOCUMENT_NOTE.strip(), scoped.messages[0].prompt.template)
        self.assertNotIn(
            _SCOPED_DOCUMENT_NOTE.strip(), unscoped.messages[0].prompt.template
        )


# ── _dedupe_by_document unit tests (fix #38) ─────────────────────────────────


class RetrievalHelperTests(TestCase):
    """Unit tests for the post-retrieval shaping helper."""

    def _doc(self, url, text="text"):
        """Attribute-style doc (LangChain Document shape)."""
        return LCDocument(page_content=text, metadata={"source_url": url})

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
        docs = [
            LCDocument(page_content="orphan1", metadata={}),
            LCDocument(page_content="orphan2", metadata={}),
        ]
        result = RagChatBot._dedupe_by_document(docs)
        self.assertEqual(len(result), 2, "Docs without source_url must all be kept")


# ── explicit_document_ids forwarding spy (fix #38 / seam for #41) ─────────────


class ExplicitDocumentIdsForwardingTests(TransactionTestCase):
    """Verify that explicit_document_ids supplied to stream_answer is
    forwarded through to _gather_context without being dropped or altered.
    This keeps issue #41 (scoped retrieval) honest."""

    def _bot(self, reply: str) -> RagChatBot:
        llm = FakeLLMClient(responses=[reply])
        return RagChatBot(FakeVectorAdapter(), llm)

    def test_stream_answer_forwards_explicit_document_ids(self):
        bot = self._bot("ok")
        captured = {}

        original = bot._gather_context

        async def spy(
            question,
            history,
            explicit_document_ids=(),
            fallback_document_ids=(),
        ):
            captured["explicit_document_ids"] = explicit_document_ids
            captured["fallback_document_ids"] = fallback_document_ids
            return await original(
                question,
                history,
                explicit_document_ids,
                fallback_document_ids,
            )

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
        self.assertEqual(captured.get("fallback_document_ids"), ())


class ConversationalReferentTests(TransactionTestCase):
    """Scope-marked follow-ups bind to the conversation's pinned document
    when the client sends no explicit ids (#53)."""

    def _bot_with_docs(self, reply: str, fake_docs: list) -> RagChatBot:
        llm = FakeLLMClient(responses=[reply])
        return RagChatBot(FakeVectorAdapter(fake_docs), llm)

    @staticmethod
    def _make_doc(url: str, text: str = "chunk text") -> LCDocument:
        return LCDocument(page_content=text, metadata={"source_url": url})

    def _pinned_document(self) -> object:
        return create_document(
            filename="pinned.pdf",
            title="Payment Instrument Issuer Directive",
            category="Directives",
            source_url="https://nbe.gov.et/files/pinned.pdf",
        )

    def test_scope_marked_followup_binds_last_pinned_document(self):
        """\"What does it say about …\" after a pinned answer searches only the
        pinned document — the referent resolves from the prior turn."""
        pinned = self._pinned_document()
        docs = [
            self._make_doc("https://nbe.gov.et/files/other.pdf", "unrelated text"),
            self._make_doc("https://nbe.gov.et/files/pinned.pdf", "issuer rules"),
        ]
        bot = self._bot_with_docs("The directive says …", docs)

        events = list(
            _drain(
                bot.stream_answer(
                    "What does it say about minimum capital?",
                    history=[],
                    fallback_document_ids=(pinned.id,),
                )
            )
        )

        done = events[-1]
        self.assertTrue(done.get("done"))
        # The bound referent restricts the search itself, not post-trimming.
        self.assertEqual(
            bot.vector_store.calls[0]["source_urls"],
            ["https://nbe.gov.et/files/pinned.pdf"],
        )
        result = done["result"]
        self.assertIn("https://nbe.gov.et/files/pinned.pdf", result.source_urls)
        self.assertNotIn("https://nbe.gov.et/files/other.pdf", result.source_urls)

    def test_followup_without_scope_markers_stays_unscoped(self):
        """A question with no scope markers must not silently inherit the
        conversation's earlier document — full-corpus behaviour is unchanged."""
        pinned = self._pinned_document()
        docs = [
            self._make_doc("https://nbe.gov.et/files/other.pdf", "other text"),
            self._make_doc("https://nbe.gov.et/files/pinned.pdf", "pinned text"),
        ]
        bot = self._bot_with_docs("Corpus-wide answer …", docs)

        list(
            _drain(
                bot.stream_answer(
                    "What are the capital requirements for banks?",
                    history=[],
                    fallback_document_ids=(pinned.id,),
                )
            )
        )

        self.assertIsNone(bot.vector_store.calls[0]["source_urls"])

    def test_scope_markers_without_fallback_ids_stay_unscoped(self):
        """A scope-marked question in a conversation that never pinned a
        document must not crash and must search the whole corpus."""
        docs = [self._make_doc("https://nbe.gov.et/files/a.pdf", "some text")]
        bot = self._bot_with_docs("Answer …", docs)

        events = list(
            _drain(
                bot.stream_answer(
                    "What does this document say about licensing?",
                    history=[],
                    fallback_document_ids=(),
                )
            )
        )

        self.assertTrue(events[-1].get("done"))
        self.assertIsNone(bot.vector_store.calls[0]["source_urls"])
