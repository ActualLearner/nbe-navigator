"""Drop the two columns that the code stopped using in 0004."""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("alerts", "0004_forget_unused_columns")]

    operations = [
        migrations.RunSQL(
            sql="""
            ALTER TABLE alerts_alertevent DROP COLUMN IF EXISTS content_hash;
            ALTER TABLE alerts_alertsubscription DROP COLUMN IF EXISTS unsubscribe_token;
            """,
            # Back to what 0004 left: both present, optional and unused.
            reverse_sql="""
            ALTER TABLE alerts_alertevent
                ADD COLUMN content_hash varchar(64) NOT NULL DEFAULT '';
            ALTER TABLE alerts_alertsubscription
                ADD COLUMN unsubscribe_token varchar(64) UNIQUE;
            """,
        )
    ]
