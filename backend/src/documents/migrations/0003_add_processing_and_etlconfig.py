from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("documents", "0002_htmldocument_remove_document_extracted_text_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="document",
            name="processing_by",
            field=models.CharField(max_length=64, null=True, blank=True),
        ),
        migrations.AddField(
            model_name="document",
            name="processing_started_at",
            field=models.DateTimeField(null=True, blank=True),
        ),
        migrations.CreateModel(
            name="ETLConfig",
            fields=[
                ("key", models.CharField(max_length=255, primary_key=True, serialize=False)),
                ("value", models.JSONField()),
            ],
        ),
    ]
