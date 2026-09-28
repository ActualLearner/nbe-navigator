"""Embeddings service using the official google-genai SDK.

Replaces langchain_google_genai.GoogleGenerativeAIEmbeddings.
"""

from __future__ import annotations

import os
from typing import Sequence

_embeddings = None


class GoogleGenAIEmbeddings:
    """In-house embeddings client using google-genai SDK directly."""

    def __init__(self, model: str | None = None, api_key: str | None = None):
        import google.genai as genai

        self.model = model or os.environ.get("EMBEDDINGS_MODEL", "text-embedding-004")
        self.api_key = api_key or os.environ.get("GOOGLE_API_KEY")
        self._client = genai.Client(api_key=self.api_key)

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed a list of documents synchronously."""
        if not texts:
            return []
        response = self._client.models.embed_content(
            model=self.model,
            contents=list(texts),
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
        """Embed a single query text."""
        if not text:
            return []
        res = self.embed_documents([text])
        if not res:
            raise RuntimeError("Embeddings provider failed to embed query")
        return res[0]

    async def aembed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Async document embedding."""
        from asgiref.sync import sync_to_async

        return await sync_to_async(self.embed_documents)(texts)

    async def aembed_query(self, text: str) -> list[float]:
        """Async query embedding."""
        from asgiref.sync import sync_to_async

        return await sync_to_async(self.embed_query)(text)


def get_embeddings() -> GoogleGenAIEmbeddings:
    global _embeddings
    if _embeddings is None:
        model = os.environ.get("EMBEDDINGS_MODEL")
        if not model:
            raise ValueError("EMBEDDINGS_MODEL environment variable not set")
        _embeddings = GoogleGenAIEmbeddings(model=model)
    return _embeddings
