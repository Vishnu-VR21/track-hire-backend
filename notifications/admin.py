
from django.contrib import admin

from .models import Feedback, Notification


@admin.register(Feedback)
class FeedbackAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "submitter",
        "created_at",
        "replied_at",
    )

    search_fields = (
        "message",
        "admin_reply",
        "user__username",
    )

    list_filter = ("created_at", "replied_at")
    readonly_fields = ("user", "message", "created_at")

    def submitter(self, obj):
        return obj.user.username if obj.user else "Unknown User"

    submitter.short_description = "Submitted By"


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "user",
        "notification_type",
        "title",
        "created_at",
        "email_sent_at",
    )

    search_fields = ("user__username", "title", "message")
    list_filter = ("notification_type", "created_at")
    readonly_fields = ("created_at", "email_sent_at")
