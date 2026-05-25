from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("documents", "0002_repair_extracted_markdown_column"),
    ]

    operations = [
        migrations.RunSQL(
            sql="""
                ALTER TABLE documents_document
                ADD COLUMN IF NOT EXISTS extracted_markdown text;
                ALTER TABLE documents_document
                ADD COLUMN IF NOT EXISTS summary text;
            """,
            reverse_sql=migrations.RunSQL.noop,
        ),
    ]