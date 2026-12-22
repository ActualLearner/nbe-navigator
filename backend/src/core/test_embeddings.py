"""Tests for the trimmed, renormalised Gemini embedding adapter."""

from __future__ import annotations

import asyncio
import json
import math
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import AsyncMock, MagicMock, patch

from asgiref.sync import async_to_sync
from django.test import SimpleTestCase
from google.genai import types

from core.embeddings import (
    EMBEDDING_DIMENSIONS,
    RECENT_QUERIES,
    GoogleGenAIEmbeddings,
)


def _response(vectors: list[list[float]]) -> MagicMock:
    response = MagicMock()
    response.embeddings = [MagicMock(values=vector) for vector in vectors]
    return response


class GoogleGenAIEmbeddingsTests(SimpleTestCase):
    def setUp(self):
        # Patched for the whole test: async calls open their client lazily.
        patcher = patch("google.genai.Client")
        self.client_cls = patcher.start()
        self.addCleanup(patcher.stop)

    def _service(self) -> tuple[GoogleGenAIEmbeddings, MagicMock]:
        service = GoogleGenAIEmbeddings(
            model="gemini-embedding-001", api_key="test-key"
        )
        return service, self.client_cls.return_value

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

    def test_a_recent_question_is_not_embedded_twice(self):
        service, client = self._service()
        self._install(client, [1.0] + [0.0] * (EMBEDDING_DIMENSIONS - 1))
        ask = async_to_sync(service.aembed_query)
        embed = client.aio.models.embed_content

        self.assertEqual(ask("first"), ask("first"))
        self.assertEqual(embed.await_count, 1)

        for n in range(RECENT_QUERIES):
            ask(f"question {n}")
        ask("first")  # pushed out by the newer ones
        self.assertEqual(embed.await_count, RECENT_QUERIES + 2)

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


class _KeepAliveEmbedServer(BaseHTTPRequestHandler):
    """Answers batchEmbedContents and keeps the connection open, like Google."""

    protocol_version = "HTTP/1.1"

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        vectors = [{"values": [1.0] + [0.0] * (EMBEDDING_DIMENSIONS - 1)}]
        payload = json.dumps({"embeddings": vectors * len(body["requests"])}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args):
        pass


class EventLoopTests(SimpleTestCase):
    def test_each_document_in_its_own_event_loop_is_embedded(self):
        # The ETL embeds every document in its own asyncio.run().
        server = ThreadingHTTPServer(("127.0.0.1", 0), _KeepAliveEmbedServer)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        service = GoogleGenAIEmbeddings(
            model="gemini-embedding-001",
            api_key="test-key",
            http_options=types.HttpOptions(
                base_url=f"http://127.0.0.1:{server.server_port}",
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )

        async def embed_one_document():
            try:
                return await service.aembed_documents(["chunk one", "chunk two"])
            finally:
                await service.aclose()

        with self.assertNoLogs("asyncio", level="ERROR"):
            for _ in range(3):
                self.assertEqual(len(asyncio.run(embed_one_document())), 2)
