"""Embeddings service using the official google-genai SDK.

Replaces langchain_google_genai.GoogleGenerativeAIEmbeddings.
"""

from __future__ import annotations

import os
from collections.abc import Sequence

_embeddings = None


class GoogleGenAIEmbeddings:
    """In-house embeddings client using google-genai SDK directly."""

    def __init__(self, model: str | None = None, api_key: str | None = None):
        import google.genai as genai

        self.model = model or os.environ.get("EMBEDDINGS_MODEL", "text-embedding-004")
        self.api_key = api_key or os.environ.get("GOOGLE_API_KEY")
        self._client = genai.Client(api_key=self.api_key)

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed a list of documents synchronously with RETRIEVAL_DOCUMENT task type."""
        if not texts:
            return []
        from google.genai import types

        config = types.EmbedContentConfig(task_type="RETRIEVAL_DOCUMENT")
        response = self._client.models.embed_content(
            model=self.model,
            contents=list(texts),
            config=config,
        )
        if hasattr(response, "embeddings") and response.embeddings:
            embeddings = [e.values for e in response.embeddings]
            if len(embeddings) != len(texts):
                raise RuntimeError(
                    f"Embeddings provider returned {len(embeddings)} vectors "
                    f"for {len(texts)} texts"
                )
            return embeddings
        raise RuntimeError("Embeddings provider returned empty or malformed response")

    def embed_query(self, text: str) -> list[float]:
        """Embed a single query text with RETRIEVAL_QUERY task type."""
        if not text:
            return []
        from google.genai import types

        config = types.EmbedContentConfig(task_type="RETRIEVAL_QUERY")
        response = self._client.models.embed_content(
            model=self.model,
            contents=text,
            config=config,
        )
        if hasattr(response, "embeddings") and response.embeddings:
            return response.embeddings[0].values
        raise RuntimeError("Embeddings provider failed to embed query")

    async def aembed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Async document embedding with RETRIEVAL_DOCUMENT task type."""
        if not texts:
            return []
        from google.genai import types

        config = types.EmbedContentConfig(task_type="RETRIEVAL_DOCUMENT")
        response = await self._client.aio.models.embed_content(
            model=self.model,
            contents=list(texts),
            config=config,
        )
        if hasattr(response, "embeddings") and response.embeddings:
            embeddings = [e.values for e in response.embeddings]
            if len(embeddings) != len(texts):
                raise RuntimeError(
                    f"Embeddings provider returned {len(embeddings)} vectors "
                    f"for {len(texts)} texts"
                )
            return embeddings
        raise RuntimeError("Embeddings provider returned empty or malformed response")

    async def aembed_query(self, text: str) -> list[float]:
        """Async query embedding with RETRIEVAL_QUERY task type."""
        if not text:
            return []
        from google.genai import types

        config = types.EmbedContentConfig(task_type="RETRIEVAL_QUERY")
        response = await self._client.aio.models.embed_content(
            model=self.model,
            contents=text,
            config=config,
        )
        if hasattr(response, "embeddings") and response.embeddings:
            return response.embeddings[0].values
        raise RuntimeError("Embeddings provider failed to embed query")


def get_embeddings() -> GoogleGenAIEmbeddings:
    global _embeddings
    if _embeddings is None:
        model = os.environ.get("EMBEDDINGS_MODEL")
        if not model:
            raise ValueError("EMBEDDINGS_MODEL environment variable not set")
        _embeddings = GoogleGenAIEmbeddings(model=model)
    return _embeddings
