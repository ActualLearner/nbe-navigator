from django.db import migrations
from documents.connectors.esx import ESX_CATEGORY_VOCAB


def seed_esx_category_vocab(apps, schema_editor):
    Source = apps.get_model("documents", "Source")
    Source.objects.update_or_create(
        slug="esx",
        defaults={"category_vocab": list(ESX_CATEGORY_VOCAB)},
    )


class Migration(migrations.Migration):

    dependencies = [
        ("documents", "0008_document_content_hash"),
    ]

    operations = [
        migrations.RunPython(
            seed_esx_category_vocab,
            migrations.RunPython.noop,
        ),
    ]
