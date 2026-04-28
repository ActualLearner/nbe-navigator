import os

from langchain_postgres import PGEngine, PGVectorStore

from .embeddings import get_embeddings

VECTOR_TABLE = "nbe_directives"
VECTOR_SIZE = 3072

_pg_engine: PGEngine | None = None


def get_pg_engine() -> PGEngine:
    global _pg_engine
    if _pg_engine is None:
        raw_url = os.environ.get("DATABASE_URL")
        if not raw_url:
            raise RuntimeError(
                "DATABASE_URL environment variable is not set. "
                "Check your .env file or container environment."
            )
        async_url = raw_url.replace("postgresql://", "postgresql+psycopg_async://")
        _pg_engine = PGEngine.from_connection_string(url=async_url)
    return _pg_engine


async def get_vector_store() -> PGVectorStore:
    return await PGVectorStore.create(
        engine=get_pg_engine(),
        embedding_service=get_embeddings(),
        table_name=VECTOR_TABLE,
    )


# ── Table initialisation ──────────────────────────────────────────────────────


async def init_vector_table() -> None:
    engine = get_pg_engine()
    engine.init_vectorstore_table(
        VECTOR_TABLE, vector_size=VECTOR_SIZE, overwrite_existing=False
    )
