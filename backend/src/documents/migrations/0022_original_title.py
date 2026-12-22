"""Room for the institution's own title, and no false dates on newspapers.

The ministry's "printed date" of a newspaper is the day it was uploaded: issue 75 of
2007 E.C. (2014/15) was dated May 2026, above every tax law.
"""

from django.db import migrations, models


def clear_upload_dates(apps, schema_editor):
    Document = apps.get_model("documents", "Document")
    Document.objects.filter(source__slug="mor", category="Gazette").update(
        publication_date=None, upload_year=None, upload_month=None
    )


class Migration(migrations.Migration):
    dependencies = [("documents", "0021_readable_titles")]

    operations = [
        migrations.AddField(
            model_name="document",
            name="original_title",
            field=models.CharField(
                blank=True, db_default="", default="", max_length=500
            ),
        ),
        migrations.RunPython(clear_upload_dates, migrations.RunPython.noop),
    ]
