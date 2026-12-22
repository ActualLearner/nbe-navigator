"""Give the stored titles in capitals the case that new ones get since 2026-12-22."""

from django.db import migrations

from documents.services.titles import readable_title


def correct_titles(apps, schema_editor):
    Document = apps.get_model("documents", "Document")
    for document in Document.objects.only("title", "filename").iterator():
        better = readable_title(document.title, document.filename)[:255]
        if better and better != document.title:
            Document.objects.filter(pk=document.pk).update(title=better)


class Migration(migrations.Migration):
    dependencies = [("documents", "0023_reread_thin_texts")]

    operations = [migrations.RunPython(correct_titles, migrations.RunPython.noop)]
