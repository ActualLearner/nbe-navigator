from django.db import migrations, models
from django.db.models import Count


def backfill_guest_message_counts(apps, schema_editor):
    User = apps.get_model("users", "User")
    ChatMessage = apps.get_model("chat", "ChatMessage")
    counts = (
        ChatMessage.objects.filter(role="ai", session__user__isnull=False)
        .values("session__user_id")
        .annotate(total=Count("id"))
    )
    for row in counts.iterator():
        User.objects.filter(pk=row["session__user_id"]).update(
            guest_messages_used=row["total"]
        )


class Migration(migrations.Migration):
    dependencies = [
        ("chat", "0008_chattransfertoken"),
        ("users", "0003_user_tier"),
    ]

    operations = [
        migrations.AddField(
            model_name="user",
            name="guest_messages_used",
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.RunPython(
            backfill_guest_message_counts,
            migrations.RunPython.noop,
        ),
    ]
