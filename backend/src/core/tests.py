"""Tests for the vector-store adapters and provider container.

Injection convention (issue #92): fakes are constructed and passed at the
seam; adapter-kind selection tests use ``override_settings`` +
``reset_vector_provider()``. No test writes to ``os.environ``.
"""

from asgiref.sync import async_to_sync
from django.core.exceptions import ImproperlyConfigured
from django.test import TestCase, override_settings

from core.document import Chunk as LCDocument
from core.vector_store import (
    DummyVectorAdapter,
    ProductionVectorAdapter,
    VectorAdapter,
    get_vector_provider,
    metadata_source_filter,
    reset_vector_provider,
)


def _doc(text: str, source: str, source_url: str) -> LCDocument:
    return LCDocument(
        page_content=text,
        metadata={"source": source, "source_url": source_url},
    )


class RecordingStore:
    """Fake PgVectorStore recording asimilarity_search and delete kwargs."""

    def __init__(self, results: list[LCDocument] | None = None):
        self.results = results or []
        self.calls: list[dict] = []
        self.deleted: list[str] = []

    async def asimilarity_search(self, query, k=4, filter=None):
        self.calls.append({"query": query, "k": k, "filter": filter})
        return self.results

    async def adelete_by_source_url(self, source_url: str) -> None:
        self.deleted.append(source_url)


class DummyVectorAdapterTests(TestCase):
    def setUp(self):
        self.adapter = DummyVectorAdapter()

    def _seed(self):
        async_to_sync(self.adapter.aadd_documents)(
            [_doc("v1 chunk", "a.pdf", "https://x/a.pdf")]
        )

    def test_add_documents_is_idempotent_per_source(self):
        self._seed()
        async_to_sync(self.adapter.aadd_documents)(
            [_doc("v2 chunk", "a.pdf", "https://x/a.pdf")]
        )

        results = async_to_sync(self.adapter.asearch)("chunk")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].page_content, "v2 chunk")

    def test_delete_by_source_url_removes_only_that_document(self):
        async_to_sync(self.adapter.aadd_documents)(
            [_doc("keep me", "a.pdf", "https://x/a.pdf")]
        )
        async_to_sync(self.adapter.aadd_documents)(
            [_doc("drop me", "b.pdf", "https://x/b.pdf")]
        )

        async_to_sync(self.adapter.adelete_by_source_url)("https://x/b.pdf")

        self.assertEqual(len(async_to_sync(self.adapter.asearch)("keep")), 1)
        self.assertEqual(async_to_sync(self.adapter.asearch)("drop"), [])

    def test_empty_add_is_a_no_op(self):
        async_to_sync(self.adapter.aadd_documents)([])
        self.assertEqual(async_to_sync(self.adapter.asearch)("x"), [])


class ScopedSearchTests(TestCase):
    """The scoped-search seam: scope applies inside the search and fails
    closed — a scope matching nothing stays empty."""

    def setUp(self):
        self.dummy = DummyVectorAdapter()
        async_to_sync(self.dummy.aadd_documents)(
            [
                _doc("pinned chunk", "nbe", "https://x/pinned.pdf"),
                _doc("other chunk", "nbe", "https://x/other.pdf"),
            ]
        )

    def test_dummy_scope_returns_only_pinned_urls(self):
        results = async_to_sync(self.dummy.asearch)(
            "chunk", source_urls=["https://x/pinned.pdf"]
        )
        urls = [d.metadata["source_url"] for d in results]
        self.assertEqual(urls, ["https://x/pinned.pdf"])

    def test_dummy_scope_matching_nothing_is_empty(self):
        results = async_to_sync(self.dummy.asearch)(
            "chunk", source_urls=["https://x/missing.pdf"]
        )
        self.assertEqual(results, [])

    def test_dummy_empty_scope_is_not_an_unscoped_search(self):
        results = async_to_sync(self.dummy.asearch)("chunk", source_urls=[])
        self.assertEqual(results, [])

    def test_dummy_metadata_filter_via_source_slug(self):
        results = async_to_sync(self.dummy.asearch)(
            "chunk", metadata_filter=metadata_source_filter("nbe")
        )
        self.assertEqual(len(results), 2)

    def test_dummy_metadata_filter_excludes_other_sources(self):
        results = async_to_sync(self.dummy.asearch)(
            "chunk", metadata_filter=metadata_source_filter("esx")
        )
        self.assertEqual(results, [])

    def test_production_builds_in_filter_for_scoped_search(self):
        store = RecordingStore(results=[_doc("hit", "p.pdf", "https://x/p.pdf")])
        adapter = ProductionVectorAdapter(store)

        results = async_to_sync(adapter.asearch)(
            "query",
            k=3,
            source_urls=["https://x/a.pdf", "https://x/b.pdf"],
        )

        self.assertEqual(results, store.results)
        self.assertEqual(
            store.calls,
            [
                {
                    "query": "query",
                    "k": 3,
                    "filter": {
                        "source_url": {"$in": ["https://x/a.pdf", "https://x/b.pdf"]}
                    },
                }
            ],
        )

    def test_production_merges_metadata_filter_with_url_scope(self):
        store = RecordingStore()
        adapter = ProductionVectorAdapter(store)

        async_to_sync(adapter.asearch)(
            "query",
            source_urls=["https://x/a.pdf"],
            metadata_filter=metadata_source_filter("nbe"),
        )

        self.assertEqual(
            store.calls[0]["filter"],
            {
                "source_url": {"$in": ["https://x/a.pdf"]},
                "source": {"$eq": "nbe"},
            },
        )

    def test_production_unscoped_search_passes_no_filter(self):
        store = RecordingStore()
        adapter = ProductionVectorAdapter(store)

        async_to_sync(adapter.asearch)("query")

        self.assertIsNone(store.calls[0]["filter"])

    def test_production_empty_scope_skips_similarity_search(self):
        store = RecordingStore()
        adapter = ProductionVectorAdapter(store)

        results = async_to_sync(adapter.asearch)("query", source_urls=[])

        self.assertEqual(results, [])
        self.assertEqual(store.calls, [])


class ProviderSelectionTests(TestCase):
    """Adapter kind binds once from Django settings (issue #92).

    Selection tests use ``override_settings`` + ``reset_vector_provider()`` —
    zero environment mutation, no factory patching.
    """

    def setUp(self):
        reset_vector_provider()
        self.addCleanup(reset_vector_provider)

    def test_default_kind_is_production(self):
        self.assertEqual(get_vector_provider().kind, "production")

    def test_dummy_kind_serves_in_memory_adapter(self):
        with override_settings(VECTOR_ADAPTER="dummy"):
            reset_vector_provider()
            adapter = async_to_sync(get_vector_provider().adapter)()

        self.assertIsInstance(adapter, DummyVectorAdapter)

    def test_unknown_kind_fails_closed(self):
        with override_settings(VECTOR_ADAPTER="nonsense"):
            reset_vector_provider()
            with self.assertRaises(ImproperlyConfigured):
                async_to_sync(get_vector_provider().adapter)()

    def test_adapter_is_cached_per_provider(self):
        with override_settings(VECTOR_ADAPTER="dummy"):
            provider = get_vector_provider()
            first = async_to_sync(provider.adapter)()
            second = async_to_sync(provider.adapter)()

        self.assertIs(first, second)

    def test_reset_builds_new_provider_from_current_settings(self):
        before = get_vector_provider()
        with override_settings(VECTOR_ADAPTER="dummy"):
            reset_vector_provider()
            after = get_vector_provider()

        self.assertIsNot(before, after)
        self.assertEqual(after.kind, "dummy")


class PublicTableOpsTests(TestCase):
    def test_production_delete_delegates_to_store(self):
        store = RecordingStore()
        adapter = ProductionVectorAdapter(store)

        async_to_sync(adapter.adelete_by_source_url)("https://x/a.pdf")

        self.assertEqual(store.deleted, ["https://x/a.pdf"])


class VectorAdapterProtocolTests(TestCase):
    def test_both_adapters_satisfy_the_protocol(self):
        self.assertTrue(issubclass(DummyVectorAdapter, VectorAdapter))
        self.assertTrue(issubclass(ProductionVectorAdapter, VectorAdapter))
        for name in ("aadd_documents", "adelete_by_source_url", "asearch"):
            self.assertTrue(
                hasattr(DummyVectorAdapter, name)
                and hasattr(ProductionVectorAdapter, name),
                f"both adapters must implement {name}",
            )


class MetadataSourceFilterTests(TestCase):
    """D6: retrieval can be scoped to one institution's chunks."""

    def test_filter_by_source_slug(self):
        self.assertEqual(metadata_source_filter("nbe"), {"source": {"$eq": "nbe"}})

    def test_filter_by_source_and_doc_kind(self):
        self.assertEqual(
            metadata_source_filter("nbe", "html_page"),
            {"source": {"$eq": "nbe"}, "doc_kind": {"$eq": "html_page"}},
        )


class WorkerConfigTests(TestCase):
    """The gunicorn worker must not send lifespan protocol messages — Django's
    ASGI handler rejects them, which was pure boot-time noise in Sentry."""

    def test_worker_disables_lifespan(self):
        from config.uvicorn_worker import LifespanOffWorker

        self.assertEqual(LifespanOffWorker.CONFIG_KWARGS.get("lifespan"), "off")


class ChunkTests(TestCase):
    def test_chunk_init_and_properties(self):
        from core.document import Chunk

        c = Chunk(page_content="test content", metadata={"source": "nbe", "id": 123})
        self.assertEqual(c.page_content, "test content")
        self.assertEqual(c.content, "test content")
        self.assertEqual(c.metadata["source"], "nbe")

        c.content = "updated content"
        self.assertEqual(c.page_content, "updated content")

    def test_chunk_to_and_from_dict(self):
        from core.document import Chunk

        c = Chunk(page_content="text", metadata={"key": "val"})
        d = c.to_dict()
        self.assertEqual(d, {"page_content": "text", "metadata": {"key": "val"}})

        reconstructed = Chunk.from_dict(d)
        self.assertEqual(reconstructed.page_content, "text")
        self.assertEqual(reconstructed.metadata, {"key": "val"})

        alt = Chunk.from_dict({"content": "alt text", "metadata": {"a": 1}})
        self.assertEqual(alt.page_content, "alt text")


class PromptTemplateTests(TestCase):
    def test_prompt_template_basic_formatting(self):
        from core.prompts import PromptTemplate

        prompt = PromptTemplate.from_messages(
            [
                ("system", "You are an assistant named {name}."),
                ("human", "Question: {question}"),
            ]
        )
        msgs = prompt.format_messages(name="Birr AI", question="What is NBE?")
        self.assertEqual(len(msgs), 2)
        self.assertEqual(
            msgs[0],
            {"role": "system", "content": "You are an assistant named Birr AI."},
        )
        self.assertEqual(msgs[1], {"role": "user", "content": "Question: What is NBE?"})

    def test_prompt_template_with_history_placeholder(self):
        from core.prompts import (
            AIMessage,
            HumanMessage,
            MessagesPlaceholder,
            PromptTemplate,
        )

        prompt = PromptTemplate.from_messages(
            [
                ("system", "System instruction."),
                MessagesPlaceholder("chat_history"),
                ("human", "{question}"),
            ]
        )
        history = [
            HumanMessage(content="Hello"),
            AIMessage(content="Hi there"),
            {"role": "user", "content": "Follow up"},
        ]
        msgs = prompt.format_messages(chat_history=history, question="Final query")
        self.assertEqual(len(msgs), 5)
        self.assertEqual(msgs[0]["role"], "system")
        self.assertEqual(msgs[1], {"role": "user", "content": "Hello"})
        self.assertEqual(msgs[2], {"role": "assistant", "content": "Hi there"})
        self.assertEqual(msgs[3], {"role": "user", "content": "Follow up"})
        self.assertEqual(msgs[4], {"role": "user", "content": "Final query"})

    def test_format_prompt_string(self):
        from core.prompts import PromptTemplate

        prompt = PromptTemplate.from_messages(
            [
                ("system", "You are {role}."),
                ("human", "Help me with {topic}"),
            ]
        )
        text = prompt.format_prompt(role="Assistant", topic="Banking")
        self.assertIn("SYSTEM: You are Assistant.", text)
        self.assertIn("USER: Help me with Banking", text)


class PgVectorStoreSchemaTests(TestCase):
    """Verify that PgVectorStore queries use the production corpus_chunks schema."""

    def test_schema_column_names(self):
        from unittest.mock import AsyncMock, MagicMock

        from core.document import Chunk
        from core.embeddings import EMBEDDING_DIMENSIONS
        from core.pgvector_store import PgVectorStore

        unit = [1.0] + [0.0] * (EMBEDDING_DIMENSIONS - 1)
        mock_embedding = MagicMock()
        mock_embedding.aembed_documents = AsyncMock(return_value=[unit])
        mock_embedding.aembed_query = AsyncMock(return_value=unit)

        store = PgVectorStore(
            connection_url="postgresql://localhost/fake",
            table_name="corpus_chunks",
            embedding_service=mock_embedding,
        )

        mock_conn = MagicMock()
        mock_cur = MagicMock()
        mock_cur.execute = AsyncMock()
        mock_cur.executemany = AsyncMock()
        mock_cur.fetchone = AsyncMock(side_effect=[(None,), ("halfvec(1536)",), (1,)])
        mock_cur.fetchall = AsyncMock(return_value=[])
        mock_tx = MagicMock()
        mock_tx.__aenter__ = AsyncMock(return_value=None)
        mock_tx.__aexit__ = AsyncMock(return_value=False)
        mock_conn.transaction = MagicMock(return_value=mock_tx)
        mock_conn.cursor.return_value.__aenter__.return_value = mock_cur
        store._get_conn = AsyncMock(return_value=mock_conn)

        # 1. Test ensure_table creates uuid primary key, halfvec and FTS indexes
        async_to_sync(store.ensure_table)()
        executed = [call.args[0] for call in mock_cur.execute.await_args_list]
        self.assertTrue(
            any(
                "langchain_id uuid PRIMARY KEY DEFAULT gen_random_uuid()" in sql
                for sql in executed
            )
        )
        self.assertTrue(
            any("embedding halfvec(1536) NOT NULL" in sql for sql in executed)
        )
        self.assertTrue(any("USING hnsw (embedding" in sql for sql in executed))
        self.assertTrue(any("USING gin (content_tsv)" in sql for sql in executed))
        self.assertTrue(
            any("langchain_metadata ->> 'source_url'" in sql for sql in executed)
        )

        # 2. Test ensure_table does not swallow exceptions
        mock_cur.execute.side_effect = RuntimeError("DDL connection failed")
        with self.assertRaises(RuntimeError):
            async_to_sync(store.ensure_table)()
        mock_cur.execute.side_effect = None

        # 3. Test aadd_documents uses uuid ID, %s::uuid and executemany
        chunk = Chunk(page_content="sample", metadata={"source_url": "https://x/a.pdf"})
        async_to_sync(store.aadd_documents)([chunk])
        insert_sql = mock_cur.executemany.await_args.args[0]
        rows = mock_cur.executemany.await_args.args[1]
        self.assertIn("langchain_id", insert_sql)
        self.assertIn("%s::uuid", insert_sql)
        self.assertIn("%s::halfvec", insert_sql)
        self.assertIn("content", insert_sql)
        self.assertIn("langchain_metadata", insert_sql)
        self.assertNotIn("text text", insert_sql)
        self.assertEqual(len(rows), 1)

        # 4. Test adelete_by_source_url uses langchain_metadata->>'source_url'
        async_to_sync(store.adelete_by_source_url)("https://x/a.pdf")
        delete_sql = mock_cur.execute.await_args.args[0]
        self.assertIn("langchain_metadata->>'source_url'", delete_sql)

        # 5. Test asimilarity_search selects content, langchain_metadata
        mock_cur.fetchall = AsyncMock(
            return_value=[("chunk text", '{"source_url": "https://x/a.pdf"}')]
        )
        results = async_to_sync(store.asimilarity_search)(
            "sample",
            filter={"source": "nbe", "source_url": ["https://x/a.pdf"]},
        )
        search_sql = mock_cur.execute.await_args.args[0]
        self.assertIn("SELECT content, langchain_metadata", search_sql)
        self.assertIn("langchain_metadata->>'source'", search_sql)
        self.assertIn("MATERIALIZED", search_sql)
        self.assertIn("embedding <=> %s::halfvec", search_sql)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].page_content, "chunk text")


class LLMClientTests(TestCase):
    def test_gemini_client_defaults_to_gemini_model_not_groq(self):
        from django.conf import settings

        from core.llm import GeminiClient

        with self.settings(GROQ_MODEL="groq-llama-custom-model"):
            client = GeminiClient()
            self.assertNotEqual(client.model, settings.GROQ_MODEL)
            self.assertEqual(client.model, "gemini-2.5-flash")

    def test_gemini_client_maps_roles_and_system_instruction(self):
        from core.llm import GeminiClient

        client = GeminiClient(model="gemini-2.5-flash", temperature=0.7, max_tokens=500)
        messages = [
            {"role": "system", "content": "You are a banking assistant."},
            {"role": "user", "content": "What is NBE?"},
            {"role": "assistant", "content": "National Bank of Ethiopia."},
            {"role": "user", "content": "Tell me more."},
        ]
        contents, config = client._convert_messages_to_contents_and_config(messages)

        self.assertIsNotNone(config)
        self.assertEqual(config.system_instruction, "You are a banking assistant.")
        self.assertEqual(config.temperature, 0.7)
        # Not forwarded: Gemini's thinking tokens would eat the cap (#228).
        self.assertIsNone(config.max_output_tokens)

        self.assertEqual(len(contents), 3)
        self.assertEqual(contents[0].role, "user")
        self.assertEqual(contents[0].parts[0].text, "What is NBE?")
        self.assertEqual(contents[1].role, "model")
        self.assertEqual(contents[1].parts[0].text, "National Bank of Ethiopia.")
        self.assertEqual(contents[2].role, "user")
        self.assertEqual(contents[2].parts[0].text, "Tell me more.")

    def test_gemini_client_invoke_and_astream_interface(self):
        from unittest.mock import AsyncMock, MagicMock

        from core.llm import GeminiClient

        client = GeminiClient(model="gemini-2.5-flash")
        self.assertTrue(hasattr(client, "invoke"))
        self.assertTrue(hasattr(client, "ainvoke"))
        self.assertTrue(hasattr(client, "astream"))

        # Verify invoke returns AIMessage with content
        mock_response = MagicMock(text="Hello from Gemini")
        client._client.models.generate_content = MagicMock(return_value=mock_response)
        result = client.invoke("hi")
        self.assertEqual(result.content, "Hello from Gemini")

        # Verify async astream uses async client
        async def fake_stream():
            yield MagicMock(text="chunk1")
            yield MagicMock(text="chunk2")

        client._client.aio.models.generate_content_stream = AsyncMock(
            return_value=fake_stream()
        )

        async def collect_stream():
            return [token async for token in client.astream("hi")]

        tokens = async_to_sync(collect_stream)()
        self.assertEqual(tokens, ["chunk1", "chunk2"])


class GoogleGenAIEmbeddingsTests(TestCase):
    """Verify task_type contracts: RETRIEVAL_DOCUMENT for chunks,
    RETRIEVAL_QUERY for search.
    """

    UNIT_VECTOR = [1.0] + [0.0] * 1535

    def test_embed_documents_uses_retrieval_document_task_type(self):
        from unittest.mock import MagicMock

        from core.embeddings import GoogleGenAIEmbeddings

        service = GoogleGenAIEmbeddings(model="text-embedding-004", api_key="test-key")
        mock_response = MagicMock()
        mock_response.embeddings = [MagicMock(values=self.UNIT_VECTOR)]
        service._client.models.embed_content = MagicMock(return_value=mock_response)

        vectors = service.embed_documents(["document chunk text"])
        self.assertEqual(vectors, [self.UNIT_VECTOR])

        call_kwargs = service._client.models.embed_content.call_args[1]
        self.assertEqual(call_kwargs["config"].task_type, "RETRIEVAL_DOCUMENT")
        self.assertEqual(call_kwargs["contents"], ["document chunk text"])

    def test_aembed_documents_uses_retrieval_document_task_type(self):
        from unittest.mock import AsyncMock, MagicMock

        from core.embeddings import GoogleGenAIEmbeddings

        service = GoogleGenAIEmbeddings(model="text-embedding-004", api_key="test-key")
        mock_response = MagicMock()
        mock_response.embeddings = [MagicMock(values=self.UNIT_VECTOR)]
        service._client.aio.models.embed_content = AsyncMock(return_value=mock_response)

        vectors = async_to_sync(service.aembed_documents)(["async doc"])
        self.assertEqual(vectors, [self.UNIT_VECTOR])

        call_kwargs = service._client.aio.models.embed_content.call_args[1]
        self.assertEqual(call_kwargs["config"].task_type, "RETRIEVAL_DOCUMENT")

    def test_embed_query_uses_retrieval_query_task_type(self):
        from unittest.mock import MagicMock

        from core.embeddings import GoogleGenAIEmbeddings

        service = GoogleGenAIEmbeddings(model="text-embedding-004", api_key="test-key")
        mock_response = MagicMock()
        mock_response.embeddings = [MagicMock(values=self.UNIT_VECTOR)]
        service._client.models.embed_content = MagicMock(return_value=mock_response)

        vector = service.embed_query("search query")
        self.assertEqual(vector, self.UNIT_VECTOR)

        call_kwargs = service._client.models.embed_content.call_args[1]
        self.assertEqual(call_kwargs["config"].task_type, "RETRIEVAL_QUERY")
        self.assertEqual(call_kwargs["contents"], "search query")

    def test_aembed_query_uses_retrieval_query_task_type(self):
        from unittest.mock import AsyncMock, MagicMock

        from core.embeddings import GoogleGenAIEmbeddings

        service = GoogleGenAIEmbeddings(model="text-embedding-004", api_key="test-key")
        mock_response = MagicMock()
        mock_response.embeddings = [MagicMock(values=self.UNIT_VECTOR)]
        service._client.aio.models.embed_content = AsyncMock(return_value=mock_response)

        vector = async_to_sync(service.aembed_query)("async query")
        self.assertEqual(vector, self.UNIT_VECTOR)

        call_kwargs = service._client.aio.models.embed_content.call_args[1]
        self.assertEqual(call_kwargs["config"].task_type, "RETRIEVAL_QUERY")


class VectorStoreExtendedTests(TestCase):
    """Extended coverage for scoped search, metadata matching, and dummy adapter."""

    def setUp(self):
        self.dummy = DummyVectorAdapter()
        async_to_sync(self.dummy.aadd_documents)(
            [
                LCDocument(
                    page_content="Foreign exchange regulations for commercial banks.",
                    metadata={
                        "source": "nbe",
                        "source_url": "https://nbe.gov.et/fx.pdf",
                        "category": "Directives",
                        "year": 2024,
                    },
                ),
                LCDocument(
                    page_content=(
                        "Capital adequacy ratio requirements and calculations."
                    ),
                    metadata={
                        "source": "nbe",
                        "source_url": "https://nbe.gov.et/capital.pdf",
                        "category": "Directives",
                        "year": 2023,
                    },
                ),
                LCDocument(
                    page_content=(
                        "Listing rules for Ethiopian Securities Exchange equities."
                    ),
                    metadata={
                        "source": "esx",
                        "source_url": "https://esx.et/listing.pdf",
                        "category": "Rulebook",
                        "year": 2024,
                    },
                ),
            ]
        )

    def test_dummy_search_case_insensitivity_and_k_limit(self):
        # Search query matching "foreign exchange" in lowercase
        res = async_to_sync(self.dummy.asearch)("FOREIGN EXCHANGE", k=1)
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0].metadata["source_url"], "https://nbe.gov.et/fx.pdf")

    def test_dummy_search_with_source_url_scope_and_metadata_filter(self):
        # Filter by source: nbe, and restrict to capital.pdf
        res = async_to_sync(self.dummy.asearch)(
            "requirements",
            source_urls=[
                "https://nbe.gov.et/capital.pdf",
                "https://esx.et/listing.pdf",
            ],
            metadata_filter=metadata_source_filter("nbe"),
        )
        self.assertEqual(len(res), 1)
        self.assertEqual(
            res[0].metadata["source_url"], "https://nbe.gov.et/capital.pdf"
        )

    def test_dummy_metadata_matching_dictionary_equality(self):
        res = async_to_sync(self.dummy.asearch)(
            "regulations",
            metadata_filter={"category": "Directives", "year": 2024},
        )
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0].metadata["source_url"], "https://nbe.gov.et/fx.pdf")

    def test_dummy_metadata_matching_dollar_in(self):
        res = async_to_sync(self.dummy.asearch)(
            "rules",
            metadata_filter={"source": {"$in": ["esx", "other"]}},
        )
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0].metadata["source"], "esx")

    def test_dummy_delete_and_clear_operations(self):
        # Delete non-existent URL is safe
        async_to_sync(self.dummy.adelete_by_source_url)("https://nonexistent/doc.pdf")
        total_docs = sum(len(v) for v in self.dummy._store.values())
        self.assertEqual(total_docs, 3)

        # Delete existing URL removes it
        async_to_sync(self.dummy.adelete_by_source_url)("https://nbe.gov.et/fx.pdf")
        total_docs = sum(len(v) for v in self.dummy._store.values())
        self.assertEqual(total_docs, 2)
        urls = [
            d["metadata"].get("source_url")
            for docs in self.dummy._store.values()
            for d in docs
        ]
        self.assertNotIn("https://nbe.gov.et/fx.pdf", urls)

        # Clear wipes all
        self.dummy.clear()
        self.assertEqual(len(self.dummy._store), 0)
