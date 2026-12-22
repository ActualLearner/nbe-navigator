"""Fix the documents registered on the bank's former development host.

nbe.gov.et linked some files on ebn.unravelplc.com, a host that no longer
exists. Every file is at the same path on nbe.gov.et. Where that address is
already registered the row is a duplicate; otherwise the row moves to it.
"""

from urllib.parse import urlsplit

from django.db import migrations, models

DEAD_HOST = "ebn.unravelplc.com"


def fix_addresses(apps, schema_editor):
    Document = apps.get_model("documents", "Document")
    rows = Document.objects.filter(source_url__contains=f"://{DEAD_HOST}/")
    for pk, url in list(rows.values_list("pk", "source_url")):
        address = urlsplit(url)._replace(scheme="https", netloc="nbe.gov.et")
        current = address.geturl()
        with_www = address._replace(netloc="www.nbe.gov.et").geturl()
        row = Document.objects.filter(pk=pk)
        if Document.objects.filter(source_url__in=[current, with_www]).exists():
            row.update(doc_kind="duplicate")
        else:
            row.update(source_url=current, fetch_failures=0, next_fetch_at=None)


def list_duplicates_again(apps, schema_editor):
    Document = apps.get_model("documents", "Document")
    Document.objects.filter(doc_kind="duplicate").update(doc_kind="file")


class Migration(migrations.Migration):
    dependencies = [("documents", "0016_document_ocr_at")]

    operations = [
        migrations.AlterField(
            model_name="document",
            name="doc_kind",
            field=models.CharField(
                choices=[
                    ("file", "File"),
                    ("html_page", "HTML page"),
                    ("duplicate", "Duplicate"),
                ],
                default="file",
                max_length=20,
            ),
        ),
        migrations.RunPython(fix_addresses, list_duplicates_again),
    ]
