"""Correct the stored titles that are link texts, such as "Read Here".

The harvest titles what it finds this way since 2026-12-22, but it reaches a document
again only when the institution's site answers.
"""

from django.db import migrations

from documents.services.titles import readable_title


def correct_titles(apps, schema_editor):
    Document = apps.get_model("documents", "Document")
    rows = Document.objects.values_list("pk", "title", "filename")
    for pk, title, filename in list(rows):
        better = readable_title(title, filename)[:255]
        if better and better != title:
            Document.objects.filter(pk=pk).update(title=better)


class Migration(migrations.Migration):
    dependencies = [("documents", "0020_document_rough_vectors")]

    operations = [migrations.RunPython(correct_titles, migrations.RunPython.noop)]
