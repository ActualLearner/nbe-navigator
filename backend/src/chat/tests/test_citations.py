"""Citations: source-URL collection (#70) and numbered [n] citations (#270)."""

import json
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import psycopg
from asgiref.sync import async_to_sync
from django.db import connection
from django.test import SimpleTestCase, TestCase, TransactionTestCase
from django.utils import timezone
from rest_framework.test import APIClient

from chat.models import ChatMessage, ChatSession
from chat.services.citations import (
    Citation,
    DocumentRef,
    Excerpt,
    format_context,
    lookup_documents,
    number_excerpts,
    page_span,
    resolve_citations,
    strip_citation_markers,
)
from chat.services.rag_chain import RagChatBot
from chat.services.structured_retrieval import MatchedDocument, StructuredContext
from chat.views import _build_history
from core.document import Chunk
from core.llm import RESTART, FakeLLMClient
from core.pgvector_store import PgVectorStore
from core.test_pgvector_store import (
    FailingQueryEmbeddingService,
    HashEmbeddingService,
    _quoted,
    _test_database_url,
)
from core.vector_store import ProductionVectorAdapter
from documents.models import Document
from documents.tests.factories import create_document
from users.models import User

from .helpers import drain
from .test_orchestrator import FakeVectorAdapter

URL_A = "https://nbe.gov.et/files/capital.pdf"
URL_B = "https://nbe.gov.et/files/lending.pdf"
URL_C = "https://nbe.gov.et/files/forex.pdf"


def _chunk(url, text="text", **metadata):
    return Chunk(page_content=text, metadata={"source_url": url, **metadata})


def _excerpt(number, url, page=None, page_end=None, title=None, document_id=None):
    return Excerpt(
        number=number,
        title=title or f"Doc {number}",
        source_url=url,
        document_id=document_id,
        page=page,
        page_end=page_end,
        texts=("text",),
    )


class PageSpanTests(SimpleTestCase):
    def test_absent_page_is_unknown(self):
        self.assertEqual(page_span({}), (None, None))

    def test_page_and_later_page_end(self):
        self.assertEqual(page_span({"page": 4, "page_end": 5}), (4, 5))

    def test_page_end_equal_or_earlier_is_dropped(self):
        self.assertEqual(page_span({"page": 4, "page_end": 4}), (4, None))
        self.assertEqual(page_span({"page": 4, "page_end": 2}), (4, None))

    def test_invalid_pages_are_unknown(self):
        for bad in (0, -1, True, "four", None, 3.5):
            with self.subTest(page=bad):
                self.assertEqual(page_span({"page": bad}), (None, None))

    def test_numeric_string_page_is_accepted(self):
        self.assertEqual(page_span({"page": "7"}), (7, None))


class NumberExcerptsTests(SimpleTestCase):
    def test_numbers_text_chunks_in_retrieval_order_and_skips_empty(self):
        excerpts = number_excerpts(
            [_chunk(URL_A, "a"), _chunk(URL_B, "   "), _chunk(URL_C, "c")], {}
        )

        self.assertEqual([e.number for e in excerpts], [1, 2])
        self.assertEqual([e.source_url for e in excerpts], [URL_A, URL_C])

    def test_chunks_at_the_same_place_share_one_number(self):
        excerpts = number_excerpts(
            [
                _chunk(URL_A, "first", page=4),
                _chunk(URL_B, "other"),
                _chunk(URL_A, "second", page=4),
                _chunk(URL_A, "elsewhere", page=9),
            ],
            {},
        )

        self.assertEqual(
            [(e.number, e.source_url, e.page) for e in excerpts],
            [(1, URL_A, 4), (2, URL_B, None), (3, URL_A, 9)],
        )
        self.assertEqual(excerpts[0].texts, ("first", "second"))

    def test_title_and_id_come_from_the_document_row(self):
        excerpts = number_excerpts(
            [
                _chunk(URL_A, source_title="Stale chunk title"),
                _chunk(URL_B, source_title="Metadata title"),
                _chunk(URL_C, source_file="forex.pdf"),
            ],
            {URL_A: DocumentRef(id=7, title="Capital Directive")},
        )

        self.assertEqual(
            [(e.title, e.document_id) for e in excerpts],
            [
                ("Capital Directive", 7),
                ("Metadata title", None),
                ("forex.pdf", None),
            ],
        )

    def test_format_context_heads_each_excerpt_with_number_title_and_page(self):
        excerpts = [
            _excerpt(1, URL_A, page=4, title="Capital Directive"),
            _excerpt(2, URL_B, page=2, page_end=3, title="Lending Directive"),
            _excerpt(3, URL_C, title="Forex Directive"),
        ]

        context = format_context(excerpts)

        self.assertEqual(
            context,
            "[1] Capital Directive (page 4)\ntext\n\n"
            "[2] Lending Directive (pages 2-3)\ntext\n\n"
            "[3] Forex Directive\ntext",
        )
        self.assertIn(
            f"Source: {URL_B}", format_context(excerpts, include_source_url=True)
        )
        self.assertEqual(format_context([]), "")


class LawStatusInContextTests(TestCase):
    def test_the_model_reads_which_laws_are_no_longer_in_force(self):
        def law(url, title, **fields):
            return create_document(
                filename="law.pdf",
                title=title,
                source_url=url,
                category="Directives",
                **fields,
            )

        law(URL_A, "SBB/84/2022 Reserve Requirement", reference="SBB/84/2022")
        law(
            URL_B,
            "SBB/97/2025 Reserve Requirement",
            reference="SBB/97/2025",
            repeals=["SBB/84/2022"],
        )
        chunks = [_chunk(URL_A, "7%", page=2), _chunk(URL_B, "10%", page=3)]
        context = format_context(
            number_excerpts(chunks, lookup_documents([URL_A, URL_B]))
        )
        self.assertEqual(
            context,
            "[1] SBB/84/2022 Reserve Requirement (page 2)\n"
            "No longer in force: replaced by SBB/97/2025 Reserve Requirement.\n"
            "7%\n\n"
            "[2] SBB/97/2025 Reserve Requirement (page 3)\n"
            "10%",
        )


class ResolveCitationsTests(SimpleTestCase):
    def setUp(self):
        self.excerpts = [
            _excerpt(1, URL_A, page=4, title="Capital Directive", document_id=11),
            _excerpt(2, URL_B, title="Lending Directive"),
            _excerpt(3, URL_C, page=2, page_end=3, title="Forex Directive"),
        ]

    def resolve(self, text):
        return resolve_citations(text, self.excerpts)

    def test_renumbers_densely_in_order_of_first_appearance(self):
        text, citations = self.resolve("Forex first [3]. Then capital [1].")

        self.assertEqual(text, "Forex first [1]. Then capital [2].")
        self.assertEqual(
            citations,
            (
                Citation(
                    n=1,
                    document_id=None,
                    title="Forex Directive",
                    source_url=URL_C,
                    page=2,
                    page_end=3,
                ),
                Citation(
                    n=2,
                    document_id=11,
                    title="Capital Directive",
                    source_url=URL_A,
                    page=4,
                    page_end=None,
                ),
            ),
        )

    def test_page_is_null_when_the_chunk_has_none(self):
        _, citations = self.resolve("Lending [2].")

        self.assertEqual(citations[0].as_dict()["page"], None)
        self.assertEqual(
            set(citations[0].as_dict()),
            {"n", "document_id", "title", "source_url", "page", "page_end"},
        )

    def test_hallucinated_marker_is_dropped_from_text_and_list(self):
        text, citations = self.resolve("Capital [1]. Invented [9]. Zero [0] too.")

        self.assertEqual(text, "Capital [1]. Invented. Zero too.")
        self.assertEqual([c.n for c in citations], [1])
        self.assertNotIn("[9]", text)

    def test_repeated_marker_reuses_its_number(self):
        text, citations = self.resolve("A [2]. B [1]. Again [2].")

        self.assertEqual(text, "A [1]. B [2]. Again [1].")
        self.assertEqual([c.source_url for c in citations], [URL_B, URL_A])

    def test_adjacent_markers_stay_separate_and_sorted(self):
        text, citations = self.resolve("Both apply [3][1].")

        self.assertEqual(text, "Both apply [1][2].")
        self.assertEqual([c.source_url for c in citations], [URL_C, URL_A])

    def test_marker_variants_normalise_to_adjacent_brackets(self):
        cases = {
            "x [1] [2].": "x [1][2].",
            "x [1, 2].": "x [1][2].",
            "x [1-3].": "x [1][2][3].",
            "x [1][1].": "x [1].",
            "x [1][9].": "x [1].",
            # The production model's own style, whatever the prompt asks for.
            "x【1】.": "x[1].",
            "x 【1】【2†L5-L8】.": "x [1][2].",
            "x 【2】 [2].": "x [1].",
            "x 【9】.": "x.",
            "x 【source】.": "x 【source】.",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(self.resolve(raw)[0], expected)

    def test_brackets_that_are_not_citations_are_left_alone(self):
        text = (
            "Index `rates[1]` in code, a link [2](https://x.test), "
            "the year [2024], a note [sic] and a footnote [^1].\n"
            "```python\nvalues[3] = 1\n```\n"
            "After the fence [3]."
        )

        resolved, citations = self.resolve(text)

        self.assertEqual(
            resolved,
            "Index `rates[1]` in code, a link [2](https://x.test), "
            "the year [2024], a note [sic] and a footnote [^1].\n"
            "```python\nvalues[3] = 1\n```\n"
            "After the fence [1].",
        )
        self.assertEqual([c.source_url for c in citations], [URL_C])

    def test_unclosed_fence_runs_to_the_end(self):
        resolved, citations = self.resolve("Intro [1].\n```\ncode [2]\n")

        self.assertEqual(resolved, "Intro [1].\n```\ncode [2]\n")
        self.assertEqual(len(citations), 1)

    def test_unmatched_backtick_is_literal_so_markers_after_it_resolve(self):
        resolved, _ = self.resolve("A stray ` tick then [3].")

        self.assertEqual(resolved, "A stray ` tick then [1].")

    def test_no_excerpts_drops_every_marker(self):
        resolved, citations = resolve_citations("Rates rose [1][2].", [])

        self.assertEqual(resolved, "Rates rose.")
        self.assertEqual(citations, ())

    def test_strip_markers_keeps_code_and_links(self):
        self.assertEqual(
            strip_citation_markers("Rose [1]. `a[2]` and [3](https://x.test)."),
            "Rose. `a[2]` and [3](https://x.test).",
        )


class HistoryReplayTests(TransactionTestCase):
    def test_model_reads_stored_answers_without_markers_and_with_their_documents(self):
        listed = create_document(title="Lending Directive", source_url=URL_B)
        history = async_to_sync(_build_history)(
            [
                ChatMessage(role=ChatMessage.Role.HUMAN, content="What is [1]?"),
                ChatMessage(role=ChatMessage.Role.AI, content="Rates rose [1][2]."),
                ChatMessage(
                    role=ChatMessage.Role.AI,
                    content="The newest:",
                    answer_document_ids=[listed.id, 987654321],
                ),
            ]
        )

        self.assertEqual(
            [m.content for m in history],
            ["What is [1]?", "Rates rose.", "The newest:\n- Lending Directive"],
        )


class RecordingLLM(FakeLLMClient):
    """Fake LLM that also records the messages each stream was given."""

    def __init__(self, responses):
        super().__init__(responses=responses)
        self.prompts: list[str] = []

    async def astream(self, messages):
        self.prompts.append(json.dumps(messages))
        async for token in super().astream(messages):
            yield token


QUESTION = "What are the minimum capital requirements?"


class PipelineCitationTests(TransactionTestCase):
    def setUp(self):
        self.capital = create_document(
            filename="capital.pdf", title="Capital Directive", source_url=URL_A
        )
        self.lending = create_document(
            filename="lending.pdf", title="Lending Directive", source_url=URL_B
        )

    def _run(self, reply, docs, **kwargs):
        llm = RecordingLLM([reply])
        bot = RagChatBot(FakeVectorAdapter(docs), llm)
        events = list(drain(bot.stream_answer(QUESTION, history=[], **kwargs)))
        return llm, events

    def test_prompt_numbers_excerpts_and_done_event_maps_markers(self):
        docs = [
            _chunk(URL_A, "Banks hold 10% capital.", page=4),
            _chunk(URL_B, "Loans are limited."),
        ]
        llm, events = self._run("Lending is capped [2]. Capital is 10% [1][7].", docs)

        prompt = llm.prompts[0]
        self.assertIn("[1] Capital Directive (page 4)", prompt)
        self.assertIn("[2] Lending Directive", prompt)

        streamed = "".join(e["token"] for e in events if "token" in e)
        self.assertIn("[7]", streamed)  # tokens stream raw

        done = events[-1]
        result = done["result"]
        self.assertEqual(result.answer, "Lending is capped [1]. Capital is 10% [2].")
        self.assertEqual(
            done["citations"],
            [
                {
                    "n": 1,
                    "document_id": self.lending.id,
                    "title": "Lending Directive",
                    "source_url": URL_B,
                    "page": None,
                    "page_end": None,
                },
                {
                    "n": 2,
                    "document_id": self.capital.id,
                    "title": "Capital Directive",
                    "source_url": URL_A,
                    "page": 4,
                    "page_end": None,
                },
            ],
        )
        self.assertEqual([c.as_dict() for c in result.citations], done["citations"])
        self.assertEqual(result.source_urls, [URL_B, URL_A])
        self.assertEqual(
            [d["title"] for d in done["documents"]],
            ["Lending Directive", "Capital Directive"],
        )

    def test_the_documents_under_an_answer_are_listed_once_and_cited_ones_first(self):
        structured = StructuredContext(
            total_count=2,
            matched_documents=tuple(
                MatchedDocument(d.id, d.title, d.category, "", d.source_url)
                for d in (self.capital, create_document(title="Only matched"))
            ),
        )
        matched = [d.id for d in structured.matched_documents]
        cites = [
            Citation(n, d.id, d.title, d.source_url, n, None)
            for n, d in enumerate((self.lending, self.capital, self.lending), 1)
        ]
        shown = async_to_sync(RagChatBot._shown_documents)
        for citations, picked, expected in (
            ([], [], matched),
            ([], matched[1:], matched[1:]),
            (cites, [], [self.lending.id, self.capital.id]),
            (cites, matched, [self.lending.id, *matched]),
        ):
            with self.subTest(citations=len(citations), picked=picked):
                cards = shown(structured, tuple(citations), tuple(picked))
                self.assertEqual([card["id"] for card in cards], expected)
        self.assertEqual(shown(None), [])

    def _amend_the_capital_directive(self):
        """Two amendments the search does not find; the first was itself replaced."""
        Document.objects.filter(pk=self.capital.pk).update(reference="SBB/1/2020")
        for number, year, fields in (
            (2, 2021, {"amends": ["SBB/1/2020"]}),
            (3, 2022, {"amends": ["SBB/1/2020"], "repeals": ["SBB/2/2021"]}),
        ):
            create_document(
                filename=f"{number}.pdf",
                title=f"Amendment {number}",
                source_url=f"https://nbe.gov.et/{number}.pdf",
                reference=f"SBB/{number}/{year}",
                embedded=True,
                **fields,
            )
        return [
            _chunk(URL_A, "Capital is 10%."),
            _chunk("https://nbe.gov.et/2.pdf", "Capital is 11%."),
            _chunk("https://nbe.gov.et/3.pdf", "Capital is 12%."),
        ]

    def _ask_with_first_search_finding_only(self, url, docs, **kwargs):
        store = FakeVectorAdapter(docs)
        search = store.asearch

        async def first_search_is_narrow(query, *, source_urls=None, **options):
            return await search(query, source_urls=source_urls or [url], **options)

        store.asearch = first_search_is_narrow
        llm = RecordingLLM(["Capital is 12% [2]."])
        bot = RagChatBot(store, llm)
        events = list(drain(bot.stream_answer(QUESTION, history=[], **kwargs)))
        return llm.prompts[0], events[-1]["citations"]

    def test_the_amendment_in_force_comes_along_with_the_law_it_changes(self):
        docs = self._amend_the_capital_directive()
        prompt, citations = self._ask_with_first_search_finding_only(URL_A, docs)

        self.assertIn("Capital is 12%.", prompt)
        self.assertNotIn("Capital is 11%.", prompt)
        self.assertEqual([c["title"] for c in citations], ["Amendment 3"])

    def test_the_extra_passages_come_from_documents_not_found_yet(self):
        docs = self._amend_the_capital_directive()
        # Lending was replaced by Capital, and Amendment 3 is published twice.
        Document.objects.filter(pk=self.lending.pk).update(reference="SBB/9/2019")
        Document.objects.filter(pk=self.capital.pk).update(
            repeals=["SBB/9/2019"], embedded=True
        )
        again = Document.objects.get(title="Amendment 3")
        create_document(
            filename="3-1.pdf",
            title="Amendment 3",
            source_url="https://nbe.gov.et/3-1.pdf",
            reference=again.reference,
            amends=again.amends,
            embedded=True,
        )
        store = FakeVectorAdapter([docs[0], _chunk(URL_B, "Old loans."), docs[2]])
        bot = RagChatBot(store, RecordingLLM(["12% [3]."]))
        found = [_chunk(URL_A, "Capital is 10%."), _chunk(URL_B, "Old loans.")]
        async_to_sync(bot._from_later_laws)(QUESTION, found)

        [call] = store.calls
        self.assertEqual(call["source_urls"], ["https://nbe.gov.et/3-1.pdf"])

    def test_a_question_about_one_document_stays_with_that_document(self):
        docs = self._amend_the_capital_directive()
        prompt, _ = self._ask_with_first_search_finding_only(
            URL_A, docs, explicit_document_ids=(self.capital.id,)
        )
        self.assertIn("Capital is 10%.", prompt)
        self.assertIn("Amended by Amendment 3.", prompt)
        self.assertNotIn("Capital is 12%.", prompt)

    def test_scoped_question_cites_only_the_excerpts_given_to_the_model(self):
        docs = [_chunk(URL_B, "Loans are limited."), _chunk(URL_A, "Capital rules.")]

        llm, events = self._run(
            "Capital rules apply [1]. Loans too [2].",
            docs,
            explicit_document_ids=(self.capital.id,),
        )

        self.assertNotIn("Lending Directive (", llm.prompts[0])
        done = events[-1]
        self.assertEqual(done["result"].answer, "Capital rules apply [1]. Loans too.")
        self.assertEqual(
            [(c["n"], c["source_url"]) for c in done["citations"]], [(1, URL_A)]
        )

    def test_an_answer_that_starts_over_forgets_its_first_words(self):
        class BreaksOffOnce(RecordingLLM):
            async def astream(self, messages):
                yield "Capital is 9"
                yield RESTART
                async for token in super().astream(messages):
                    yield token

        docs = [_chunk(URL_A, "Banks hold 10% capital.", page=4)]
        bot = RagChatBot(FakeVectorAdapter(docs), BreaksOffOnce(["It is 10% [1]."]))
        events = list(drain(bot.stream_answer(QUESTION, history=[])))

        self.assertEqual(events[:2], [{"token": "Capital is 9"}, {"restart": True}])
        self.assertEqual(events[-1]["result"].answer, "It is 10% [1].")

    def test_structured_answer_has_no_citations(self):
        llm = RecordingLLM(["never used"])
        bot = RagChatBot(FakeVectorAdapter([]), llm)

        events = list(drain(bot.stream_answer("How many directives?", history=[])))

        done = events[-1]
        self.assertTrue(done["result"].came_from_structured_facts)
        self.assertEqual(done["citations"], [])
        self.assertEqual(done["result"].citations, ())


def _sse_events(response) -> list[dict]:
    async def _collect():
        return b"".join([chunk async for chunk in response.streaming_content])

    body = async_to_sync(_collect)().decode()
    return [
        json.loads(block[len("data: ") :])
        for block in body.split("\n\n")
        if block.startswith("data: ")
    ]


class EndpointCitationTests(TransactionTestCase):
    def setUp(self):
        self.user = User.objects.create(email="cite@example.com", public_id=uuid4())
        self.session = ChatSession.objects.create(user=self.user, name="Citations")
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.capital = create_document(
            filename="capital.pdf", title="Capital Directive", source_url=URL_A
        )

    def test_done_event_carries_corrected_text_and_persisted_citations(self):
        bot = RagChatBot(
            FakeVectorAdapter([_chunk(URL_A, "Banks hold 10% capital.", page=3)]),
            FakeLLMClient(["Capital is 10% [1][4]."]),
        )
        with patch("chat.views.RagChatBot.create", new=AsyncMock(return_value=bot)):
            response = self.client.post(
                f"/api/sessions/{self.session.id}/messages/ask/",
                {"content": QUESTION},
                format="json",
            )
            events = _sse_events(response)

        done = events[-1]
        expected = [
            {
                "n": 1,
                "document_id": self.capital.id,
                "title": "Capital Directive",
                "source_url": URL_A,
                "page": 3,
                "page_end": None,
            }
        ]
        self.assertTrue(done["done"])
        self.assertEqual(done["content"], "Capital is 10% [1].")
        self.assertEqual(done["citations"], expected)
        self.assertEqual(done["source_urls"], [URL_A])
        self.assertTrue(any("[4]" in e.get("token", "") for e in events))

        stored = ChatMessage.objects.get(id=done["id"])
        self.assertEqual(stored.content, "Capital is 10% [1].")
        self.assertEqual(stored.citations, expected)

        detail = self.client.get(f"/api/sessions/{self.session.id}/").json()
        self.assertEqual(detail["messages"][-1]["citations"], expected)

    def test_message_stored_before_citations_reads_back_with_an_empty_list(self):
        # The previous release inserts without the column (release phase has
        # migrated, old dynos still serve); the DB default must fill it.
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO chat_chatmessage (session_id, role, content, "
                "source_urls, documents_context, answer_document_ids, created_at) "
                "VALUES (%s, 'ai', 'An old answer.', %s, '[]', '[]', %s)",
                [self.session.id, json.dumps([URL_A]), timezone.now()],
            )

        messages = self.client.get(f"/api/sessions/{self.session.id}/messages/").json()

        self.assertEqual(messages[0]["content"], "An old answer.")
        self.assertEqual(messages[0]["citations"], [])
        self.assertEqual(messages[0]["source_urls"], [URL_A])


class KeywordFallbackCitationTests(TransactionTestCase):
    """Query embedding fails -> keyword-only search; citations still resolve."""

    def setUp(self):
        self.db_url = _test_database_url()
        self.table = f"test_cite_{uuid4().hex[:8]}"
        self.conn = psycopg.connect(self.db_url, autocommit=True)
        with self.conn.cursor() as cur:
            cur.execute("CREATE EXTENSION IF NOT EXISTS vector")
        seeding = PgVectorStore(self.db_url, self.table, HashEmbeddingService())
        async_to_sync(seeding.ensure_table)()
        async_to_sync(seeding.aadd_documents)(
            [
                _chunk(
                    URL_A,
                    "Minimum capital requirements for commercial banks.",
                    page=6,
                    page_end=7,
                )
            ]
        )
        self.document = create_document(
            filename="capital.pdf", title="Capital Directive", source_url=URL_A
        )

    def tearDown(self):
        with self.conn.cursor() as cur:
            cur.execute(f"DROP TABLE IF EXISTS {_quoted(self.table)}")
        self.conn.close()

    def test_keyword_only_chunks_carry_pages_into_citations(self):
        store = PgVectorStore(
            self.db_url,
            self.table,
            FailingQueryEmbeddingService(RuntimeError("429 RESOURCE_EXHAUSTED")),
        )
        bot = RagChatBot(
            ProductionVectorAdapter(store),
            FakeLLMClient(["Banks need minimum capital [1]."]),
        )

        events = list(drain(bot.stream_answer(QUESTION, history=[])))

        self.assertEqual(
            events[-1]["citations"],
            [
                {
                    "n": 1,
                    "document_id": self.document.id,
                    "title": "Capital Directive",
                    "source_url": URL_A,
                    "page": 6,
                    "page_end": 7,
                }
            ],
        )
