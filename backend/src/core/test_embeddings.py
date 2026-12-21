"""Tests for the trimmed, renormalised Gemini embedding adapter."""

from __future__ import annotations

import math
from unittest.mock import AsyncMock, MagicMock, patch

from asgiref.sync import async_to_sync
from django.test import SimpleTestCase

from core.embeddings import EMBEDDING_DIMENSIONS, GoogleGenAIEmbeddings


def _response(vectors: list[list[float]]) -> MagicMock:
    response = MagicMock()
    response.embeddings = [MagicMock(values=vector) for vector in vectors]
    return response


class GoogleGenAIEmbeddingsTests(SimpleTestCase):
    def _service(self) -> tuple[GoogleGenAIEmbeddings, MagicMock]:
        with patch("google.genai.Client") as client_cls:
            service = GoogleGenAIEmbeddings(
                model="gemini-embedding-001", api_key="test-key"
            )
        return service, client_cls.return_value

    def _install(self, client: MagicMock, raw: list[float]) -> None:
        client.models.embed_content = MagicMock(return_value=_response([raw, raw]))
        client.aio.models.embed_content = AsyncMock(return_value=_response([raw, raw]))

    def _all_calls(self, service: GoogleGenAIEmbeddings):
        return [
            ("embed_documents", lambda: service.embed_documents(["a", "b"])),
            ("embed_query", lambda: service.embed_query("a")),
            (
                "aembed_documents",
                lambda: async_to_sync(service.aembed_documents)(["a", "b"]),
            ),
            ("aembed_query", lambda: async_to_sync(service.aembed_query)("a")),
        ]

    def test_embed_documents_sends_dimensions_and_normalises(self):
        service, client = self._service()
        raw = [3.0, 4.0] + [0.0] * (EMBEDDING_DIMENSIONS - 2)
        self._install(client, raw)

        vectors = service.embed_documents(["a", "b"])

        self.assertEqual(len(vectors), 2)
        for vector in vectors:
            self.assertEqual(len(vector), EMBEDDING_DIMENSIONS)
            self.assertAlmostEqual(math.hypot(*vector), 1.0, places=9)
            self.assertAlmostEqual(vector[0], 0.6, places=9)
            self.assertAlmostEqual(vector[1], 0.8, places=9)
        config = client.models.embed_content.call_args.kwargs["config"]
        self.assertEqual(config.task_type, "RETRIEVAL_DOCUMENT")
        self.assertEqual(config.output_dimensionality, EMBEDDING_DIMENSIONS)

    def test_embed_query_sends_dimensions_and_normalises(self):
        service, client = self._service()
        raw = [0.0, 5.0] + [0.0] * (EMBEDDING_DIMENSIONS - 2)
        self._install(client, raw)

        vector = service.embed_query("a")

        self.assertEqual(len(vector), EMBEDDING_DIMENSIONS)
        self.assertAlmostEqual(math.hypot(*vector), 1.0, places=9)
        self.assertAlmostEqual(vector[1], 1.0, places=9)
        config = client.models.embed_content.call_args.kwargs["config"]
        self.assertEqual(config.task_type, "RETRIEVAL_QUERY")
        self.assertEqual(config.output_dimensionality, EMBEDDING_DIMENSIONS)

    def test_aembed_documents_sends_dimensions_and_normalises(self):
        service, client = self._service()
        raw = [3.0, 4.0] + [0.0] * (EMBEDDING_DIMENSIONS - 2)
        self._install(client, raw)

        vectors = async_to_sync(service.aembed_documents)(["a", "b"])

        self.assertEqual(len(vectors), 2)
        for vector in vectors:
            self.assertEqual(len(vector), EMBEDDING_DIMENSIONS)
            self.assertAlmostEqual(math.hypot(*vector), 1.0, places=9)
            self.assertAlmostEqual(vector[0], 0.6, places=9)
            self.assertAlmostEqual(vector[1], 0.8, places=9)
        config = client.aio.models.embed_content.call_args.kwargs["config"]
        self.assertEqual(config.task_type, "RETRIEVAL_DOCUMENT")
        self.assertEqual(config.output_dimensionality, EMBEDDING_DIMENSIONS)

    def test_aembed_query_sends_dimensions_and_normalises(self):
        service, client = self._service()
        raw = [0.0, 5.0] + [0.0] * (EMBEDDING_DIMENSIONS - 2)
        self._install(client, raw)

        vector = async_to_sync(service.aembed_query)("a")

        self.assertEqual(len(vector), EMBEDDING_DIMENSIONS)
        self.assertAlmostEqual(math.hypot(*vector), 1.0, places=9)
        self.assertAlmostEqual(vector[1], 1.0, places=9)
        config = client.aio.models.embed_content.call_args.kwargs["config"]
        self.assertEqual(config.task_type, "RETRIEVAL_QUERY")
        self.assertEqual(config.output_dimensionality, EMBEDDING_DIMENSIONS)

    def test_wrong_length_vector_raises(self):
        service, client = self._service()
        self._install(client, [0.1] * (EMBEDDING_DIMENSIONS - 1))
        for name, call in self._all_calls(service):
            with self.subTest(method=name), self.assertRaises(RuntimeError):
                call()

    def test_zero_vector_raises(self):
        service, client = self._service()
        self._install(client, [0.0] * EMBEDDING_DIMENSIONS)
        for name, call in self._all_calls(service):
            with self.subTest(method=name), self.assertRaises(RuntimeError):
                call()

    def test_empty_inputs_skip_the_provider(self):
        service, client = self._service()
        self.assertEqual(service.embed_documents([]), [])
        self.assertEqual(service.embed_query(""), [])
        self.assertEqual(async_to_sync(service.aembed_documents)([]), [])
        self.assertEqual(async_to_sync(service.aembed_query)(""), [])
        client.models.embed_content.assert_not_called()
        client.aio.models.embed_content.assert_not_called()
