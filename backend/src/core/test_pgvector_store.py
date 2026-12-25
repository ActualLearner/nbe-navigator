"""Real-database tests for the halfvec + HNSW + keyword vector store."""

from __future__ import annotations

import hashlib
import json
import math
from unittest.mock import AsyncMock, MagicMock, patch
from urllib.parse import quote
from uuid import uuid4

import psycopg
from asgiref.sync import async_to_sync
from django.db import connection
from django.test import SimpleTestCase, TestCase

from core.document import Chunk
from core.embeddings import EMBEDDING_DIMENSIONS
from core.pgvector_store import PgVectorStore, PruneResult, exact_terms
from core.vector_store import ProductionVectorAdapter, VectorProvider


def _test_database_url() -> str:
    config = connection.settings_dict
    user = quote(config.get("USER") or "", safe="")
    password = quote(config.get("PASSWORD") or "", safe="")
    host = config.get("HOST") or "localhost"
    port = config.get("PORT") or "5432"
    name = quote(config.get("NAME") or "", safe="")
    return f"postgresql://{user}:{password}@{host}:{port}/{name}"


def _quoted(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def _vector_literal(values: list[float]) -> str:
    return "[" + ",".join(str(value) for value in values) + "]"


def _hash_embedding(text: str) -> list[float]:
    vector = [0.0] * EMBEDDING_DIMENSIONS
    for word in text.lower().split():
        digest = hashlib.sha256(word.encode("utf-8")).digest()
        for offset in range(0, 16, 4):
            index = (
                int.from_bytes(digest[offset : offset + 4], "big")
                % EMBEDDING_DIMENSIONS
            )
            vector[index] += 1.0 if digest[16 + offset // 4] & 1 else -1.0
    norm = math.sqrt(sum(value * value for value in vector))
    if norm == 0:
        vector[0] = 1.0
        norm = 1.0
    return [value / norm for value in vector]


class HashEmbeddingService:
    """Deterministic unit-length embeddings hashed from lowercase words."""

    def embed(self, text: str) -> list[float]:
        return _hash_embedding(text)

    async def aembed_documents(self, texts: list[str]) -> list[list[float]]:
        return [_hash_embedding(text) for text in texts]

    async def aembed_query(self, text: str) -> list[float]:
        return _hash_embedding(text)


class MixedLengthEmbeddingService:
    """Returns one valid vector followed by an invalid one."""

    async def aembed_documents(self, texts: list[str]) -> list[list[float]]:
        valid = [1.0] + [0.0] * (EMBEDDING_DIMENSIONS - 1)
        invalid = [0.1] * (EMBEDDING_DIMENSIONS - 1)
        return [valid if index == 0 else invalid for index in range(len(texts))]

    async def aembed_query(self, text: str) -> list[float]:
        return [1.0] + [0.0] * (EMBEDDING_DIMENSIONS - 1)


class FailingQueryEmbeddingService(HashEmbeddingService):
    """Fails every query embedding, simulating provider quota exhaustion."""

    def __init__(self, error: Exception):
        self.error = error

    async def aembed_query(self, text: str) -> list[float]:
        raise self.error


def _doc(text: str, source: str, source_url: str, doc_kind: str) -> Chunk:
    return Chunk(
        page_content=text,
        metadata={
            "source": source,
            "source_url": source_url,
            "doc_kind": doc_kind,
        },
    )


class ExactTermTests(SimpleTestCase):
    def test_exact_terms_examples(self):
        cases = [
            ("SBB/89/2024", ["SBB/89/2024"]),
            ("FXD/01/2024.", ["FXD/01/2024"]),
            ("1159/2019", ["1159/2019"]),
            ("MFI-12", ["MFI-12"]),
            ("2024", []),
            ("10%", []),
            ("5", []),
            ("capital", []),
        ]
        for query, expected in cases:
            with self.subTest(query=query):
                self.assertEqual(exact_terms(query), expected)

    def test_exact_terms_dedupes_case_insensitively_and_caps_at_five(self):
        query = (
            "sbb/89/2024 SBB/89/2024 'MFI-12' (1159/2019), "
            "FXD/01/2024, ABC/1/2020, XYZ/2/2021"
        )
        self.assertEqual(
            exact_terms(query),
            ["sbb/89/2024", "MFI-12", "1159/2019", "FXD/01/2024", "ABC/1/2020"],
        )

    def test_exact_terms_in_question(self):
        self.assertEqual(
            exact_terms("What does Directive SBB/89/2024 require?"),
            ["SBB/89/2024"],
        )


class PgVectorStoreTestCase(TestCase):
    def setUp(self):
        self.url = _test_database_url()
        self.table = f"test_chunks_{uuid4().hex[:8]}"
        self.embedding = HashEmbeddingService()
        self.store = PgVectorStore(
            connection_url=self.url,
            table_name=self.table,
            embedding_service=self.embedding,
        )
        self.conn = psycopg.connect(self.url, autocommit=True)
        with self.conn.cursor() as cur:
            cur.execute("CREATE EXTENSION IF NOT EXISTS vector")

    def tearDown(self):
        with self.conn.cursor() as cur:
            cur.execute(f"DROP TABLE IF EXISTS {_quoted(self.table)}")
        self.conn.close()

    def _exec(self, sql: str, params: tuple | None = None) -> None:
        with self.conn.cursor() as cur:
            cur.execute(sql, params)

    def _query(self, sql: str, params: tuple | None = None) -> list[tuple]:
        with self.conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchall()

    def _query_one(self, sql: str, params: tuple | None = None):
        rows = self._query(sql, params)
        return rows[0] if rows else None

    def _quoted_table(self) -> str:
        return _quoted(self.table)

    def _indexes(self) -> list[tuple[str, str]]:
        return self._query(
            """
            SELECT indexname, indexdef
            FROM pg_indexes
            WHERE schemaname = current_schema()
              AND tablename = %s
            ORDER BY indexname
            """,
            (self.table,),
        )

    def _assert_expected_indexes(self):
        indexes = self._indexes()
        definitions = [definition.lower() for _, definition in indexes]
        self.assertFalse([d for d in definitions if "hnsw" in d])
        self.assertEqual(
            sum("using gin (content_tsv)" in definition for definition in definitions),
            1,
        )
        self.assertEqual(
            sum(
                "langchain_metadata ->> 'source_url'" in definition
                for definition in definitions
            ),
            1,
        )
        return indexes

    def _seed(self, docs: list[Chunk]) -> list[str]:
        return async_to_sync(self.store.aadd_documents)(docs)


class PgVectorStoreSchemaTests(PgVectorStoreTestCase):
    def test_ensure_table_creates_schema_and_indexes_idempotently(self):
        async_to_sync(self.store.ensure_table)()

        embedding_type, not_null = self._query_one(
            """
            SELECT format_type(atttypid, atttypmod), attnotnull
            FROM pg_attribute
            WHERE attrelid = to_regclass(%s)
              AND attname = 'embedding'
              AND attnum > 0
              AND NOT attisdropped
            """,
            (self._quoted_table(),),
        )
        self.assertEqual(embedding_type, "halfvec(1536)")
        self.assertTrue(not_null)
        self.assertEqual(
            self._query(
                """
                SELECT attname
                FROM pg_attribute
                WHERE attrelid = to_regclass(%s)
                  AND attname = 'content_tsv'
                  AND attnum > 0
                  AND NOT attisdropped
                """,
                (self._quoted_table(),),
            ),
            [("content_tsv",)],
        )
        indexes = self._assert_expected_indexes()

        async_to_sync(self.store.ensure_table)()
        self.assertEqual(self._indexes(), indexes)

    def test_ensure_table_upgrades_v1_vector_3072_in_place(self):
        self._exec(
            f"""
            CREATE TABLE {self._quoted_table()} (
                langchain_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
                content text NOT NULL,
                langchain_metadata jsonb NOT NULL DEFAULT '{{}}'::jsonb,
                embedding vector(3072) NOT NULL
            )
            """
        )
        rows = []
        for index, content in enumerate(["capital adequacy", "foreign exchange"]):
            vector = [0.0] * 3072
            vector[index] = 3.0
            vector[index + 1] = 4.0
            vector[2000 + index] = 100.0
            rows.append(
                (
                    content,
                    json.dumps({"source_url": f"https://x/{index}.pdf"}),
                    _vector_literal(vector),
                )
            )
        with self.conn.cursor() as cur:
            cur.executemany(
                f"""
                INSERT INTO {self._quoted_table()}
                    (content, langchain_metadata, embedding)
                VALUES (%s, %s, %s::vector)
                """,
                rows,
            )
        rows_before = self._query(
            f"SELECT langchain_id, content, langchain_metadata "
            f"FROM {self._quoted_table()} ORDER BY langchain_id"
        )

        async_to_sync(self.store.ensure_table)()

        self.assertEqual(
            self._query(
                f"SELECT langchain_id, content, langchain_metadata "
                f"FROM {self._quoted_table()} ORDER BY langchain_id"
            ),
            rows_before,
        )
        self.assertEqual(
            self._query_one(
                """
                SELECT format_type(atttypid, atttypmod)
                FROM pg_attribute
                WHERE attrelid = to_regclass(%s)
                  AND attname = 'embedding'
                  AND attnum > 0
                  AND NOT attisdropped
                """,
                (self._quoted_table(),),
            ),
            ("halfvec(1536)",),
        )
        for (norm,) in self._query(
            f"SELECT vector_norm(embedding::vector) FROM {self._quoted_table()}"
        ):
            self.assertAlmostEqual(norm, 1.0, delta=2e-3)

        stored = json.loads(
            self._query_one(
                f"SELECT embedding::text FROM {self._quoted_table()} "
                "WHERE content = 'capital adequacy'"
            )[0]
        )
        self.assertEqual(len(stored), EMBEDDING_DIMENSIONS)
        self.assertAlmostEqual(stored[0], 0.6, delta=2e-3)
        self.assertAlmostEqual(stored[1], 0.8, delta=2e-3)
        self.assertTrue(
            self._query_one(
                f"SELECT content_tsv @@ to_tsquery('english', 'capital') "
                f"FROM {self._quoted_table()} WHERE content = 'capital adequacy'"
            )[0]
        )
        self._assert_expected_indexes()

    def test_ensure_table_completes_newdb_shape_without_duplicating_indexes(self):
        self._exec(
            f"""
            CREATE TABLE {self._quoted_table()} (
                langchain_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
                content text NOT NULL,
                langchain_metadata jsonb NOT NULL DEFAULT '{{}}'::jsonb,
                embedding halfvec(1536) NOT NULL
            )
            """
        )
        self._exec(
            'CREATE INDEX "corpus_chunks_embedding_hnsw" '
            f"ON {self._quoted_table()} USING hnsw (embedding halfvec_cosine_ops) "
            "WITH (m = 16, ef_construction = 64)"
        )
        self._exec(
            'CREATE INDEX "corpus_chunks_source_url" '
            f"ON {self._quoted_table()} "
            "USING btree ((langchain_metadata ->> 'source_url'))"
        )

        async_to_sync(self.store.ensure_table)()

        self.assertEqual(
            self._query(
                """
                SELECT attname
                FROM pg_attribute
                WHERE attrelid = to_regclass(%s)
                  AND attname = 'content_tsv'
                  AND attnum > 0
                  AND NOT attisdropped
                """,
                (self._quoted_table(),),
            ),
            [("content_tsv",)],
        )
        self._assert_expected_indexes()
        names = {name for name, _ in self._indexes()}
        self.assertIn("corpus_chunks_source_url", names)

    def test_ensure_table_reuses_differently_named_equivalent_indexes(self):
        self._exec(
            f"""
            CREATE TABLE {self._quoted_table()} (
                langchain_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
                content text NOT NULL,
                langchain_metadata jsonb NOT NULL DEFAULT '{{}}'::jsonb,
                embedding halfvec(1536) NOT NULL,
                content_tsv tsvector GENERATED ALWAYS AS
                    (to_tsvector('english', content)) STORED
            )
            """
        )
        custom_hnsw = f"custom_{self.table}_hnsw"
        custom_gin = f"custom_{self.table}_gin"
        custom_url = f"custom_{self.table}_url"
        self._exec(
            f"CREATE INDEX {_quoted(custom_hnsw)} ON {self._quoted_table()} "
            "USING hnsw (embedding halfvec_cosine_ops)"
        )
        self._exec(
            f"CREATE INDEX {_quoted(custom_gin)} ON {self._quoted_table()} "
            "USING gin (content_tsv)"
        )
        self._exec(
            f"CREATE INDEX {_quoted(custom_url)} ON {self._quoted_table()} "
            "USING btree ((langchain_metadata ->> 'source_url'))"
        )

        async_to_sync(self.store.ensure_table)()

        self._assert_expected_indexes()
        names = {name for name, _ in self._indexes()}
        self.assertTrue({custom_gin, custom_url} <= names)

    def test_ensure_table_rejects_incompatible_halfvec_dimensions(self):
        self._exec(
            f"""
            CREATE TABLE {self._quoted_table()} (
                langchain_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
                content text NOT NULL,
                langchain_metadata jsonb NOT NULL DEFAULT '{{}}'::jsonb,
                embedding halfvec(768) NOT NULL
            )
            """
        )
        self._exec(
            f"INSERT INTO {self._quoted_table()} (content, embedding) "
            "VALUES (%s, %s::halfvec)",
            ("keep me", _vector_literal([1.0] + [0.0] * 767)),
        )

        with self.assertRaisesRegex(RuntimeError, "re-embedded"):
            async_to_sync(self.store.ensure_table)()

        self.assertEqual(
            self._query(f"SELECT content FROM {self._quoted_table()}"),
            [("keep me",)],
        )
        self.assertEqual(
            self._query_one(
                """
                SELECT format_type(atttypid, atttypmod)
                FROM pg_attribute
                WHERE attrelid = to_regclass(%s)
                  AND attname = 'embedding'
                  AND attnum > 0
                  AND NOT attisdropped
                """,
                (self._quoted_table(),),
            ),
            ("halfvec(768)",),
        )


class PgVectorStoreSearchTests(PgVectorStoreTestCase):
    def test_vector_search_returns_nearest_k_and_honours_filters(self):
        async_to_sync(self.store.ensure_table)()
        self._seed(
            [
                _doc(
                    "capital adequacy requirements for commercial banks",
                    "nbe",
                    "https://x/a.pdf",
                    "file",
                ),
                _doc(
                    "capital adequacy requirements for microfinance",
                    "nbe",
                    "https://x/b.pdf",
                    "html_page",
                ),
                _doc(
                    "foreign exchange licensing rules",
                    "esx",
                    "https://y/c.pdf",
                    "file",
                ),
            ]
        )
        query = "capital adequacy requirements for commercial banks"

        nearest = async_to_sync(self.store.asimilarity_search)(query, k=1)
        # The second one shares words with the question.
        self.assertEqual(
            [chunk.metadata["source_url"] for chunk in nearest],
            ["https://x/a.pdf", "https://x/b.pdf"],
        )

        filters = [
            ({"source_url": {"$in": ["https://x/b.pdf"]}}, ["https://x/b.pdf"]),
            ({"source_url": "https://y/c.pdf"}, ["https://y/c.pdf"]),
            ({"source": {"$eq": "esx"}}, ["https://y/c.pdf"]),
            ({"doc_kind": {"$eq": "html_page"}}, ["https://x/b.pdf"]),
            (
                {
                    "source_url": {"$in": ["https://x/a.pdf", "https://x/b.pdf"]},
                    "source": {"$eq": "nbe"},
                    "doc_kind": {"$eq": "file"},
                },
                ["https://x/a.pdf"],
            ),
        ]
        for filter_dict, expected_urls in filters:
            with self.subTest(filter=filter_dict):
                results = async_to_sync(self.store.asimilarity_search)(
                    query, k=5, filter=filter_dict
                )
                self.assertEqual(
                    [chunk.metadata["source_url"] for chunk in results],
                    expected_urls,
                )

    def test_a_passage_with_the_questions_words_joins_the_nearest(self):
        async_to_sync(self.store.ensure_table)()
        table = "monthly employment income " + " ".join(f"row{n}" for n in range(40))
        near = [f"tax {n}" for n in range(8)]
        self._seed(
            [
                _doc(text, "mor", f"https://x/{n}.pdf", "file")
                for n, text in enumerate([*near, table])
            ]
        )
        question = "tax on monthly employment income"
        with patch.object(
            self.embedding,
            "aembed_query",
            AsyncMock(return_value=self.embedding.embed("tax 1")),
        ):
            found = async_to_sync(self.store.asimilarity_search)(question, k=2)
        texts = [chunk.page_content for chunk in found]

        self.assertEqual(texts[0], "tax 1")
        self.assertIn(table, texts[2:])
        self.assertEqual(len(texts), len(set(texts)))

    def test_prune_deletes_what_it_is_asked_to(self):
        async_to_sync(self.store.ensure_table)()
        mixed, figures = "https://x/report.pdf", "https://x/table.pdf"
        self._seed(
            [
                _doc("the rate of tax", "nbe", mixed, "file"),
                _doc("24.6 22.3", "nbe", mixed, "file"),
                _doc("33.5 27.3", "nbe", figures, "file"),
            ]
        )
        prune = async_to_sync(self.store.aprune)
        expected = PruneResult(refused=2, kept=1, emptied=[figures])

        self.assertEqual(prune(lambda text: "tax" in text, delete=False), expected)
        count = f"SELECT count(*) FROM {self._quoted_table()}"
        self.assertEqual(self._query_one(count), (3,))
        self.assertEqual(prune(lambda text: "tax" in text, delete=True), expected)
        self.assertEqual(self._query_one(count), (1,))

    def test_hybrid_recovers_identifier_chunk_farthest_by_vector(self):
        async_to_sync(self.store.ensure_table)()
        distractors = [
            _doc(
                " ".join(
                    ["what", "does", "directive", "require"]
                    + [f"filler{index}_{item}" for item in range(index)]
                ),
                "nbe",
                f"https://x/{index}.pdf",
                "file",
            )
            for index in range(29)
        ]
        special = _doc(
            "Directive SBB/89/2024 "
            + " ".join(f"unrelated{index}" for index in range(20)),
            "nbe",
            "https://x/special.pdf",
            "file",
        )
        self._seed([*distractors, special])

        query = "What does SBB/89/2024 require?"
        self.assertEqual(exact_terms(query), ["SBB/89/2024"])
        query_vector = self.embedding.embed(query)
        farthest = self._query_one(
            f"SELECT content FROM {self._quoted_table()} "
            "ORDER BY embedding <=> %s::halfvec DESC LIMIT 1",
            (_vector_literal(query_vector),),
        )
        self.assertIn("SBB/89/2024", farthest[0])

        results = async_to_sync(self.store.asimilarity_search)(query, k=5)
        self.assertEqual(len(results), 5)
        self.assertIn("SBB/89/2024", results[0].page_content)
        self.assertEqual(
            async_to_sync(self.store.asimilarity_search)(
                query, k=5, filter={"source": {"$eq": "esx"}}
            ),
            [],
        )
        filtered = async_to_sync(self.store.asimilarity_search)(
            query,
            k=5,
            filter={
                "source": {"$eq": "nbe"},
                "source_url": {"$in": ["https://x/special.pdf"]},
            },
        )
        self.assertEqual(len(filtered), 1)
        self.assertIn("SBB/89/2024", filtered[0].page_content)

        plain_query = "what does a directive require"
        self.assertEqual(exact_terms(plain_query), [])
        expected = self._expected_vector_order(plain_query, k=5)
        actual = async_to_sync(self.store.asimilarity_search)(plain_query, k=5)
        self.assertEqual([chunk.page_content for chunk in actual][:5], expected)

    def _expected_vector_order(self, query: str, k: int) -> list[str]:
        query_vector = json.loads(
            self._query_one(
                "SELECT (%s::halfvec)::text;",
                (_vector_literal(self.embedding.embed(query)),),
            )[0]
        )
        query_norm = math.sqrt(sum(value * value for value in query_vector))
        scored = []
        for content, embedding_text in self._query(
            f"SELECT content, embedding::text FROM {self._quoted_table()}"
        ):
            vector = json.loads(embedding_text)
            vector_norm = math.sqrt(sum(value * value for value in vector))
            similarity = sum(
                left * right for left, right in zip(query_vector, vector, strict=True)
            ) / (query_norm * vector_norm)
            scored.append((similarity, content))
        scored.sort(key=lambda item: item[0], reverse=True)
        return [content for _, content in scored[:k]]

    def test_selective_filter_returns_all_matching_chunks(self):
        async_to_sync(self.store.ensure_table)()
        target_url = "https://x/target.pdf"
        docs = [
            _doc(
                f"shared topic number {index} common filler",
                "nbe",
                f"https://x/doc-{index % 99}.pdf",
                "file",
            )
            for index in range(298)
        ]
        docs.extend(
            [
                _doc("zebra quarterly liquidity", "nbe", target_url, "file"),
                _doc("cobalt horizontal reserve", "nbe", target_url, "file"),
            ]
        )
        self.assertEqual(len(docs), 300)
        self._seed(docs)

        results = async_to_sync(self.store.asimilarity_search)(
            "shared topic number common filler",
            k=5,
            filter={"source_url": {"$in": [target_url]}},
        )

        self.assertEqual(len(results), 2)
        self.assertEqual(
            {chunk.metadata["source_url"] for chunk in results}, {target_url}
        )
        self.assertEqual(
            {chunk.page_content for chunk in results},
            {"zebra quarterly liquidity", "cobalt horizontal reserve"},
        )

    def test_delete_by_source_url_removes_only_that_document(self):
        async_to_sync(self.store.ensure_table)()
        self._seed(
            [
                _doc("keep this document", "nbe", "https://x/keep.pdf", "file"),
                _doc("drop this document", "nbe", "https://x/drop.pdf", "file"),
            ]
        )

        async_to_sync(self.store.adelete_by_source_url)("https://x/drop.pdf")

        self.assertEqual(
            self._query(
                f"SELECT langchain_metadata->>'source_url' FROM {self._quoted_table()}"
            ),
            [("https://x/keep.pdf",)],
        )

    def test_delete_by_source_url_keeps_the_new_chunks(self):
        async_to_sync(self.store.ensure_table)()
        url = "https://x/a.pdf"
        self._seed([_doc("old text", "nbe", url, "file")])
        new = self._seed([_doc("new text", "nbe", url, "file")])

        async_to_sync(self.store.adelete_by_source_url)(url, keep=new)

        rows = self._query(f"SELECT content FROM {self._quoted_table()}")
        self.assertEqual(rows, [("new text",)])

    def test_chunks_move_to_a_new_address(self):
        async_to_sync(self.store.ensure_table)()
        old, new = "https://x/a.pdf", "https://x/a-1.pdf"
        self._seed([_doc("text", "nbe", old, "file")])

        async_to_sync(self.store.amove_source_url)(old, new)

        rows = self._query(f"SELECT langchain_metadata FROM {self._quoted_table()}")
        self.assertEqual(
            rows, [({"source": "nbe", "source_url": new, "doc_kind": "file"},)]
        )

    def test_neighbours_share_a_vector_and_are_found_together(self):
        async_to_sync(self.store.ensure_table)()
        url = "https://x/vat.pdf"
        texts = ["registration", "threshold", "refund", "penalty", "appeal"]
        async_to_sync(self.store.aadd_documents)(
            [_doc(text, "mor", url, "file") for text in texts], per_vector=2
        )

        self.assertEqual(
            self._query_one(
                f"SELECT count(DISTINCT embedding::text) FROM {self._quoted_table()}"
            ),
            (3,),
        )
        # Both chunks of the best vector, although only one was asked for.
        found = async_to_sync(self.store.asimilarity_search)("threshold", k=1)
        self.assertEqual(
            {chunk.page_content for chunk in found}, {"registration", "threshold"}
        )

    def test_add_documents_rejects_wrong_length_before_writing(self):
        async_to_sync(self.store.ensure_table)()
        store = PgVectorStore(
            connection_url=self.url,
            table_name=self.table,
            embedding_service=MixedLengthEmbeddingService(),
        )
        docs = [
            _doc("first valid", "nbe", "https://x/a.pdf", "file"),
            _doc("second invalid", "nbe", "https://x/b.pdf", "file"),
        ]

        with self.assertRaisesRegex(RuntimeError, "dimensions"):
            async_to_sync(store.aadd_documents)(docs)

        self.assertEqual(
            self._query(f"SELECT count(*) FROM {self._quoted_table()}"),
            [(0,)],
        )


class PgVectorStoreKeywordFallbackTests(PgVectorStoreTestCase):
    def _failing_store(self) -> PgVectorStore:
        return PgVectorStore(
            connection_url=self.url,
            table_name=self.table,
            embedding_service=FailingQueryEmbeddingService(
                RuntimeError("429 RESOURCE_EXHAUSTED")
            ),
        )

    def test_embedding_failure_falls_back_to_keyword_ranking(self):
        async_to_sync(self.store.ensure_table)()
        self._seed(
            [
                _doc(
                    "Capital adequacy ratio requirements: capital adequacy "
                    "requirements for commercial banks.",
                    "nbe",
                    "https://x/strong.pdf",
                    "file",
                ),
                _doc(
                    "Capital adequacy requirements apply to banks with "
                    "unrelated quarterly reporting obligations.",
                    "nbe",
                    "https://x/weak.pdf",
                    "file",
                ),
                _doc(
                    "Foreign exchange licensing rules for authorized dealers.",
                    "nbe",
                    "https://x/fx.pdf",
                    "file",
                ),
            ]
        )

        results = async_to_sync(self._failing_store().asimilarity_search)(
            "capital adequacy requirements", k=5
        )

        self.assertGreaterEqual(len(results), 2)
        self.assertEqual(results[0].metadata["source_url"], "https://x/strong.pdf")
        self.assertEqual(
            {chunk.metadata["source_url"] for chunk in results},
            {"https://x/strong.pdf", "https://x/weak.pdf"},
        )

    def test_full_sentence_question_ranks_matching_chunk_first(self):
        async_to_sync(self.store.ensure_table)()
        self._seed(
            [
                _doc(
                    "Capital adequacy ratio requirements for commercial banks.",
                    "nbe",
                    "https://x/capital.pdf",
                    "file",
                ),
                _doc(
                    "Foreign exchange licensing rules for authorized dealers.",
                    "nbe",
                    "https://x/fx.pdf",
                    "file",
                ),
            ]
        )

        results = async_to_sync(self._failing_store().asimilarity_search)(
            "What are the capital adequacy requirements for banks in Ethiopia today?",
            k=5,
        )

        self.assertGreaterEqual(len(results), 1)
        self.assertEqual(results[0].metadata["source_url"], "https://x/capital.pdf")

    def test_keyword_fallback_ranks_more_matching_terms_higher(self):
        async_to_sync(self.store.ensure_table)()
        self._seed(
            [
                _doc(
                    "Capital adequacy standards for commercial banks.",
                    "nbe",
                    "https://x/two-terms.pdf",
                    "file",
                ),
                _doc(
                    "Capital instruments and shareholder rights.",
                    "nbe",
                    "https://x/one-term.pdf",
                    "file",
                ),
            ]
        )

        results = async_to_sync(self._failing_store().asimilarity_search)(
            "capital adequacy requirements", k=5
        )

        self.assertEqual(len(results), 2)
        self.assertEqual(results[0].metadata["source_url"], "https://x/two-terms.pdf")
        self.assertEqual(results[1].metadata["source_url"], "https://x/one-term.pdf")

    def test_keyword_fallback_counts_rare_words_and_words_of_the_title(self):
        async_to_sync(self.store.ensure_table)()
        common = "A bank may lend. Banks lend to a bank, and a bank lends."
        directors = "Exposure of a bank to its directors shall not exceed 15%."
        titled = _doc("The limit is 15% per person.", "nbe", "https://x/t.pdf", "file")
        titled.metadata["source_title"] = "SBB/88/2024-Related-Party_Exposures"
        self._seed(
            [
                *(
                    _doc(f"{common} {n}", "nbe", f"https://x/{n}.pdf", "file")
                    for n in range(6)
                ),
                _doc(directors, "nbe", "https://x/directors.pdf", "file"),
                _doc("The limit is per person.", "nbe", "https://x/a.pdf", "file"),
                titled,
            ]
        )
        search = async_to_sync(self._failing_store().asimilarity_search)
        for question, expected in (
            ("How much can one bank lend to its own directors?", "directors"),
            ("What is the exposures limit per person?", "t"),
            ("What's the bank's 'limit' & (per) person | or: <-> !?", "a"),
        ):
            with self.subTest(question):
                found = search(question, k=3)
                self.assertEqual(
                    found[0].metadata["source_url"], f"https://x/{expected}.pdf"
                )
        self.assertEqual(search("what is the", k=3), [])

    def test_keyword_fallback_respects_source_url_filter(self):
        async_to_sync(self.store.ensure_table)()
        allowed_url = "https://x/allowed.pdf"
        other_url = "https://x/other.pdf"
        self._seed(
            [
                _doc(
                    "Capital adequacy requirements for commercial banks.",
                    "nbe",
                    allowed_url,
                    "file",
                ),
                _doc(
                    "Capital adequacy requirements capital adequacy "
                    "requirements capital adequacy requirements.",
                    "nbe",
                    other_url,
                    "file",
                ),
            ]
        )

        results = async_to_sync(self._failing_store().asimilarity_search)(
            "capital adequacy requirements",
            k=5,
            filter={"source_url": {"$in": [allowed_url]}},
        )

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].metadata["source_url"], allowed_url)

    def test_keyword_fallback_returns_empty_for_stop_words_or_no_match(self):
        async_to_sync(self.store.ensure_table)()
        self._seed(
            [
                _doc(
                    "what is the capital adequacy ratio",
                    "nbe",
                    "https://x/capital.pdf",
                    "file",
                ),
                _doc(
                    "foreign exchange licensing rules",
                    "nbe",
                    "https://x/fx.pdf",
                    "file",
                ),
            ]
        )
        store = self._failing_store()

        self.assertEqual(
            async_to_sync(store.asimilarity_search)("what is the", k=5), []
        )
        self.assertEqual(
            async_to_sync(store.asimilarity_search)("unmatched vocabulary", k=5), []
        )

    def test_keyword_fallback_lets_sql_errors_raise(self):
        async_to_sync(self.store.ensure_table)()
        self._seed(
            [
                _doc(
                    "capital adequacy requirements",
                    "nbe",
                    "https://x/capital.pdf",
                    "file",
                )
            ]
        )
        self._exec(f"DROP TABLE {self._quoted_table()}")

        with self.assertRaises(psycopg.errors.UndefinedTable):
            async_to_sync(self._failing_store().asimilarity_search)(
                "capital adequacy requirements", k=5
            )

    def test_keyword_fallback_logs_exception_type_without_question(self):
        async_to_sync(self.store.ensure_table)()
        query = "capital adequacy requirements"
        self._seed([_doc(query, "nbe", "https://x/capital.pdf", "file")])

        with self.assertLogs("core.pgvector_store", level="WARNING") as logs:
            async_to_sync(self._failing_store().asimilarity_search)(query, k=5)

        self.assertEqual(len(logs.output), 1)
        self.assertIn("RuntimeError", logs.output[0])
        self.assertNotIn(query, logs.output[0])


class VectorProviderTests(SimpleTestCase):
    def _patched_provider(self, fake_store):
        return (
            patch("core.vector_store.PgVectorStore", return_value=fake_store),
            patch("core.vector_store.get_embeddings", return_value="embeddings"),
            patch(
                "core.vector_store._async_database_url",
                return_value="postgresql://db/test",
            ),
        )

    def test_adapter_does_not_run_ddl(self):
        fake_store = MagicMock()
        fake_store.ensure_table = AsyncMock()
        store_patch, embeddings_patch, url_patch = self._patched_provider(fake_store)
        with store_patch as store_cls, embeddings_patch, url_patch:
            provider = VectorProvider(kind="production")
            adapter = async_to_sync(provider.adapter)()

        store_cls.create.assert_not_called()
        fake_store.ensure_table.assert_not_called()
        store_cls.assert_called_once_with(
            connection_url="postgresql://db/test",
            table_name="corpus_chunks",
            embedding_service="embeddings",
            vector_size=EMBEDDING_DIMENSIONS,
        )
        self.assertIsInstance(adapter, ProductionVectorAdapter)
        self.assertIs(adapter._store, fake_store)

    def test_ensure_table_runs_ddl_on_the_store(self):
        fake_store = MagicMock()
        fake_store.ensure_table = AsyncMock()
        store_patch, embeddings_patch, url_patch = self._patched_provider(fake_store)
        with store_patch as store_cls, embeddings_patch, url_patch:
            provider = VectorProvider(kind="production")
            async_to_sync(provider.ensure_table)()

        store_cls.create.assert_not_called()
        fake_store.ensure_table.assert_awaited_once_with()
