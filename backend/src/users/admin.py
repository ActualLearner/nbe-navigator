from django.contrib import admin

from .models import User


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = (
        "email",
        "full_name",
        "organization",
        "is_guest",
        "preferred_home",
        "last_seen_at",
    )
    search_fields = ("email", "full_name", "organization", "public_id")
    list_filter = ("is_guest", "preferred_home", "created_at")
    readonly_fields = ("public_id", "created_at", "last_seen_at")
