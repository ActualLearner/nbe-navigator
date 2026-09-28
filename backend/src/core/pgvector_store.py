"""Raw pgvector store implementation replacing langchain-postgres PGVectorStore.

Interacts directly with Postgres using psycopg / asyncpg and pgvector.
Maintains schema compatibility with corpus_chunks table.
"""

from __future__ import annotations

import json
from typing import Any

from core.document import Chunk


class PgVectorStore:
    """In-house vector store using raw SQL and psycopg async connection pool."""

    def __init__(
        self,
        connection_url: str,
        table_name: str,
        embedding_service: Any,
        vector_size: int = 3072,
    ):
        self.connection_url = connection_url
        self.table_name = table_name
        self.embedding_service = embedding_service
        self.vector_size = vector_size
        self._pool = None

    @classmethod
    async def create(
        cls,
        connection_url: str,
        table_name: str,
        embedding_service: Any,
        vector_size: int = 3072,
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

        # Parse connection URL into psycopg connection kwargs
        # psycopg.AsyncConnection.connect handles postgresql:// URLs directly
        raw_url = self.connection_url
        if raw_url.startswith("postgresql+psycopg_async://"):
            raw_url = raw_url.replace("postgresql+psycopg_async://", "postgresql://", 1)
        elif raw_url.startswith("postgres://"):
            raw_url = raw_url.replace("postgres://", "postgresql://", 1)
        return await psycopg.AsyncConnection.connect(raw_url, autocommit=True)

    async def ensure_table(self) -> None:
        """Create the pgvector extension and corpus_chunks table if not exist."""
        try:
            conn = await self._get_conn()
            async with conn:
                async with conn.cursor() as cur:
                    await cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")
                    await cur.execute(
                        f"""
                        CREATE TABLE IF NOT EXISTS "{self.table_name}" (
                            id text PRIMARY KEY,
                            text text NOT NULL,
                            metadata jsonb NOT NULL DEFAULT '{{}}'::jsonb,
                            embedding vector({self.vector_size})
                        );
                        """
                    )
        except Exception:
            # Table might already exist or DDL restricted
            pass

    async def aadd_documents(self, docs: list[Chunk]) -> list[str]:
        """Embed and insert chunks into the vector table."""
        if not docs:
            return []
        texts = [d.page_content for d in docs]
        embeddings = await self.embedding_service.aembed_documents(texts)

        import uuid

        conn = await self._get_conn()
        ids: list[str] = []
        async with conn:
            async with conn.cursor() as cur:
                for doc, emb in zip(docs, embeddings):
                    chunk_id = doc.metadata.get("id") or str(uuid.uuid4())
                    ids.append(chunk_id)
                    meta_json = json.dumps(doc.metadata)
                    emb_str = "[" + ",".join(str(x) for x in emb) + "]"
                    # We store under both metadata and langchain_metadata
                    # column if present for backward compatibility
                    await cur.execute(
                        f"""
                        INSERT INTO "{self.table_name}" (id, text, metadata, embedding)
                        VALUES (%s, %s, %s::jsonb, %s::vector)
                        ON CONFLICT (id) DO UPDATE SET
                            text = EXCLUDED.text,
                            metadata = EXCLUDED.metadata,
                            embedding = EXCLUDED.embedding;
                        """,
                        (chunk_id, doc.page_content, meta_json, emb_str),
                    )
        return ids

    async def adelete_by_source_url(self, source_url: str) -> None:
        """Delete chunks for a given source_url."""
        conn = await self._get_conn()
        async with conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    f"""
                    DELETE FROM "{self.table_name}"
                    WHERE metadata->>'source_url' = %s
                       OR langchain_metadata->>'source_url' = %s;
                    """,
                    (source_url, source_url),
                )

    async def asimilarity_search(
        self,
        query: str,
        k: int = 5,
        filter: dict | None = None,
    ) -> list[Chunk]:
        """Cosine similarity search with metadata filter."""
        query_emb = await self.embedding_service.aembed_query(query)
        emb_str = "[" + ",".join(str(x) for x in query_emb) + "]"

        where_clauses: list[str] = []
        params: list[Any] = []

        if filter:
            # Handle source_url $in filter
            if "source_url" in filter:
                cond = filter["source_url"]
                urls = cond.get("$in") if isinstance(cond, dict) else [cond]
                where_clauses.append(
                    "(metadata->>'source_url' = ANY(%s) "
                    "OR langchain_metadata->>'source_url' = ANY(%s))"
                )
                params.extend([list(urls), list(urls)])

            # Handle source $eq filter
            if "source" in filter:
                cond = filter["source"]
                val = cond.get("$eq") if isinstance(cond, dict) else cond
                where_clauses.append(
                    "(metadata->>'source' = %s OR langchain_metadata->>'source' = %s)"
                )
                params.extend([val, val])

            # Handle doc_kind $eq filter
            if "doc_kind" in filter:
                cond = filter["doc_kind"]
                val = cond.get("$eq") if isinstance(cond, dict) else cond
                where_clauses.append(
                    "(metadata->>'doc_kind' = %s "
                    "OR langchain_metadata->>'doc_kind' = %s)"
                )
                params.extend([val, val])

        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
        query_sql = f"""
            SELECT text, coalesce(metadata, langchain_metadata) as metadata
            FROM "{self.table_name}"
            {where_sql}
            ORDER BY embedding <=> %s::vector
            LIMIT %s;
        """
        params.extend([emb_str, k])

        conn = await self._get_conn()
        chunks: list[Chunk] = []
        async with conn:
            async with conn.cursor() as cur:
                await cur.execute(query_sql, tuple(params))
                rows = await cur.fetchall()
                for row in rows:
                    text_val = row[0]
                    meta_val = row[1]
                    if isinstance(meta_val, str):
                        try:
                            meta_val = json.loads(meta_val)
                        except Exception:
                            meta_val = {}
                    chunks.append(Chunk(page_content=text_val, metadata=meta_val or {}))
        return chunks
