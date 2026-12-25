"""Two test pages were read as documents on 2026-12-23. Without their text they are
not listed."""

from django.db import migrations


def forget(apps, schema_editor):
    apps.get_model("documents", "Document").objects.filter(
        source__slug="mor",
        source_url__contains="/Plans/",
        source_url__endswith=".html",
        title__startswith="ZX837",
    ).update(extracted_markdown=None, summary=None)


class Migration(migrations.Migration):
    dependencies = [("documents", "0024_titles_without_capitals")]

    operations = [migrations.RunPython(forget, migrations.RunPython.noop)]
