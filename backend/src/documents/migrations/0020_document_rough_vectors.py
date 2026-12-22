from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("documents", "0019_law_references")]

    operations = [
        migrations.AddField(
            model_name="document",
            name="rough_vectors",
            field=models.BooleanField(db_default=False, default=False),
        ),
    ]
