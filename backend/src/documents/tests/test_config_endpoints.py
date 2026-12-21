"""config-level HTTP endpoints: ETL triggers and health checks.

These live in config.urls but are tested here because they guard the
documents ETL.
"""

from unittest.mock import ANY, patch

from django.test import TestCase, override_settings


@override_settings(SYNC_SECRET="expected-secret")
class EmbedTriggerTests(TestCase):
    @patch("documents.services.etl.summarize_pending_documents", return_value=(3, 1))
    @patch("documents.services.etl.embed_pending_documents", return_value=(2, 0))
    def test_authorized_embed_trigger_uses_current_services(self, embed, summarize):
        response = self.client.post(
            "/api/etl/embed/", HTTP_X_SYNC_SECRET="expected-secret"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "status": "done",
                "embed_ok": 2,
                "embed_err": 0,
                "summaries_created": 3,
                "summary_errors": 1,
            },
        )
        embed.assert_called_once_with(deadline=ANY)
        summarize.assert_called_once_with()

    @patch("documents.services.etl.summarize_pending_documents")
    @patch("documents.services.etl.embed_pending_documents")
    def test_unauthorized_trigger_never_starts_work(self, embed, summarize):
        response = self.client.post("/api/etl/embed/", HTTP_X_SYNC_SECRET="wrong")

        self.assertEqual(response.status_code, 403)
        embed.assert_not_called()
        summarize.assert_not_called()


class EtlTriggerSecretTests(TestCase):
    """The ETL trigger endpoints live in config.urls; they are tested here
    because they guard the documents ETL. A malformed X-Sync-Secret header
    must yield 403, never a 500 (hmac.compare_digest raises TypeError on
    non-ASCII str input)."""

    def _post(self, secret_header):
        from django.test import Client, override_settings

        with override_settings(SYNC_SECRET="expected-secret"):
            return Client().post(
                "/api/etl/harvest/", **{"HTTP_X_SYNC_SECRET": secret_header}
            )

    def test_wrong_secret_is_403(self):
        self.assertEqual(self._post("wrong").status_code, 403)

    def test_non_ascii_secret_is_403_not_500(self):
        self.assertEqual(self._post("sécrét-ÿ").status_code, 403)

    def test_unconfigured_secret_is_503(self):
        from django.test import Client, override_settings

        with override_settings(SYNC_SECRET=""):
            response = Client().post(
                "/api/etl/harvest/", **{"HTTP_X_SYNC_SECRET": "anything"}
            )
        self.assertEqual(response.status_code, 503)


class HealthEndpointTests(TestCase):
    def test_shallow_health_is_ok(self):
        from django.test import Client

        response = Client().get("/api/health/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_deep_health_checks_database(self):
        from django.test import Client

        response = Client().get("/api/health/", {"deep": "1"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok", "database": "ok"})
