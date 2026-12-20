"""Raw pgvector store implementation replacing langchain-postgres PGVectorStore.

Interacts directly with Postgres using psycopg and pgvector extension.
Maintains exact schema compatibility with the production `corpus_chunks` table:
- langchain_id (UUID / string primary key)
- content (text document chunk)
- langchain_metadata (jsonb metadata containing source, source_url, doc_kind, etc.)
- embedding (vector({vector_size}))
"""

from __future__ import annotations

import json
from typing import Any

from core.document import Chunk


class PgVectorStore:
    """In-house vector store using raw SQL and psycopg async connection."""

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

        raw_url = self.connection_url
        if raw_url.startswith("postgresql+psycopg_async://"):
            raw_url = raw_url.replace("postgresql+psycopg_async://", "postgresql://", 1)
        elif raw_url.startswith("postgres://"):
            raw_url = raw_url.replace("postgres://", "postgresql://", 1)
        return await psycopg.AsyncConnection.connect(raw_url, autocommit=True)

    async def ensure_table(self) -> None:
        """Create vector extension and corpus_chunks table if not exist."""
        conn = await self._get_conn()
        async with conn:
            async with conn.cursor() as cur:
                await cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")
                await cur.execute(
                    f"""
                    CREATE TABLE IF NOT EXISTS "{self.table_name}" (
                        langchain_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
                        content text NOT NULL,
                        langchain_metadata jsonb NOT NULL DEFAULT '{{}}'::jsonb,
                        embedding vector({self.vector_size}) NOT NULL
                    );
                    """
                )

    async def aadd_documents(self, docs: list[Chunk]) -> list[str]:
        """Embed and insert chunks into the vector table."""
        if not docs:
            return []
        texts = [d.page_content for d in docs]
        embeddings = await self.embedding_service.aembed_documents(texts)
        if len(embeddings) != len(docs):
            raise RuntimeError(
                f"Embedding count mismatch: expected {len(docs)}, got {len(embeddings)}"
            )

        import uuid

        conn = await self._get_conn()
        ids: list[str] = []
        async with conn:
            async with conn.cursor() as cur:
                for doc, emb in zip(docs, embeddings, strict=True):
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
                    emb_str = "[" + ",".join(str(x) for x in emb) + "]"
                    await cur.execute(
                        f"""
                        INSERT INTO "{self.table_name}"
                            (langchain_id, content, langchain_metadata, embedding)
                        VALUES (%s::uuid, %s, %s::jsonb, %s::vector)
                        ON CONFLICT (langchain_id) DO UPDATE SET
                            content = EXCLUDED.content,
                            langchain_metadata = EXCLUDED.langchain_metadata,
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
                    WHERE langchain_metadata->>'source_url' = %s;
                    """,
                    (source_url,),
                )

    async def asimilarity_search(
        self,
        query: str,
        k: int = 5,
        filter: dict | None = None,
    ) -> list[Chunk]:
        """Cosine similarity search with metadata filter."""
        query_emb = await self.embedding_service.aembed_query(query)
        if not query_emb:
            return []
        emb_str = "[" + ",".join(str(x) for x in query_emb) + "]"

        where_clauses: list[str] = []
        params: list[Any] = []

        if filter:
            # Handle source_url $in filter
            if "source_url" in filter:
                cond = filter["source_url"]
                urls = cond.get("$in") if isinstance(cond, dict) else [cond]
                where_clauses.append("langchain_metadata->>'source_url' = ANY(%s)")
                params.append(list(urls))

            # Handle source $eq filter
            if "source" in filter:
                cond = filter["source"]
                val = cond.get("$eq") if isinstance(cond, dict) else cond
                where_clauses.append("langchain_metadata->>'source' = %s")
                params.append(val)

            # Handle doc_kind $eq filter
            if "doc_kind" in filter:
                cond = filter["doc_kind"]
                val = cond.get("$eq") if isinstance(cond, dict) else cond
                where_clauses.append("langchain_metadata->>'doc_kind' = %s")
                params.append(val)

        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
        query_sql = f"""
            SELECT content, langchain_metadata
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
                    content_val = row[0]
                    meta_val = row[1]
                    if isinstance(meta_val, str):
                        try:
                            meta_val = json.loads(meta_val)
                        except Exception:
                            meta_val = {}
                    chunks.append(
                        Chunk(page_content=content_val, metadata=meta_val or {})
                    )
        return chunks
