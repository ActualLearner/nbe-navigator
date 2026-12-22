"""Stop using two columns; 0005 drops them in the next release.

The release before this one still runs while this migration does, and it reads and
writes both columns. So they stay in the table, optional, until it is gone.
"""

from django.db import migrations, models


def delete_page_updates(apps, schema_editor):
    """Changes of web pages, which alerts no longer record or send."""
    AlertEvent = apps.get_model("alerts", "AlertEvent")
    AlertEvent.objects.filter(event_type="updated_in_source").delete()


class Migration(migrations.Migration):
    dependencies = [("alerts", "0003_delivery_sending_status")]

    operations = [
        migrations.RemoveConstraint(
            model_name="alertevent", name="alerts_event_unique_source_doc_hash_type"
        ),
        migrations.RemoveIndex(model_name="alertevent", name="alerts_event_hash_idx"),
        migrations.AlterField(
            model_name="alertevent",
            name="event_type",
            field=models.CharField(
                choices=[
                    ("new_in_source", "New in Source"),
                    ("amends_watched", "Amends Watched Document"),
                ],
                default="new_in_source",
                max_length=32,
            ),
        ),
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.RunSQL(
                    sql="""
                    ALTER TABLE alerts_alertevent
                        ALTER COLUMN content_hash SET DEFAULT '';
                    ALTER TABLE alerts_alertsubscription
                        ALTER COLUMN unsubscribe_token DROP NOT NULL;
                    """,
                    reverse_sql=migrations.RunSQL.noop,
                )
            ],
            state_operations=[
                migrations.RemoveField(
                    model_name="alertevent", name="content_hash"
                ),
                migrations.RemoveField(
                    model_name="alertsubscription", name="unsubscribe_token"
                ),
            ],
        ),
        # Last: Postgres refuses to alter a table with deletes still to be checked.
        migrations.RunPython(delete_page_updates, migrations.RunPython.noop),
    ]
