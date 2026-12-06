from django.conf import settings
from django.db import models


class Notification(models.Model):

    class NotificationType(models.TextChoices):
        APPLICATION_FOLLOWUP = "APPLICATION_FOLLOWUP", "Application Follow-up"
        INTERVIEW_REMINDER = "INTERVIEW_REMINDER", "Interview Reminder"
        INTERVIEW_FOLLOWUP = "INTERVIEW_FOLLOWUP", "Interview Follow-up"
        APPLICATION_ABANDONED = "APPLICATION_ABANDONED", "Application Abandoned"
        ADMIN_ANNOUNCEMENT = "ADMIN_ANNOUNCEMENT", "Admin Announcement"
        ACCOUNT_DELETION_WARNING = (
            "ACCOUNT_DELETION_WARNING",
            "Account Deletion Warning",
        )
        FEEDBACK_REPLY = "FEEDBACK_REPLY", "Feedback Reply"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )

    application = models.ForeignKey(
        "applications.Application",
        on_delete=models.CASCADE,
        related_name="notifications",
        null=True,
        blank=True,
    )

    notification_type = models.CharField(
        max_length=40,
        choices=NotificationType.choices,
    )

    title = models.CharField(max_length=255)
    message = models.TextField()

    event_key = models.CharField(max_length=255)

    read_at = models.DateTimeField(null=True, blank=True)
    email_sent_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "event_key"],
                name="unique_notification_event_per_user",
            )
        ]
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.title} - {self.user.username}"



class Feedback(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="feedback",
    )

    message = models.TextField()

    admin_reply = models.TextField(
        blank=True,
        default="",
    )

    created_at = models.DateTimeField(auto_now_add=True)

    replied_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        username = self.user.username if self.user else "Unknown User"
        return f"Feedback from {username}"
