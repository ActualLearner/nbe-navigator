from django.db import migrations

ECMA_SLUG = "ecma"


def seed_vocab(apps, schema_editor):
    Source = apps.get_model("documents", "Source")
    from documents.connectors.ecma import ECMA_CATEGORY_VOCAB

    updated = Source.objects.filter(slug=ECMA_SLUG).update(
        category_vocab=list(ECMA_CATEGORY_VOCAB)
    )
    if not updated:
        raise RuntimeError(
            f"Source row {ECMA_SLUG!r} missing — the 0005 source seeding "
            "must run before this migration."
        )


def remove_vocab(apps, schema_editor):
    Source = apps.get_model("documents", "Source")
    Source.objects.filter(slug=ECMA_SLUG).update(category_vocab=[])


class Migration(migrations.Migration):
    dependencies = [
        ("documents", "0010_mor_category_vocab"),
    ]

    operations = [
        migrations.RunPython(seed_vocab, remove_vocab),
    ]
