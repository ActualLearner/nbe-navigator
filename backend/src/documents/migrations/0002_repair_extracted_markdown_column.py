from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("documents", "0001_initial"),
    ]

    operations = [
        migrations.RunSQL(
            sql="""
                ALTER TABLE documents_document
                ADD COLUMN IF NOT EXISTS extracted_markdown text;
            """,
            reverse_sql=migrations.RunSQL.noop,
        ),
    ]