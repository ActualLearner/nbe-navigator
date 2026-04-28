from django.contrib import admin
from .models import ChatMessage, ChatSession


class ChatMessageInline(admin.TabularInline):
    model = ChatMessage
    fields = ("role", "content", "created_at")
    readonly_fields = ("role", "content", "created_at")
    extra = 0
    ordering = ("created_at",)


@admin.register(ChatSession)
class ChatSessionAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "message_count", "created_at")
    readonly_fields = ("id", "created_at")
    search_fields = ("id", "name")
    ordering = ("-created_at",)
    inlines = (ChatMessageInline,)

    def message_count(self, obj):
        return obj.messages.count()

    message_count.short_description = "Messages"


@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = ("id", "session", "role", "short_content", "created_at")
    list_filter = ("role",)
    search_fields = ("content", "session__id")
    ordering = ("-created_at",)

    def short_content(self, obj):
        return obj.content[:80]

    short_content.short_description = "Content"
