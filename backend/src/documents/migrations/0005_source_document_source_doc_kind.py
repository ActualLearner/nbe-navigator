import django.db.models.deletion
from django.db import migrations, models

SOURCE_SEEDS = [
    {
        "slug": "nbe",
        "name": "National Bank of Ethiopia",
        "institution": "National Bank of Ethiopia",
        "homepage_url": "https://nbe.gov.et/",
    },
    {
        "slug": "esx",
        "name": "Ethiopian Securities Exchange",
        "institution": "Ethiopian Securities Exchange",
        "homepage_url": "https://esx.et/",
    },
    {
        "slug": "ecma",
        "name": "Ethiopian Capital Market Authority",
        "institution": "Ethiopian Capital Market Authority",
        "homepage_url": "https://ecma.gov.et/",
    },
    {
        "slug": "mor",
        "name": "Ministry of Revenue",
        "institution": "Ministry of Revenue",
        "homepage_url": "https://www.mor.gov.et/",
    },
]


def seed_sources_and_backfill_documents(apps, schema_editor):
    Source = apps.get_model("documents", "Source")
    Document = apps.get_model("documents", "Document")

    for seed in SOURCE_SEEDS:
        slug = seed["slug"]
        defaults = {key: value for key, value in seed.items() if key != "slug"}
        defaults["active"] = True
        Source.objects.update_or_create(slug=slug, defaults=defaults)

    nbe = Source.objects.get(slug="nbe")
    Document.objects.filter(source__isnull=True).update(
        source=nbe,
        doc_kind="file",
    )


class Migration(migrations.Migration):

    dependencies = [
        ("documents", "0004_document_publication_date"),
    ]

    operations = [
        migrations.CreateModel(
            name="Source",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("slug", models.SlugField(max_length=32, unique=True)),
                ("name", models.CharField(max_length=255)),
                ("institution", models.CharField(max_length=255)),
                ("homepage_url", models.URLField(max_length=1000)),
                ("active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={
                "ordering": ["slug"],
            },
        ),
        migrations.AddField(
            model_name="document",
            name="doc_kind",
            field=models.CharField(
                choices=[("file", "File"), ("html_page", "HTML page")],
                default="file",
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="document",
            name="source",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="documents",
                to="documents.source",
            ),
        ),
        migrations.RunPython(
            seed_sources_and_backfill_documents,
            migrations.RunPython.noop,
        ),
        migrations.AlterField(
            model_name="document",
            name="source",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="documents",
                to="documents.source",
            ),
        ),
    ]
