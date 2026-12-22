from documents.tests.factories import create_document
from documents.tests.migration_case import MigrationTestCase
from users.models import User


class ForgetUnusedColumnsTests(MigrationTestCase):
    migrate_from = [("alerts", "0003_delivery_sending_status")]
    migrate_to = [("alerts", "0004_forget_unused_columns")]

    def test_old_and_new_code_both_write_the_tables(self):
        """The old release still runs while the new one migrates."""
        old = self._migrate(self.migrate_from)
        user = User.objects.create(email="reader@example.com")
        document = create_document(embedded=False)
        event = {"source_id": document.source_id, "document_id": document.pk}
        OldEvent = old.get_model("alerts", "AlertEvent")
        update = OldEvent.objects.create(
            **event, event_type="updated_in_source", content_hash="abc"
        )
        old.get_model("alerts", "AlertDelivery").objects.create(
            event=update, user_id=user.pk
        )

        new = self._migrate(self.migrate_to)

        NewEvent = new.get_model("alerts", "AlertEvent")
        self.assertFalse(NewEvent.objects.exists())
        OldEvent.objects.create(**event)
        other = create_document(source_url="https://nbe.gov.et/other.pdf")
        NewEvent.objects.create(source_id=other.source_id, document_id=other.pk)
        Subscription = "alerts", "AlertSubscription"
        old.get_model(*Subscription).objects.create(
            user_id=user.pk, source_id=document.source_id
        )
        new.get_model(*Subscription).objects.create(user_id=user.pk)

        self.assertEqual(NewEvent.objects.count(), 2)
        self.assertEqual(new.get_model(*Subscription).objects.count(), 2)
