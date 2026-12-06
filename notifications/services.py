
from django.db import transaction
from django.utils import timezone
from django.utils.html import format_html

from .email_service import send_email
from .models import Notification


def create_notification(
    *,
    user,
    notification_type,
    title,
    message,
    event_key,
    application=None,
    send_email_notification=False,
):
    """
    Create an in-app notification and optionally send an email.

    Duplicate event keys for the same user will not create
    duplicate notifications.

    Failed email attempts leave email_sent_at empty.
    """

    if application and application.user_id != user.id:
        raise ValueError(
            "Application must belong to the notification recipient."
        )

    with transaction.atomic():
        notification, created = Notification.objects.get_or_create(
            user=user,
            event_key=event_key,
            defaults={
                "application": application,
                "notification_type": notification_type,
                "title": title,
                "message": message,
            },
        )

    # Do not send another email if this event was already emailed.
    if not send_email_notification or notification.email_sent_at:
        return notification

    # Send only to the TrackHire user's registered email.
    email_html = format_html(
        "<h2>{}</h2><p>{}</p>",
        notification.title,
        notification.message,
    )

    response = send_email(
        to_email=user.email,
        subject=notification.title,
        html_content=str(email_html),
        text_content=notification.message,
    )

    # Record the timestamp only when Resend accepts the request.
    if response is not None:
        notification.email_sent_at = timezone.now()
        notification.save(update_fields=["email_sent_at"])

    return notification
