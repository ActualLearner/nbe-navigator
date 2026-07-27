from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("documents", "0003_saveddocument"),
    ]

    operations = [
        migrations.AddField(
            model_name="document",
            name="publication_date",
            field=models.DateField(blank=True, null=True),
        ),
    ]
