from datetime import timezone

from django.db import migrations, models


def _flush_deferred_checks(schema_editor):
    # PostgreSQL defers FK checks to commit. Rows written here would leave
    # pending trigger events, and the AddConstraint that follows in the same
    # transaction fails with "cannot ALTER TABLE ... pending trigger events".
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")


def separate_windows(apps, schema_editor):
    Counter = apps.get_model("chat", "RateLimitCounter")
    counters = Counter.objects.using(schema_editor.connection.alias)
    for counter in counters.filter(window_kind="per_day").iterator():
        start = counter.window_start.astimezone(timezone.utc)
        if start.hour == 0 and start.minute == 0:
            # Legacy midnight rows combined both windows. Their exact split
            # cannot be recovered; retain usage conservatively in both. The
            # copied burst counter expires at the next UTC minute as usual.
            counters.create(
                user_id=counter.user_id,
                action=counter.action,
                window_start=counter.window_start,
                window_kind="per_minute",
                count=counter.count,
            )
        else:
            counters.filter(pk=counter.pk).update(window_kind="per_minute")
    _flush_deferred_checks(schema_editor)


def combine_windows(apps, schema_editor):
    Counter = apps.get_model("chat", "RateLimitCounter")
    counters = Counter.objects.using(schema_editor.connection.alias)
    for counter in counters.filter(window_kind="per_minute").iterator():
        daily = counters.filter(
            user_id=counter.user_id,
            action=counter.action,
            window_start=counter.window_start,
            window_kind="per_day",
        ).first()
        if daily:
            # A rollback restores the legacy identity without resetting usage.
            counters.filter(pk=daily.pk).update(count=max(daily.count, counter.count))
            counters.filter(pk=counter.pk).delete()
    _flush_deferred_checks(schema_editor)


class Migration(migrations.Migration):
    dependencies = [("chat", "0008_chattransfertoken")]

    operations = [
        migrations.AddField(
            model_name="ratelimitcounter",
            name="window_kind",
            field=models.CharField(
                choices=[("per_day", "Per day"), ("per_minute", "Per minute")],
                default="per_day",
                max_length=10,
            ),
            preserve_default=False,
        ),
        migrations.RemoveConstraint(
            model_name="ratelimitcounter",
            name="chat_ratelimit_unique_user_action_window",
        ),
        migrations.RunPython(separate_windows, combine_windows),
        migrations.AddConstraint(
            model_name="ratelimitcounter",
            constraint=models.UniqueConstraint(
                fields=("user", "action", "window_kind", "window_start"),
                name="chat_ratelimit_unique_window",
            ),
        ),
        migrations.AddConstraint(
            model_name="ratelimitcounter",
            constraint=models.CheckConstraint(
                condition=models.Q(window_kind__in=["per_day", "per_minute"]),
                name="chat_ratelimit_valid_window_kind",
            ),
        ),
    ]
