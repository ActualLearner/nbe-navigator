import math
import statistics
from datetime import timedelta

from django.contrib import admin
from django.db.models import Count
from django.db.models.functions import TruncDate
from django.template.response import TemplateResponse
from django.urls import path
from django.utils import timezone

from .models import ChatMessage, ChatSession

USAGE_OVERVIEW_DAYS = 14


def _percentiles(values: list) -> tuple:
    """Return (median, p90) of non-NULL duration values, or (None, None).

    Computed in Python rather than SQL so the view runs on every backend
    (SQLite in CI, Postgres in production). Median is statistics.median.
    p90 uses the nearest-rank definition — sorted index ceil(0.9 * n) - 1 —
    which is trivially portable across backends and never invents a value
    that wasn't actually measured (unlike interpolated percentiles).
    """
    if not values:
        return None, None
    ordered = sorted(values)
    median = statistics.median(ordered)
    rank = max(math.ceil(len(ordered) * 0.9) - 1, 0)
    return median, ordered[rank]


def _format_ms(ms) -> str:
    """Render a millisecond value compactly for the overview table."""
    if ms is None:
        return "—"
    seconds = ms / 1000
    if seconds >= 10:
        return f"{seconds:.0f}s"
    if seconds >= 1:
        return f"{seconds:.1f}s"
    return f"{ms:.0f}ms"


class ChatMessageInline(admin.TabularInline):
    model = ChatMessage
    fields = ("role", "content", "feedback", "duration_ms", "created_at")
    readonly_fields = ("role", "content", "feedback", "duration_ms", "created_at")
    extra = 0
    ordering = ("created_at",)


@admin.register(ChatSession)
class ChatSessionAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "user", "message_count", "created_at")
    list_filter = ("user",)
    readonly_fields = ("id", "created_at")
    search_fields = ("id", "name", "user__email", "user__supabase_id")
    ordering = ("-created_at",)
    inlines = (ChatMessageInline,)
    raw_id_fields = ("user",)
    change_list_template = "admin/chat/chatsession_change_list.html"

    def message_count(self, obj):
        return obj.messages.count()

    message_count.short_description = "Messages"

    def get_urls(self):
        urls = super().get_urls()
        custom = [
            path(
                "usage-overview/",
                self.admin_site.admin_view(self.usage_overview),
                name="usage-overview",
            ),
        ]
        return custom + urls

    def usage_overview(self, request):
        context = dict(
            self.admin_site.each_context(request),
            title="Usage overview",
            **self._usage_stats(),
        )
        return TemplateResponse(request, "admin/chat/usage_overview.html", context)

    def _usage_stats(self):
        # ── Per-day activity over the trailing window ────────────────────────
        window_start = (
            timezone.now() - timedelta(days=USAGE_OVERVIEW_DAYS - 1)
        ).replace(hour=0, minute=0, second=0, microsecond=0)
        per_day = (
            ChatMessage.objects.filter(created_at__gte=window_start)
            .annotate(day=TruncDate("created_at"))
            .values("day")
            .annotate(
                message_count=Count("id"),
                user_count=Count("session__user", distinct=True),
            )
            .order_by("day")
        )
        counts_by_day = {row["day"]: row for row in per_day}
        days = []
        for offset in range(USAGE_OVERVIEW_DAYS):
            day = (window_start + timedelta(days=offset)).date()
            row = counts_by_day.get(day)
            days.append(
                {
                    "day": day,
                    "message_count": row["message_count"] if row else 0,
                    "user_count": row["user_count"] if row else 0,
                }
            )

        # ── All-time totals ──────────────────────────────────────────────────
        ai_messages = ChatMessage.objects.filter(role=ChatMessage.Role.AI)
        ai_total = ai_messages.count()
        cited_total = ai_messages.exclude(source_urls=[]).count()

        median, p90 = _percentiles(
            list(
                ChatMessage.objects.exclude(duration_ms=None).values_list(
                    "duration_ms", flat=True
                )
            )
        )

        return {
            "days": days,
            "total_sessions": ChatSession.objects.count(),
            "total_messages": ChatMessage.objects.count(),
            "feedback_up": ChatMessage.objects.filter(
                feedback=ChatMessage.Feedback.UP
            ).count(),
            "feedback_down": ChatMessage.objects.filter(
                feedback=ChatMessage.Feedback.DOWN
            ).count(),
            "citation_percent": (
                round(cited_total / ai_total * 100, 1) if ai_total else None
            ),
            "median_duration_display": _format_ms(median),
            "p90_duration_display": _format_ms(p90),
        }


@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "session",
        "role",
        "short_content",
        "feedback",
        "duration_ms",
        "created_at",
    )
    list_filter = ("role", "feedback")
    search_fields = ("content", "session__id", "session__user__email")
    ordering = ("-created_at",)

    def short_content(self, obj):
        return obj.content[:80]

    short_content.short_description = "Content"
