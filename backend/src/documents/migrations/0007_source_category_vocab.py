from django.db import migrations, models
from documents.connectors.nbe import NBE_CATEGORY_VOCAB


def seed_nbe_category_vocab(apps, schema_editor):
    Source = apps.get_model("documents", "Source")
    Source.objects.update_or_create(
        slug="nbe",
        defaults={"category_vocab": list(NBE_CATEGORY_VOCAB)},
    )


class Migration(migrations.Migration):

    dependencies = [
        ("documents", "0006_harvestrun"),
    ]

    operations = [
        migrations.AddField(
            model_name="source",
            name="category_vocab",
            field=models.JSONField(blank=True, default=list),
        ),
        migrations.RunPython(
            seed_nbe_category_vocab,
            migrations.RunPython.noop,
        ),
    ]
