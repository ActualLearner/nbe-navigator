import uuid
from urllib.parse import urlsplit

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from alerts.models import AlertSubscription, WatchlistEntry
from alerts.services.mailer import unsubscribe_url
from documents.tests.factories import create_document, source
from users.models import User

ONE_CLICK = {"List-Unsubscribe": "One-Click"}


def _user(name: str) -> User:
    return User.objects.create(public_id=uuid.uuid4(), email=f"{name}@example.com")


@override_settings(SITE_URL="https://site.example", BACKEND_URL="https://api.example")
class UnsubscribeTests(TestCase):
    def setUp(self):
        self.client = APIClient(enforce_csrf_checks=True)
        self.user = _user("bye")
        AlertSubscription.objects.create(user=self.user, source=source("nbe"))
        AlertSubscription.objects.create(user=self.user)
        WatchlistEntry.objects.create(user=self.user, document=create_document())
        url = urlsplit(unsubscribe_url(self.user))
        self.assertEqual(url.netloc, "api.example")
        self.path = url.path

    def _still_gets_emails(self, user) -> bool:
        return (
            AlertSubscription.objects.filter(user=user).exists()
            or WatchlistEntry.objects.filter(user=user).exists()
        )

    def test_opening_the_link_changes_nothing_and_shows_a_button(self):
        response = self.client.get(self.path)

        self.assertContains(response, "Stop all emails")
        self.assertContains(response, 'name="List-Unsubscribe" value="One-Click"')
        self.assertTrue(self._still_gets_emails(self.user))

    def test_the_button_stops_everything_for_this_person_only(self):
        stays = _user("stays")
        AlertSubscription.objects.create(user=stays)

        response = self.client.post(self.path, ONE_CLICK)

        self.assertContains(response, "unsubscribed")
        self.assertContains(response, "https://site.example/account")
        self.assertFalse(self._still_gets_emails(self.user))
        self.assertTrue(self._still_gets_emails(stays))
        self.assertEqual(self.client.post(self.path, ONE_CLICK).status_code, 200)

    def test_a_mail_program_can_send_the_request_itself(self):
        response = self.client.post(
            self.path,
            "List-Unsubscribe=One-Click",
            content_type="application/x-www-form-urlencoded",
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(self._still_gets_emails(self.user))

    def test_other_requests_and_forged_links_do_nothing(self):
        self.assertEqual(self.client.post(self.path, {}).status_code, 400)
        forged = f"{self.path.rstrip('/')}x/"
        self.assertEqual(self.client.post(forged, ONE_CLICK).status_code, 404)
        self.assertContains(
            self.client.get(forged), "This link isn't valid", status_code=404
        )
        self.assertTrue(self._still_gets_emails(self.user))
