
from rest_framework import serializers

from .models import Feedback, Notification


class NotificationSerializer(serializers.ModelSerializer):

    class Meta:
        model = Notification
        fields = [
            "id",
            "application",
            "notification_type",
            "title",
            "message",
            "event_key",
            "read_at",
            "email_sent_at",
            "created_at",
        ]

        read_only_fields = fields


class FeedbackSerializer(serializers.ModelSerializer):
    submitter = serializers.SerializerMethodField()

    class Meta:
        model = Feedback
        fields = [
            "id",
            "submitter",
            "message",
            "admin_reply",
            "created_at",
            "replied_at",
        ]

        read_only_fields = [
            "id",
            "submitter",
            "admin_reply",
            "created_at",
            "replied_at",
        ]

    def get_submitter(self, obj):
        if obj.user:
            return obj.user.username

        return "Unknown User"
