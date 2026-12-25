"""Raw pgvector store implementation replacing langchain-postgres PGVectorStore.

Interacts directly with Postgres using psycopg and pgvector extension.
Maintains exact schema compatibility with the production `corpus_chunks` table:
- langchain_id (UUID / string primary key)
- content (text document chunk)
- langchain_metadata (jsonb metadata containing source, source_url, doc_kind, etc.)
- embedding (halfvec({vector_size}))
- content_tsv (generated tsvector for identifier lookups)
"""

from __future__ import annotations

import json
import logging
import re
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from core.document import Chunk
from core.embeddings import EMBEDDING_DIMENSIONS

logger = logging.getLogger(__name__)

_EXACT_TERM_PUNCTUATION = ".,;:!?()[]{}\"'"
_RRF_K = 60
# How many matches by words join the nearest passages. For 3 of the 9 test questions that
# the vectors miss (Dec 2026) the passage is among them; 5 find one more, and a longer
# prompt is refused by the first model more often.
WORD_MATCHES = 3


@dataclass(frozen=True)
class PruneResult:
    refused: int
    kept: int
    # Source addresses with no passage left.
    emptied: list[str]


def _quote_ident(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def _is_exact_term(token: str) -> bool:
    if not 3 <= len(token) <= 40:
        return False
    has_digit = any(char.isdigit() for char in token)
    has_letter_or_slash = any(char.isalpha() or char == "/" for char in token)
    return has_digit and has_letter_or_slash


def exact_terms(query: str) -> list[str]:
    """Identifiers in a question, which vector search handles badly."""
    terms: list[str] = []
    seen: set[str] = set()
    for raw in query.split():
        token = raw.strip(_EXACT_TERM_PUNCTUATION)
        if not _is_exact_term(token):
            continue
        key = token.casefold()
        if key in seen:
            continue
        seen.add(key)
        terms.append(token)
        if len(terms) == 5:
            break
    return terms


def _build_where_clause(filter_dict: dict | None) -> tuple[str, list[Any]]:
    """Build the metadata WHERE clause shared by all search arms."""
    clauses: list[str] = []
    params: list[Any] = []
    if filter_dict:
        if "source_url" in filter_dict:
            condition = filter_dict["source_url"]
            urls = condition["$in"] if isinstance(condition, dict) else [condition]
            clauses.append("langchain_metadata->>'source_url' = ANY(%s)")
            params.append(list(urls))
        if "source" in filter_dict:
            condition = filter_dict["source"]
            value = condition.get("$eq") if isinstance(condition, dict) else condition
            clauses.append("langchain_metadata->>'source' = %s")
            params.append(value)
        if "doc_kind" in filter_dict:
            condition = filter_dict["doc_kind"]
            value = condition.get("$eq") if isinstance(condition, dict) else condition
            clauses.append("langchain_metadata->>'doc_kind' = %s")
            params.append(value)
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return where_sql, params


class PgVectorStore:
    """In-house vector store using raw SQL and psycopg async connection."""

    def __init__(
        self,
        connection_url: str,
        table_name: str,
        embedding_service: Any,
        vector_size: int = EMBEDDING_DIMENSIONS,
    ):
        self.connection_url = connection_url
        self.table_name = table_name
        self.embedding_service = embedding_service
        self.vector_size = vector_size

    @classmethod
    async def create(
        cls,
        connection_url: str,
        table_name: str,
        embedding_service: Any,
        vector_size: int = EMBEDDING_DIMENSIONS,
    ) -> PgVectorStore:
        store = cls(
            connection_url=connection_url,
            table_name=table_name,
            embedding_service=embedding_service,
            vector_size=vector_size,
        )
        await store.ensure_table()
        return store

    async def _get_conn(self):
        import psycopg

        raw_url = self.connection_url
        if raw_url.startswith("postgresql+psycopg_async://"):
            raw_url = raw_url.replace("postgresql+psycopg_async://", "postgresql://", 1)
        elif raw_url.startswith("postgres://"):
            raw_url = raw_url.replace("postgres://", "postgresql://", 1)
        return await psycopg.AsyncConnection.connect(raw_url, autocommit=True)

    async def _drop_embedding_indexes(
        self, cur: Any, quoted_table: str, changes: list[str]
    ) -> None:
        """Searches compare every vector, so an index only costs (ADR 0005)."""
        await cur.execute(
            """
            SELECT i.relname
            FROM pg_index x
            JOIN pg_class t ON t.oid = x.indrelid
            JOIN pg_class i ON i.oid = x.indexrelid
            JOIN pg_attribute a ON a.attrelid = t.oid
                AND a.attnum = ANY(x.indkey::int2[])
            WHERE t.oid = to_regclass(%s)
              AND a.attname = 'embedding'
              AND NOT x.indisprimary
            """,
            (quoted_table,),
        )
        for (index_name,) in await cur.fetchall():
            await cur.execute(f"DROP INDEX IF EXISTS {_quote_ident(index_name)};")
            changes.append(f"dropped index {index_name}")

    async def ensure_table(self) -> None:
        """Create or upgrade the vector table: halfvec column and FTS indexes."""
        conn = await self._get_conn()
        quoted_table = _quote_ident(self.table_name)
        changes: list[str] = []
        async with conn:
            async with conn.cursor() as cur:
                await cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")
                await cur.execute("SELECT to_regclass(%s);", (quoted_table,))
                table_existed = (await cur.fetchone())[0] is not None
                await cur.execute(
                    f"""
                    CREATE TABLE IF NOT EXISTS {quoted_table} (
                        langchain_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
                        content text NOT NULL,
                        langchain_metadata jsonb NOT NULL DEFAULT '{{}}'::jsonb,
                        embedding halfvec({self.vector_size}) NOT NULL,
                        content_tsv tsvector GENERATED ALWAYS AS
                            (to_tsvector('english', content)) STORED
                    );
                    """
                )
                if not table_existed:
                    changes.append(f"created table {self.table_name}")

                async with conn.transaction():
                    await self._drop_embedding_indexes(cur, quoted_table, changes)
                    await self._ensure_embedding_column(cur, quoted_table, changes)
                    await self._ensure_content_tsv(cur, quoted_table, changes)
                    await self._ensure_indexes(cur, quoted_table, changes)

        for change in changes:
            logger.info("Vector store: %s", change)

    async def _ensure_embedding_column(
        self, cur: Any, quoted_table: str, changes: list[str]
    ) -> None:
        await cur.execute(
            """
            SELECT format_type(a.atttypid, a.atttypmod)
            FROM pg_attribute a
            WHERE a.attrelid = to_regclass(%s)
              AND a.attname = 'embedding'
              AND a.attnum > 0
              AND NOT a.attisdropped
            """,
            (quoted_table,),
        )
        row = await cur.fetchone()
        current_type = row[0] if row else ""
        match = re.fullmatch(r"(halfvec|vector)\((\d+)\)", current_type)
        if match is None:
            raise RuntimeError(
                f"Unsupported embedding column type {current_type!r}; "
                "the corpus must be re-embedded."
            )
        kind, dims_text = match.groups()
        dims = int(dims_text)
        if kind == "halfvec":
            if dims != self.vector_size:
                raise RuntimeError(
                    f"Embedding column is halfvec({dims}), expected "
                    f"halfvec({self.vector_size}); the corpus must be re-embedded."
                )
            return
        if dims < self.vector_size:
            raise RuntimeError(
                f"Embedding column is vector({dims}), smaller than "
                f"halfvec({self.vector_size}); the corpus must be re-embedded."
            )
        await cur.execute(
            f"""
            ALTER TABLE {quoted_table}
            ALTER COLUMN embedding TYPE halfvec({self.vector_size})
            USING l2_normalize(
                subvector(embedding, 1, {self.vector_size})
            )::halfvec({self.vector_size});
            """
        )
        changes.append(
            f"converted embedding from vector({dims}) to halfvec({self.vector_size})"
        )

    async def _ensure_content_tsv(
        self, cur: Any, quoted_table: str, changes: list[str]
    ) -> None:
        await cur.execute(
            """
            SELECT 1
            FROM pg_attribute
            WHERE attrelid = to_regclass(%s)
              AND attname = 'content_tsv'
              AND attnum > 0
              AND NOT attisdropped
            """,
            (quoted_table,),
        )
        if (await cur.fetchone()) is not None:
            return
        await cur.execute(
            f"""
            ALTER TABLE {quoted_table}
            ADD COLUMN content_tsv tsvector GENERATED ALWAYS AS
                (to_tsvector('english', content)) STORED;
            """
        )
        changes.append("added content_tsv")

    async def _ensure_indexes(
        self, cur: Any, quoted_table: str, changes: list[str]
    ) -> None:
        await cur.execute(
            """
            SELECT indexdef
            FROM pg_indexes
            WHERE schemaname = current_schema()
              AND tablename = %s
            """,
            (self.table_name,),
        )
        definitions = [row[0].lower() for row in await cur.fetchall()]
        specs = (
            (
                "using gin (content_tsv)",
                f"{self.table_name}_content_tsv",
                "USING gin (content_tsv)",
            ),
            (
                "langchain_metadata ->> 'source_url'",
                f"{self.table_name}_source_url",
                "USING btree ((langchain_metadata ->> 'source_url'))",
            ),
        )
        for needle, index_name, definition in specs:
            if any(needle in existing for existing in definitions):
                continue
            await cur.execute(
                f"CREATE INDEX {_quote_ident(index_name)} ON {quoted_table} "
                f"{definition};"
            )
            changes.append(f"created index {index_name}")

    async def aadd_documents(
        self, docs: list[Chunk], *, per_vector: int = 1
    ) -> list[str]:
        """Embed and upsert chunks into the vector table; returns their ids.

        ``per_vector`` neighbouring chunks are embedded as one text and share its
        vector.
        """
        if not docs:
            return []
        texts = [
            "\n\n".join(doc.page_content for doc in docs[start : start + per_vector])
            for start in range(0, len(docs), per_vector)
        ]
        embeddings = await self.embedding_service.aembed_documents(texts)
        if len(embeddings) != len(texts):
            raise RuntimeError(
                f"Embedding count mismatch: expected {len(texts)}, "
                f"got {len(embeddings)}"
            )
        for embedding in embeddings:
            if len(embedding) != self.vector_size:
                raise RuntimeError(
                    f"Embedding has {len(embedding)} dimensions; "
                    f"expected {self.vector_size}"
                )

        import uuid

        rows: list[tuple[str, str, str, str]] = []
        ids: list[str] = []
        for position, doc in enumerate(docs):
            embedding = embeddings[position // per_vector]
            raw_id = doc.metadata.get("id")
            if raw_id:
                try:
                    chunk_id = str(uuid.UUID(str(raw_id)))
                except (ValueError, AttributeError):
                    chunk_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, str(raw_id)))
            else:
                chunk_id = str(uuid.uuid4())
            ids.append(chunk_id)
            meta_json = json.dumps(doc.metadata)
            emb_str = "[" + ",".join(str(value) for value in embedding) + "]"
            rows.append((chunk_id, doc.page_content, meta_json, emb_str))

        conn = await self._get_conn()
        async with conn:
            async with conn.cursor() as cur:
                await cur.executemany(
                    f"""
                    INSERT INTO {_quote_ident(self.table_name)}
                        (langchain_id, content, langchain_metadata, embedding)
                    VALUES (%s::uuid, %s, %s::jsonb, %s::halfvec)
                    ON CONFLICT (langchain_id) DO UPDATE SET
                        content = EXCLUDED.content,
                        langchain_metadata = EXCLUDED.langchain_metadata,
                        embedding = EXCLUDED.embedding;
                    """,
                    rows,
                )
        return ids

    async def adelete_by_source_url(
        self, source_url: str, *, keep: Sequence[str] = ()
    ) -> None:
        """Delete the chunks of a given source_url, except the ids in ``keep``."""
        conn = await self._get_conn()
        async with conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    f"""
                    DELETE FROM {_quote_ident(self.table_name)}
                    WHERE langchain_metadata->>'source_url' = %s
                      AND NOT (langchain_id = ANY(%s::uuid[]));
                    """,
                    (source_url, list(keep)),
                )

    async def asimilarity_search(
        self,
        query: str,
        k: int = 5,
        filter: dict | None = None,
    ) -> list[Chunk]:
        """The ``k`` nearest passages, then the best matches of its words among the rest.

        Without an embedding the words alone decide.
        """
        try:
            query_emb = await self.embedding_service.aembed_query(query)
        except Exception as exc:
            logger.warning(
                "Query embedding failed (%s); using keyword search",
                type(exc).__name__,
            )
            rows = await self._keyword_search(query, k, filter)
        else:
            if not query_emb:
                return []
            emb_str = "[" + ",".join(str(value) for value in query_emb) + "]"
            terms = exact_terms(query)
            pool = min(max(4 * k, 40), 1000)

            conn = await self._get_conn()
            async with conn:
                async with conn.cursor() as cur:
                    if terms:
                        rows = await self._hybrid_search(
                            cur, emb_str, terms, k, pool, filter
                        )
                    else:
                        rows = await self._vector_search(cur, emb_str, k, filter)
            if not terms:
                nearest = {content for content, _ in rows}
                by_words = await self._keyword_search(query, WORD_MATCHES, filter)
                rows += [row for row in by_words if row[0] not in nearest]

        chunks: list[Chunk] = []
        for content_val, meta_val in rows:
            if isinstance(meta_val, str):
                try:
                    meta_val = json.loads(meta_val)
                except Exception:
                    meta_val = {}
            chunks.append(Chunk(page_content=content_val, metadata=meta_val or {}))
        return chunks

    async def aprune(self, keep: Callable[[str], bool], *, delete: bool) -> PruneResult:
        """Find the passages whose text ``keep`` refuses, and delete them if asked."""
        table = _quote_ident(self.table_name)
        refused: list[Any] = []
        kept: Counter[str] = Counter()
        emptied: set[str] = set()
        conn = await self._get_conn()
        async with conn, conn.transaction():
            async with conn.cursor(name="prune") as cur:
                await cur.execute(
                    "SELECT langchain_id, langchain_metadata->>'source_url', content "
                    f"FROM {table}"
                )
                async for chunk_id, url, content in cur:
                    if keep(content):
                        kept[url] += 1
                    else:
                        refused.append(chunk_id)
                        emptied.add(url)
            if delete and refused:
                await conn.execute(
                    f"DELETE FROM {table} WHERE langchain_id = ANY(%s::uuid[])",
                    (refused,),
                )
        return PruneResult(
            refused=len(refused),
            kept=kept.total(),
            emptied=sorted(url for url in emptied if not kept[url]),
        )

    async def amove_source_url(self, old_url: str, new_url: str) -> None:
        """Give the chunks of one address to another."""
        conn = await self._get_conn()
        async with conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    f"""
                    UPDATE {_quote_ident(self.table_name)}
                    SET langchain_metadata = jsonb_set(
                        langchain_metadata, '{{source_url}}', to_jsonb(%s::text)
                    )
                    WHERE langchain_metadata->>'source_url' = %s;
                    """,
                    (new_url, old_url),
                )

    async def _keyword_search(
        self,
        query: str,
        k: int,
        filter_dict: dict | None,
    ) -> list[tuple[Any, Any]]:
        """For when the question can't be embedded: passages with any of its words.

        A word counts by how rare it is in the collection, and half again if
        the document's title has it, so "bank" can't outweigh "directors". Of
        the 48 questions in `chat/evals`, that finds the passage for 33 among
        10 results; ts_rank_cd alone, which knows no rare words, for 14.
        """
        where_sql, filter_params = _build_where_clause(filter_dict)
        table = _quote_ident(self.table_name)
        matches = "content_tsv @@ q.tsq"
        sql = f"""
            WITH words AS MATERIALIZED (
                SELECT word.tsq, ln(1 + total.chunks / (
                    1 + (SELECT count(*) FROM {table} WHERE content_tsv @@ word.tsq)
                )) AS weight
                FROM (
                    SELECT quote_literal(lexeme)::tsquery AS tsq
                    FROM unnest(to_tsvector('english', %s))
                ) word, (SELECT count(*)::float AS chunks FROM {table}) total
            ),
            q AS (SELECT string_agg(tsq::text, ' | ')::tsquery AS tsq FROM words)
            SELECT content, langchain_metadata
            FROM {table}
            CROSS JOIN q
            CROSS JOIN LATERAL (
                SELECT to_tsvector('english', translate(
                    coalesce(langchain_metadata->>'source_title', ''), '/-_', '   '
                )) AS title
                OFFSET 0 -- once per passage, not once per word
            ) document
            {f"{where_sql} AND {matches}" if where_sql else f"WHERE {matches}"}
            ORDER BY (
                SELECT sum(weight * (
                    (content_tsv @@ words.tsq)::int + 0.5 * (title @@ words.tsq)::int
                )) FROM words
            ) DESC, ts_rank_cd(content_tsv, q.tsq, 1) DESC, langchain_id
            LIMIT %s;
        """
        params: list[Any] = [query, *filter_params, k]
        conn = await self._get_conn()
        async with conn:
            async with conn.cursor() as cur:
                await cur.execute(sql, tuple(params))
                return await cur.fetchall()

    async def _vector_search(
        self,
        cur: Any,
        emb_str: str,
        k: int,
        filter_dict: dict | None,
    ) -> list[tuple[Any, Any]]:
        where_sql, filter_params = _build_where_clause(filter_dict)
        table = _quote_ident(self.table_name)
        sql = f"""
            WITH nearest AS MATERIALIZED (
                SELECT langchain_id, embedding <=> %s::halfvec AS distance
                FROM {table}
                {where_sql}
                ORDER BY embedding <=> %s::halfvec
                -- Chunks that share the last vector all come along. That sorts every
                -- row, so the sort holds no text.
                FETCH FIRST %s ROWS WITH TIES
            )
            SELECT content, langchain_metadata
            FROM nearest
            JOIN {table} USING (langchain_id)
            ORDER BY distance;
        """
        params: list[Any] = [emb_str, *filter_params, emb_str, k]
        await cur.execute(sql, tuple(params))
        return await cur.fetchall()

    async def _hybrid_search(
        self,
        cur: Any,
        emb_str: str,
        terms: list[str],
        k: int,
        pool: int,
        filter_dict: dict | None,
    ) -> list[tuple[Any, Any]]:
        where_sql, filter_params = _build_where_clause(filter_dict)
        table = _quote_ident(self.table_name)
        tsquery_expr = " || ".join(["plainto_tsquery('english', %s)"] * len(terms))
        keyword_where = (
            f"{where_sql} AND content_tsv @@ q.tsq"
            if where_sql
            else "WHERE content_tsv @@ q.tsq"
        )
        sql = f"""
            WITH q AS (
                SELECT {tsquery_expr} AS tsq
            ),
            vector_candidates AS MATERIALIZED (
                SELECT langchain_id, content, langchain_metadata,
                       embedding <=> %s::halfvec AS distance
                FROM {table}
                {where_sql}
                ORDER BY embedding <=> %s::halfvec
                LIMIT %s
            ),
            vector_arm AS (
                SELECT langchain_id, content, langchain_metadata,
                       row_number() OVER (ORDER BY distance) AS rank
                FROM vector_candidates
            ),
            keyword_arm AS (
                SELECT langchain_id, content, langchain_metadata,
                       row_number() OVER (
                           ORDER BY ts_rank_cd(content_tsv, q.tsq) DESC
                       ) AS rank
                FROM {table}
                CROSS JOIN q
                {keyword_where}
                ORDER BY ts_rank_cd(content_tsv, q.tsq) DESC
                LIMIT %s
            )
            SELECT COALESCE(v.content, kw.content) AS content,
                   COALESCE(v.langchain_metadata, kw.langchain_metadata)
                       AS langchain_metadata
            FROM vector_arm v
            FULL OUTER JOIN keyword_arm kw
                ON v.langchain_id = kw.langchain_id
            ORDER BY COALESCE(1.0 / ({_RRF_K} + v.rank), 0)
                   + COALESCE(1.0 / ({_RRF_K} + kw.rank), 0) DESC,
                     v.rank ASC NULLS LAST
            LIMIT %s;
        """
        params: list[Any] = [
            *terms,
            emb_str,
            *filter_params,
            emb_str,
            pool,
            *filter_params,
            pool,
            k,
        ]
        await cur.execute(sql, tuple(params))
        return await cur.fetchall()
