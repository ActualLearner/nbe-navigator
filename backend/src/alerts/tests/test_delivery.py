"""From a new document to one email per person (#78, #188).

CI makes zero external calls: mail goes through Django's locmem backend.
"""

import uuid
from datetime import timedelta
from unittest.mock import patch

from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from alerts.models import AlertDelivery, AlertEvent, AlertSubscription, WatchlistEntry
from alerts.services.delivery import process_alert_deliveries
from alerts.services.mailer import MAX_DOCUMENTS, user_from_token
from documents.models import Document
from documents.tests.factories import create_document, source
from users.models import User

SEND = "alerts.services.mailer.send_alert_email"


def _user(name: str) -> User:
    return User.objects.create(public_id=uuid.uuid4(), email=f"{name}@example.com")


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    SITE_URL="https://birrai.tech",
    BACKEND_URL="https://api.example.com",
)
class AlertTestCase(TestCase):
    def setUp(self):
        self.nbe = source("nbe")
        self.esx = source("esx")
        self.user = _user("reader")

    def _document(self, title="Reserve requirement", **fields) -> Document:
        """A document as the harvest leaves it: read, dated and summarized."""
        number = Document.objects.count()
        return create_document(
            **{
                "title": title,
                "filename": f"{number}.pdf",
                "source": self.nbe,
                "source_url": f"https://nbe.gov.et/{number}.pdf",
                "publication_date": timezone.now().date(),
                "extracted_markdown": f"Text {number}",
                "summary": "Banks hold less in reserve.",
                **fields,
            }
        )

    def _found(self, title="Reserve requirement", *, age=None, **fields) -> AlertEvent:
        document = self._document(title, **fields)
        event = AlertEvent.objects.create(source=document.source, document=document)
        if age:
            AlertEvent.objects.filter(pk=event.pk).update(
                created_at=timezone.now() - age
            )
        return event

    def _subscribe(self, user=None, to=None, *, ago=timedelta(days=60)):
        subscription = AlertSubscription.objects.create(
            user=user or self.user, source=to
        )
        AlertSubscription.objects.filter(pk=subscription.pk).update(
            created_at=timezone.now() - ago
        )
        return subscription

    def _follow(self, document, user=None, *, ago=timedelta(days=60)):
        entry = WatchlistEntry.objects.create(user=user or self.user, document=document)
        WatchlistEntry.objects.filter(pk=entry.pk).update(
            created_at=timezone.now() - ago
        )
        return entry


class DigestTests(AlertTestCase):
    def test_one_document_makes_one_email_with_its_details(self):
        self._subscribe(to=self.nbe)
        document = self._found(category="Directives").document

        self.assertEqual(process_alert_deliveries()["emails"], 1)

        [message] = mail.outbox
        self.assertEqual(message.to, ["reader@example.com"])
        self.assertEqual(
            message.subject, f"New from the {self.nbe.name}: Reserve requirement"
        )
        # Not signed again here: the signature changes with the second.
        stop = message.extra_headers["List-Unsubscribe"].strip("<>")
        self.assertEqual(user_from_token(stop.rstrip("/").split("/")[-1]), self.user)
        for text in (message.body, message.alternatives[0][0]):
            for part in (
                f"https://birrai.tech/documents/{document.pk}",
                document.source_url,
                "Directives",
                "Banks hold less in reserve.",
                stop,
                "https://birrai.tech/account",
            ):
                self.assertIn(part, text)
        self.assertEqual(
            message.extra_headers["List-Unsubscribe-Post"], "List-Unsubscribe=One-Click"
        )
        delivery = AlertDelivery.objects.get()
        self.assertEqual(delivery.status, AlertDelivery.Status.SENT)
        self.assertIsNotNone(delivery.sent_at)

    def test_many_documents_still_make_one_email(self):
        self._subscribe()
        for n in range(MAX_DOCUMENTS + 3):
            self._found(f"Notice {n}", source=self.esx if n % 2 else self.nbe)

        result = process_alert_deliveries()

        self.assertEqual((result["sent"], result["emails"]), (MAX_DOCUMENTS + 3, 1))
        [message] = mail.outbox
        names = " and ".join(sorted([self.esx.name, self.nbe.name]))
        self.assertEqual(
            message.subject, f"{MAX_DOCUMENTS + 3} new documents from the {names}"
        )
        self.assertEqual(message.body.count("Official file:"), MAX_DOCUMENTS)
        self.assertIn("3 more: https://birrai.tech/new", message.body)

    def test_everyone_gets_only_what_they_asked_for(self):
        other = _user("other")
        self._subscribe(to=self.nbe)
        self._subscribe(other, to=self.esx)
        _user("asked-for-nothing")
        self._found("From the bank")
        self._found("From the exchange", source=self.esx)

        process_alert_deliveries()

        self.assertEqual(
            {message.to[0]: message.subject for message in mail.outbox},
            {
                "reader@example.com": f"New from the {self.nbe.name}: From the bank",
                "other@example.com": f"New from the {self.esx.name}: From the exchange",
            },
        )

    def test_a_title_is_plain_text(self):
        self._subscribe()
        self._found("Fees & <b>charges</b>\nfor banks")

        process_alert_deliveries()

        [message] = mail.outbox
        self.assertTrue(message.subject.endswith("Fees & <b>charges</b> for banks"))
        self.assertIn("Fees & <b>charges</b>", message.body)
        self.assertIn("&lt;b&gt;", message.alternatives[0][0])


class NewsTests(AlertTestCase):
    """What counts as news."""

    def _titles(self) -> set[str]:
        process_alert_deliveries()
        return set(
            AlertDelivery.objects.values_list("event__document__title", flat=True)
        )

    def test_waits_until_the_document_has_been_read(self):
        self._subscribe()
        event = self._found("Read Here", summary=None, extracted_markdown=None)
        self.assertEqual(self._titles(), set())

        Document.objects.filter(pk=event.document_id).update(
            title="Fee schedule", summary="Trading fees.", extracted_markdown="Fees"
        )
        self.assertEqual(self._titles(), {"Fee schedule"})

    def test_does_not_wait_forever_for_a_summary(self):
        self._subscribe()
        self._found("A scan", summary="", age=timedelta(hours=7))
        self.assertEqual(self._titles(), {"A scan"})
        self.assertNotIn("None", mail.outbox[0].body)

    def test_old_and_repeated_files_are_not_news(self):
        self._subscribe()
        self._document("Reserve requirement", reference="SBB/84/2022")
        self._document("Bulletin", extracted_markdown="Same text")
        self._document("Annual report", extracted_markdown="Text of last year")

        long_ago = timezone.now().date() - timedelta(days=400)
        self._found("Issued long ago", publication_date=long_ago)
        self._found("The same law again", reference="SBB/84/2022")
        self._found("Bulletin", extracted_markdown="Same text")
        self._found("Known duplicate", doc_kind=Document.DocKind.DUPLICATE)
        self._found("Web page", doc_kind=Document.DocKind.HTML_PAGE)
        self._found("Annual report", extracted_markdown="Text of this year")
        self._found("No date", publication_date=None)

        self.assertEqual(self._titles(), {"Annual report", "No date"})

    def test_nothing_from_before_the_subscription_or_the_last_weeks(self):
        self._subscribe(ago=timedelta(days=5))
        self._found("Before", age=timedelta(days=6))
        self._found("After", age=timedelta(days=4))
        self.assertEqual(self._titles(), {"After"})

        self._subscribe(_user("other"), ago=timedelta(days=90))
        AlertDelivery.objects.all().delete()
        self._found("Settled", age=timedelta(days=40))
        self.assertNotIn("Settled", self._titles())


class FollowedLawTests(AlertTestCase):
    def setUp(self):
        super().setUp()
        self.law = self._document(
            "Share limits", reference="SBB/65/2017", publication_date=None
        )

    def test_a_change_to_a_followed_law_is_emailed_and_shown_on_the_site(self):
        self._follow(self.law)
        amendment = self._found("New share limits", repeals=["SBB/65/2017"]).document
        self._found("Something else")

        process_alert_deliveries()

        [message] = mail.outbox
        self.assertEqual(message.subject, "A law you follow has changed: Share limits")
        self.assertIn(f"https://birrai.tech/documents/{amendment.pk}", message.body)
        self.assertNotIn("Something else", message.body)
        event = AlertDelivery.objects.get(user=self.user).event
        self.assertEqual(event.event_type, AlertEvent.EventType.AMENDS_WATCHED)
        self.assertEqual(event.amended_document, self.law)

    def test_a_subscriber_reads_about_the_change_once(self):
        self._subscribe()
        self._follow(self.law)
        self._found("New share limits", amends=["SBB/65/2017"])
        self._found("Something else")

        self.assertEqual(process_alert_deliveries()["emails"], 1)

        [message] = mail.outbox
        self.assertEqual(message.body.count("New share limits"), 1)
        self.assertIn("Something else", message.body)

    def test_following_later_does_not_replay_a_change(self):
        self._follow(self.law, _user("earlier"), ago=timedelta(days=20))
        self._follow(self.law, ago=timedelta(days=1))
        self._found("New share limits", amends=["SBB/65/2017"], age=timedelta(days=10))

        process_alert_deliveries()

        self.assertEqual([m.to for m in mail.outbox], [["earlier@example.com"]])

    def test_a_law_nobody_follows_records_nothing(self):
        self._found("New share limits", amends=["SBB/65/2017"])
        process_alert_deliveries()
        self.assertFalse(
            AlertEvent.objects.filter(event_type="amends_watched").exists()
        )


class OutboxTests(AlertTestCase):
    def setUp(self):
        super().setUp()
        self.subscription = self._subscribe()

    def test_a_second_run_sends_nothing(self):
        self._found()
        self.assertEqual(process_alert_deliveries()["emails"], 1)
        again = process_alert_deliveries()
        self.assertEqual((again["created"], again["emails"]), (0, 0))
        self.assertEqual(len(mail.outbox), 1)

    def test_a_new_person_is_added_to_an_event_already_sent(self):
        self._found()
        process_alert_deliveries()
        self._subscribe(_user("other"))
        self.assertEqual(process_alert_deliveries()["created"], 1)
        self.assertEqual(mail.outbox[-1].to, ["other@example.com"])

    def test_a_failed_email_is_sent_by_the_next_run_and_blocks_nobody(self):
        self._subscribe(_user("other"))
        self._found()

        def fail_for_reader(to_email, rendered):
            if to_email == "reader@example.com":
                raise RuntimeError("smtp down")

        with patch(SEND, side_effect=fail_for_reader):
            result = process_alert_deliveries()

        self.assertEqual((result["sent"], result["failed"]), (1, 1))
        delivery = AlertDelivery.objects.get(user=self.user)
        self.assertEqual(delivery.status, AlertDelivery.Status.FAILED)
        self.assertIn("smtp down", delivery.error)

        self.assertEqual(process_alert_deliveries()["emails"], 1)
        delivery.refresh_from_db()
        self.assertEqual(delivery.status, AlertDelivery.Status.SENT)
        self.assertEqual(delivery.error, "")

    def test_an_overlapping_run_cannot_send_what_is_being_sent(self):
        self._found()
        inner = []

        def overlap(*args):
            inner.append(process_alert_deliveries())

        with patch(SEND, side_effect=overlap):
            result = process_alert_deliveries()

        self.assertEqual(result["emails"], 1)
        self.assertEqual([run["emails"] for run in inner], [0])

    def test_an_interrupted_run_leaves_nothing_stuck(self):
        self._found()
        with patch(SEND, side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                process_alert_deliveries()
        self.assertEqual(
            AlertDelivery.objects.get().status, AlertDelivery.Status.PENDING
        )
        self.assertEqual(process_alert_deliveries()["emails"], 1)

    def test_what_someone_no_longer_wants_is_dropped(self):
        law = self._document("Share limits", reference="SBB/65/2017")
        entry = self._follow(law)
        self._found("New share limits", amends=["SBB/65/2017"])
        with patch(SEND, side_effect=RuntimeError("smtp down")):
            self.assertEqual(process_alert_deliveries()["failed"], 2)

        entry.delete()
        self.subscription.delete()
        result = process_alert_deliveries()

        self.assertEqual((result["dropped"], result["emails"]), (2, 0))
        self.assertFalse(AlertDelivery.objects.exists())
