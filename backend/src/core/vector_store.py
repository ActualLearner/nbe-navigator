import os
from langchain_postgres import PGEngine, PGVectorStore
from .embeddings import get_embeddings

_pg_engine = None


def get_pg_engine() -> PGEngine:
    global _pg_engine
    if _pg_engine is None:
        db_url = os.environ.get("DATABASE_URL").replace(
            "postgresql://", "postgresql+psycopg_async://"
        )
        _pg_engine = PGEngine.from_connection_string(url=db_url)
    return _pg_engine


async def get_vector_store() -> PGVectorStore:
    return await PGVectorStore.create(
        engine=get_pg_engine(),
        embedding_service=get_embeddings(),
        table_name="nbe_directives",
    )
