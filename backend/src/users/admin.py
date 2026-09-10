from django.contrib import admin

from .models import User


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = (
        "email",
        "full_name",
        "organization",
        "tier",
        "preferred_home",
        "last_seen_at",
    )
    search_fields = ("email", "full_name", "organization", "supabase_id")
    list_filter = ("tier", "preferred_home", "created_at")
    readonly_fields = ("supabase_id", "created_at", "last_seen_at")
