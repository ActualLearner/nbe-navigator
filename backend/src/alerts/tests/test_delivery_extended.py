import uuid
from unittest.mock import patch

from django.core import mail
from django.test import TestCase, override_settings

from alerts.models import AlertDelivery, AlertEvent, AlertSubscription, WatchlistEntry
from alerts.services.delivery import process_alert_deliveries
from alerts.services.events import detect_and_record_amendments
from documents.connectors.base import DiscoveredItem
from documents.services.pdf_harvester import register_document
from documents.tests.factories import create_document, source
from users.models import User


def _user(email: str) -> User:
    return User.objects.create(supabase_id=uuid.uuid4(), email=email)


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    SITE_URL="https://birrai.tech",
    BACKEND_URL="https://api.example.com",
)
class WatchlistAndOutboxDeliveryTests(TestCase):
    def setUp(self):
        self.nbe = source("nbe")
        # Ensure backfill is completed so alert events fire
        self.nbe.backfill_completed = True
        self.nbe.save()

        self.doc = create_document(
            source=self.nbe,
            title="Directives No. SBB/78/2021",
            filename="sbb78.pdf",
            source_url="https://example.com/sbb78.pdf",
            category="Directives",
        )

    def test_watchlist_only_creates_in_app_delivery_without_email_opt_in(self):
        # Watching a document without an AlertSubscription must NEVER send email (D12)
        watcher = _user("watcher_only@example.com")
        WatchlistEntry.objects.create(user=watcher, document=self.doc)

        event = AlertEvent.objects.create(
            source=self.nbe,
            document=self.doc,
            event_type=AlertEvent.EventType.UPDATED_IN_SOURCE,
        )

        result = process_alert_deliveries()

        self.assertEqual(result["sent"], 1)
        # Invariant: Zero emails sent for watchlist-only users
        self.assertEqual(len(mail.outbox), 0)

        # In-app delivery exists and is ready for inbox/bell
        delivery = AlertDelivery.objects.get(event=event, user=watcher)
        self.assertEqual(delivery.status, AlertDelivery.Status.SENT)
        self.assertIsNotNone(delivery.sent_at)
        self.assertIsNone(delivery.read_at)

    def test_subscriber_and_watcher_receives_single_email_with_valid_token(
        self,
    ):
        # A user who has an AlertSubscription receives email with token (D11)
        subscriber = _user("subscriber_and_watcher@example.com")
        sub = AlertSubscription.objects.create(user=subscriber, source=self.nbe)
        WatchlistEntry.objects.create(user=subscriber, document=self.doc)

        event = AlertEvent.objects.create(
            source=self.nbe,
            document=self.doc,
            event_type=AlertEvent.EventType.NEW_IN_SOURCE,
        )

        result = process_alert_deliveries()

        self.assertEqual(result["sent"], 1)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(
            AlertDelivery.objects.filter(event=event, user=subscriber).count(), 1
        )

        msg = mail.outbox[0]
        self.assertEqual(msg.to, ["subscriber_and_watcher@example.com"])
        self.assertIn("Directives No. SBB/78/2021", msg.subject)

        # Verify tokenized one-click unsubscribe headers and link
        expected_unsub = (
            f"https://api.example.com/api/alerts/unsubscribe/{sub.unsubscribe_token}/"
        )
        self.assertIn(f"<{expected_unsub}>", msg.extra_headers["List-Unsubscribe"])
        self.assertIn(expected_unsub, msg.body)

    def test_partial_event_delivery_creates_missing_deliveries_for_watchers(
        self,
    ):
        # When an event already delivered to user 1, delivery to user 2 is not skipped
        user1 = _user("user1@example.com")
        user2 = _user("user2@example.com")

        WatchlistEntry.objects.create(user=user1, document=self.doc)
        WatchlistEntry.objects.create(user=user2, document=self.doc)
        event = AlertEvent.objects.create(
            source=self.nbe,
            document=self.doc,
            event_type=AlertEvent.EventType.NEW_IN_SOURCE,
        )

        # Pre-seed user1 delivery
        AlertDelivery.objects.create(
            event=event, user=user1, status=AlertDelivery.Status.SENT
        )

        # Pipeline should identify missing delivery for user 2 and send it
        res = process_alert_deliveries()
        self.assertEqual(res["created"], 1)
        self.assertTrue(AlertDelivery.objects.filter(event=event, user=user2).exists())

    def test_following_document_does_not_replay_historical_events(self):
        # Watchers must only be alerted for events that occur AFTER their watch began
        event = AlertEvent.objects.create(
            source=self.nbe,
            document=self.doc,
            event_type=AlertEvent.EventType.NEW_IN_SOURCE,
        )

        late_watcher = _user("late_watcher@example.com")
        # User watches AFTER the event occurred
        WatchlistEntry.objects.create(user=late_watcher, document=self.doc)

        result = process_alert_deliveries()
        self.assertEqual(result["created"], 0)
        self.assertFalse(
            AlertDelivery.objects.filter(event=event, user=late_watcher).exists()
        )

    def test_harvest_source_amendment_detection_integrates_with_watchlist_delivery(
        self,
    ):
        # Changed harvest-to-alert seam integration test:
        # harvest_source -> alert event -> delivery
        from pathlib import Path

        from documents.connectors.base import Connector
        from documents.services.etl import harvest_source

        watcher = _user("harvest_watcher@example.com")
        WatchlistEntry.objects.create(user=watcher, document=self.doc)

        class MockAmendmentConnector(Connector):
            source = self.nbe

            def discover(self):
                yield DiscoveredItem(
                    source_url="https://example.com/sbb85.pdf",
                    title=(
                        "Directives No. SBB/85/2023 "
                        "(Amendment to Directive No. SBB/78/2021)"
                    ),
                    category="Directives",
                    source_page="https://nbe.gov.et/mandates/directives/",
                    upload_year=2023,
                    upload_month=4,
                    doc_kind="file",
                )

        import tempfile

        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as _f:
            _f.write(b"%PDF-1.4 mock")
            dummy_path = Path(_f.name)
        self.addCleanup(lambda: dummy_path.unlink(missing_ok=True))

        with (
            patch(
                "documents.services.etl.download_pdf_to_file", return_value=dummy_path
            ),
            patch(
                "documents.services.etl.extract_pdf_to_text",
                return_value="English text content for SBB/85/2023.",
            ),
        ):
            summary = harvest_source(MockAmendmentConnector())

        self.assertEqual(summary.documents_created, 1)

        # Verify AMENDS_WATCHED alert event was generated by harvest_source ETL flow
        amendment_event = AlertEvent.objects.get(
            event_type=AlertEvent.EventType.AMENDS_WATCHED,
            amended_document=self.doc,
        )
        self.assertIsNotNone(amendment_event)
        self.assertEqual(
            amendment_event.document.title,
            "Directives No. SBB/85/2023 (Amendment to Directive No. SBB/78/2021)",
        )

        # Run delivery pipeline
        result = process_alert_deliveries()
        self.assertGreaterEqual(result["sent"], 1)

        delivery = AlertDelivery.objects.get(event=amendment_event, user=watcher)
        self.assertEqual(delivery.status, AlertDelivery.Status.SENT)

    def test_harvest_source_html_update_does_not_create_updated_in_source_event(
        self,
    ):
        # D3 (v2-decisions.md:40): hash change = re-indexing only, never an alert.
        # harvest_source must NEVER emit UPDATED_IN_SOURCE events even for
        # existing documents whose content changes between runs.
        from documents.connectors.base import Connector
        from documents.models import Document
        from documents.services.etl import harvest_source

        html_url = "https://example.com/rates.html"

        class MockHtmlConnector(Connector):
            source = self.nbe

            def discover(self):
                yield DiscoveredItem(
                    source_url=html_url,
                    title="Foreign Exchange Rates",
                    category="Rates",
                    source_page="https://nbe.gov.et/rates/",
                    upload_year=2024,
                    upload_month=1,
                    doc_kind="html_page",
                )

        # Initial harvest — new page registered
        with patch(
            "documents.services.etl.harvest_html_page",
            return_value=("updated", None),
        ):
            summary1 = harvest_source(MockHtmlConnector())

        self.assertEqual(summary1.documents_created, 1)
        doc = Document.objects.get(source_url=html_url)

        # Invariant: no UPDATED_IN_SOURCE events on first harvest
        self.assertEqual(
            AlertEvent.objects.filter(
                document=doc, event_type=AlertEvent.EventType.UPDATED_IN_SOURCE
            ).count(),
            0,
        )

        # Second harvest — content has "changed" (status=updated for existing doc)
        with patch(
            "documents.services.etl.harvest_html_page",
            return_value=("updated", None),
        ):
            summary2 = harvest_source(MockHtmlConnector())

        self.assertEqual(summary2.documents_created, 0)
        self.assertEqual(summary2.extracted, 1)

        # D3 invariant: STILL zero UPDATED_IN_SOURCE events — harvest never creates them
        self.assertEqual(
            AlertEvent.objects.filter(
                document=doc, event_type=AlertEvent.EventType.UPDATED_IN_SOURCE
            ).count(),
            0,
            "harvest_source must not create UPDATED_IN_SOURCE events (D3 policy)",
        )

    def test_record_document_update_event_a_b_a_hash_cycle(self):
        # A→B→A regression: when content reverts to a previous hash, the unique
        # constraint on (source, document, content_hash, event_type) means no new
        # event is created (idempotent). Callers that need per-invocation events
        # must not rely on this function for that use-case.
        from alerts.services.events import record_document_update_event

        ev_a1 = record_document_update_event(self.doc, content_hash="hash_A")
        self.assertIsNotNone(ev_a1)

        ev_b = record_document_update_event(self.doc, content_hash="hash_B")
        self.assertIsNotNone(ev_b)
        self.assertNotEqual(ev_a1.pk, ev_b.pk)

        # Revert to hash_A — the constraint returns the *original* event row
        ev_a2 = record_document_update_event(self.doc, content_hash="hash_A")
        self.assertIsNotNone(ev_a2)
        self.assertEqual(
            ev_a1.pk,
            ev_a2.pk,
            "A→B→A cycle reuses the first A event (idempotent by hash constraint). "
            "This is known behaviour; callers requiring per-change events must use a "
            "different key (e.g. created_at bucket).",
        )
        # Total distinct events: only 2 (A and B), not 3
        self.assertEqual(
            AlertEvent.objects.filter(
                document=self.doc,
                event_type=AlertEvent.EventType.UPDATED_IN_SOURCE,
            ).count(),
            2,
        )

    def test_production_amendment_detection_notifies_watchers_of_original_directive(
        self,
    ):
        # User watches SBB/78/2021
        watcher = _user("amendment_watcher@example.com")
        WatchlistEntry.objects.create(user=watcher, document=self.doc)

        # Harvester discovers a new amendment document
        item = DiscoveredItem(
            source_url="https://example.com/sbb85.pdf",
            title="Directives No. SBB/85/2023 (Amendment to Directive No. SBB/78/2021)",
            category="Directives",
            source_page="https://nbe.gov.et/mandates/directives/",
            upload_year=2023,
            upload_month=4,
            doc_kind="file",
        )
        amendment_doc, created = register_document(item, source=self.nbe)
        self.assertTrue(created)

        # Real production amendment detection runs
        amendment_events = detect_and_record_amendments(amendment_doc)
        self.assertEqual(len(amendment_events), 1)
        amendment_event = amendment_events[0]
        self.assertEqual(
            amendment_event.event_type, AlertEvent.EventType.AMENDS_WATCHED
        )
        self.assertEqual(amendment_event.document, amendment_doc)
        self.assertEqual(amendment_event.amended_document, self.doc)

        # Delivery pipeline runs
        result = process_alert_deliveries()
        self.assertGreaterEqual(result["sent"], 1)

        # Watcher of SBB/78/2021 receives delivery for the amendment
        delivery = AlertDelivery.objects.get(event=amendment_event, user=watcher)
        self.assertEqual(delivery.status, AlertDelivery.Status.SENT)
        self.assertEqual(delivery.event.document.title, amendment_doc.title)

    def test_idempotency_prevents_duplicate_deliveries_and_sends(self):
        subscriber = _user("idempotent@example.com")
        AlertSubscription.objects.create(user=subscriber, source=self.nbe)
        event = AlertEvent.objects.create(
            source=self.nbe,
            document=self.doc,
            event_type=AlertEvent.EventType.NEW_IN_SOURCE,
        )

        res1 = process_alert_deliveries()
        self.assertEqual(res1["created"], 1)
        self.assertEqual(res1["sent"], 1)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(
            AlertDelivery.objects.filter(event=event, user=subscriber).count(), 1
        )

        # Second run is completely idempotent
        res2 = process_alert_deliveries()
        self.assertEqual(res2["created"], 0)
        self.assertEqual(res2["sent"], 0)
        self.assertEqual(len(mail.outbox), 1)

    def test_retry_behavior_on_delivery_failure(self):
        subscriber = _user("retry_subscriber@example.com")
        AlertSubscription.objects.create(user=subscriber, source=self.nbe)
        event = AlertEvent.objects.create(
            source=self.nbe,
            document=self.doc,
            event_type=AlertEvent.EventType.NEW_IN_SOURCE,
        )

        # First attempt fails due to simulated mailer exception
        with patch(
            "alerts.services.mailer.send_alert_email",
            side_effect=RuntimeError("connection timed out"),
        ):
            res_fail = process_alert_deliveries()

        self.assertEqual(res_fail["failed"], 1)
        self.assertEqual(len(mail.outbox), 0)

        delivery = AlertDelivery.objects.get(event=event, user=subscriber)
        self.assertEqual(delivery.status, AlertDelivery.Status.FAILED)
        self.assertIn("connection timed out", delivery.error)

        # Second attempt succeeds
        res_success = process_alert_deliveries()
        self.assertEqual(res_success["sent"], 1)
        self.assertEqual(len(mail.outbox), 1)

        delivery.refresh_from_db()
        self.assertEqual(delivery.status, AlertDelivery.Status.SENT)
        self.assertEqual(delivery.error, "")

    def test_unwatching_drops_pending_delivery(self):
        watcher = _user("dropped@example.com")
        entry = WatchlistEntry.objects.create(user=watcher, document=self.doc)
        event = AlertEvent.objects.create(
            source=self.nbe,
            document=self.doc,
            event_type=AlertEvent.EventType.NEW_IN_SOURCE,
        )

        # Create pending delivery
        AlertDelivery.objects.create(event=event, user=watcher)

        # User un-watches document before delivery run
        entry.delete()

        result = process_alert_deliveries()
        self.assertEqual(result["dropped"], 1)
        self.assertEqual(result["sent"], 0)
        self.assertFalse(
            AlertDelivery.objects.filter(event=event, user=watcher).exists()
        )

    def test_amendment_detection_does_not_match_generic_directive_phrase(self):
        # Regression: "Amendment to Directive No. SBB/78/2021" must NOT create
        # amendment events for every document that contains "Directive No" in its
        # title.  Before the fix, the phrase extracted by the title regex stopped
        # at the period ("Directive No") — a generic phrase matching everything.
        from alerts.services.events import detect_and_record_amendments
        from documents.services.pdf_harvester import register_document

        # Create an unrelated directive in the same source
        unrelated = create_document(
            source=self.nbe,
            title="Directives No. FXD/01/2024 on Foreign Exchange",
            filename="fxd01.pdf",
            source_url="https://example.com/fxd01.pdf",
            category="Directives",
        )
        watcher = _user("unrelated_watcher@example.com")
        WatchlistEntry.objects.create(user=watcher, document=unrelated)

        item = DiscoveredItem(
            source_url="https://example.com/sbb85.pdf",
            title="Directives No. SBB/85/2023 (Amendment to Directive No. SBB/78/2021)",
            category="Directives",
            source_page="https://nbe.gov.et/mandates/directives/",
            upload_year=2023,
            upload_month=4,
            doc_kind="file",
        )
        amendment_doc, _ = register_document(item, source=self.nbe)
        events = detect_and_record_amendments(amendment_doc)

        amended_targets = {ev.amended_document_id for ev in events}
        self.assertIn(
            self.doc.pk,
            amended_targets,
            "SBB/78/2021 must be detected as the amended document",
        )
        self.assertNotIn(
            unrelated.pk,
            amended_targets,
            "FXD/01/2024 must NOT be a false-positive amendment target",
        )

    def test_html_page_update_triggers_watcher_alert_when_previously_embedded(self):
        # Production update trigger (#188): when an already-embedded HTML document's
        # content hash changes, harvest_html_page must create an UPDATED_IN_SOURCE
        # event so watchers receive an in-app delivery (no email per D12).
        from unittest.mock import patch

        from documents.models import Document

        html_url = "https://example.com/policy.html"
        html_doc = create_document(
            source=self.nbe,
            title="NBE Policy Page",
            filename="",
            source_url=html_url,
            category="Policy",
            doc_kind=Document.DocKind.HTML_PAGE,
        )
        # Mark as already embedded (previously indexed content)
        Document.objects.filter(pk=html_doc.pk).update(
            embedded=True, content_hash="old_hash"
        )
        html_doc.refresh_from_db()

        watcher = _user("policy_watcher@example.com")
        WatchlistEntry.objects.create(user=watcher, document=html_doc)

        NEW_HASH = "new_hash_abc123"
        FAKE_MARKDOWN = "A" * 300  # > MIN_EXTRACT_CHARS

        with (
            patch(
                "documents.services.html_harvester.fetch_page_html",
                return_value="<html><body>Updated content</body></html>",
            ),
            patch(
                "documents.services.html_harvester.extract_markdown",
                return_value=FAKE_MARKDOWN,
            ),
            patch(
                "documents.services.html_harvester.content_hash",
                return_value=NEW_HASH,
            ),
            patch(
                "documents.services.etl.persist_extracted_markdown",
            ),
        ):
            from documents.services.html_harvester import harvest_html_page

            status, _ = harvest_html_page(html_doc)

        self.assertEqual(status, "updated")

        # UPDATED_IN_SOURCE event must be created for the previously-embedded doc
        event = AlertEvent.objects.filter(
            document=html_doc,
            event_type=AlertEvent.EventType.UPDATED_IN_SOURCE,
            content_hash=NEW_HASH,
        ).first()
        self.assertIsNotNone(
            event,
            "harvest_html_page must create UPDATED_IN_SOURCE event for embedded docs",
        )

        # Delivery pipeline: watcher gets in-app alert, no email (D12)
        result = process_alert_deliveries()
        self.assertGreaterEqual(result["sent"], 1)
        self.assertEqual(len(mail.outbox), 0)
        self.assertTrue(
            AlertDelivery.objects.filter(event=event, user=watcher).exists()
        )
