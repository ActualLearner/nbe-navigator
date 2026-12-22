"""Embeddings service using the official google-genai SDK.

Replaces langchain_google_genai.GoogleGenerativeAIEmbeddings.
"""

from __future__ import annotations

import asyncio
import math
import os
from collections.abc import Sequence
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from google.genai.client import AsyncClient
    from google.genai.types import ContentEmbedding

EMBEDDING_DIMENSIONS = 1536
RECENT_QUERIES = 128

_embeddings = None


def _vector(embedding: ContentEmbedding) -> list[float]:
    if embedding.values is None:
        raise RuntimeError("Embeddings provider returned an entry without a vector")
    return embedding.values


def _normalise_vectors(vectors: Sequence[Sequence[float]]) -> list[list[float]]:
    """Validate dimensions and L2-normalise vectors for cosine retrieval."""
    normalised: list[list[float]] = []
    for values in vectors:
        if len(values) != EMBEDDING_DIMENSIONS:
            raise RuntimeError(
                f"Embeddings provider returned {len(values)} dimensions; "
                f"expected {EMBEDDING_DIMENSIONS}"
            )
        norm = math.hypot(*values)
        if norm == 0:
            raise RuntimeError("Embeddings provider returned a zero vector")
        normalised.append([float(value) / norm for value in values])
    return normalised


class GoogleGenAIEmbeddings:
    """In-house embeddings client using google-genai SDK directly."""

    def __init__(
        self,
        model: str | None = None,
        api_key: str | None = None,
        http_options=None,
    ):
        import google.genai as genai

        self.model = model or os.environ.get("EMBEDDINGS_MODEL", "text-embedding-004")
        self.api_key = api_key or os.environ.get("GOOGLE_API_KEY")
        self._http_options = http_options
        self._client = genai.Client(api_key=self.api_key, http_options=http_options)
        self._recent_queries: dict[str, list[float]] = {}
        self._aio: AsyncClient | None = None
        self._aio_loop: asyncio.AbstractEventLoop | None = None

    def _aio_models(self):
        """The async API of a client opened in the running event loop.

        An async client pools connections bound to the loop that opened them.
        The embedding pass runs each document in its own ``asyncio.run()``, so
        one shared async client failed every other document with "Event loop
        is closed" (#256). The web process has one loop and keeps one client.
        """
        loop = asyncio.get_running_loop()
        if self._aio is None or self._aio_loop is not loop:
            import google.genai as genai

            client = genai.Client(api_key=self.api_key, http_options=self._http_options)
            self._aio, self._aio_loop = client.aio, loop
        return self._aio.models

    async def aclose(self) -> None:
        """Close the async client the running loop opened, inside that loop.

        Left open, it is closed when garbage collected, from whichever loop is
        running then, and that fails on the old loop's connections.
        """
        if self._aio is not None and self._aio_loop is asyncio.get_running_loop():
            aio, self._aio, self._aio_loop = self._aio, None, None
            await aio.aclose()

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed a list of documents synchronously with RETRIEVAL_DOCUMENT task type."""
        if not texts:
            return []
        from google.genai import types

        config = types.EmbedContentConfig(
            task_type="RETRIEVAL_DOCUMENT",
            output_dimensionality=EMBEDDING_DIMENSIONS,
        )
        response = self._client.models.embed_content(
            model=self.model,
            contents=list(texts),
            config=config,
        )
        if hasattr(response, "embeddings") and response.embeddings:
            embeddings = [_vector(e) for e in response.embeddings]
            if len(embeddings) != len(texts):
                raise RuntimeError(
                    f"Embeddings provider returned {len(embeddings)} vectors "
                    f"for {len(texts)} texts"
                )
            return _normalise_vectors(embeddings)
        raise RuntimeError("Embeddings provider returned empty or malformed response")

    def embed_query(self, text: str) -> list[float]:
        """Embed a single query text with RETRIEVAL_QUERY task type."""
        if not text:
            return []
        from google.genai import types

        config = types.EmbedContentConfig(
            task_type="RETRIEVAL_QUERY",
            output_dimensionality=EMBEDDING_DIMENSIONS,
        )
        response = self._client.models.embed_content(
            model=self.model,
            contents=text,
            config=config,
        )
        if hasattr(response, "embeddings") and response.embeddings:
            return _normalise_vectors([_vector(response.embeddings[0])])[0]
        raise RuntimeError("Embeddings provider failed to embed query")

    async def aembed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Async document embedding with RETRIEVAL_DOCUMENT task type."""
        if not texts:
            return []
        from google.genai import types

        config = types.EmbedContentConfig(
            task_type="RETRIEVAL_DOCUMENT",
            output_dimensionality=EMBEDDING_DIMENSIONS,
        )
        response = await self._aio_models().embed_content(
            model=self.model,
            contents=list(texts),
            config=config,
        )
        if hasattr(response, "embeddings") and response.embeddings:
            embeddings = [_vector(e) for e in response.embeddings]
            if len(embeddings) != len(texts):
                raise RuntimeError(
                    f"Embeddings provider returned {len(embeddings)} vectors "
                    f"for {len(texts)} texts"
                )
            return _normalise_vectors(embeddings)
        raise RuntimeError("Embeddings provider returned empty or malformed response")

    async def aembed_query(self, text: str) -> list[float]:
        """Async query embedding with RETRIEVAL_QUERY task type.

        Remembers recent questions: one question can need two searches, and every
        embedding counts against the provider's daily limit.
        """
        if not text:
            return []
        if known := self._recent_queries.get(text):
            return known
        from google.genai import types

        config = types.EmbedContentConfig(
            task_type="RETRIEVAL_QUERY",
            output_dimensionality=EMBEDDING_DIMENSIONS,
        )
        response = await self._aio_models().embed_content(
            model=self.model,
            contents=text,
            config=config,
        )
        if hasattr(response, "embeddings") and response.embeddings:
            vector = _normalise_vectors([_vector(response.embeddings[0])])[0]
            while len(self._recent_queries) >= RECENT_QUERIES:
                self._recent_queries.pop(next(iter(self._recent_queries)))
            self._recent_queries[text] = vector
            return vector
        raise RuntimeError("Embeddings provider failed to embed query")


async def aclose_embeddings() -> None:
    """Close the shared service's client for the running loop, if it has one."""
    if _embeddings is not None:
        await _embeddings.aclose()


def get_embeddings() -> GoogleGenAIEmbeddings:
    global _embeddings
    if _embeddings is None:
        model = os.environ.get("EMBEDDINGS_MODEL")
        if not model:
            raise ValueError("EMBEDDINGS_MODEL environment variable not set")
        _embeddings = GoogleGenAIEmbeddings(model=model)
    return _embeddings
