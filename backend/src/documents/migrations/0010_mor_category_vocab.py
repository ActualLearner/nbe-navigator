from django.db import migrations

MOR_SLUG = "mor"


def seed_vocab(apps, schema_editor):
    Source = apps.get_model("documents", "Source")
    from documents.connectors.mor import MOR_CATEGORY_VOCAB

    updated = Source.objects.filter(slug=MOR_SLUG).update(
        category_vocab=MOR_CATEGORY_VOCAB
    )
    if not updated:
        raise RuntimeError(
            f"Source row {MOR_SLUG!r} missing — the 0005 source seeding "
            "must run before this migration."
        )


def remove_vocab(apps, schema_editor):
    Source = apps.get_model("documents", "Source")
    Source.objects.filter(slug=MOR_SLUG).update(category_vocab=[])


class Migration(migrations.Migration):
    dependencies = [
        ("documents", "0009_esx_category_vocab"),
    ]

    operations = [
        migrations.RunPython(seed_vocab, remove_vocab),
    ]
