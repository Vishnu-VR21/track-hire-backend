from django.utils import timezone

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
import uuid
from django.contrib.auth import get_user_model

from accounts.models import AccountDeletionRecord

from .models import *
from .serializers import *

from .services import create_notification

User = get_user_model()


def is_admin_user(user):
    return user.is_staff or user.is_superuser


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def notification_list(request):
    notifications = Notification.objects.filter(user=request.user).order_by(
        "-created_at"
    )

    serializer = NotificationSerializer(notifications, many=True)

    return Response(serializer.data, status=status.HTTP_200_OK)


@api_view(["PATCH"])
@permission_classes([IsAuthenticated])
def mark_notification_read(request, pk):
    try:
        notification = Notification.objects.get(
            pk=pk,
            user=request.user,
        )
    except Notification.DoesNotExist:
        return Response(
            {"error": "Notification not found."},
            status=status.HTTP_404_NOT_FOUND,
        )

    if notification.read_at is None:
        notification.read_at = timezone.now()
        notification.save(update_fields=["read_at"])

    return Response(
        {
            "message": "Notification marked as read.",
            "notification": NotificationSerializer(notification).data,
        },
        status=status.HTTP_200_OK,
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def mark_all_notifications_read(request):
    updated_count = Notification.objects.filter(
        user=request.user,
        read_at__isnull=True,
    ).update(read_at=timezone.now())

    return Response(
        {
            "message": "All notifications marked as read.",
            "updated_count": updated_count,
        },
        status=status.HTTP_200_OK,
    )


# USER: Submit feedback
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def submit_feedback(request):
    serializer = FeedbackSerializer(data=request.data)

    if not serializer.is_valid():
        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST,
        )

    feedback = serializer.save(user=request.user)

    return Response(
        {
            "message": "Your feedback has been submitted successfully.",
            "feedback": FeedbackSerializer(feedback).data,
        },
        status=status.HTTP_201_CREATED,
    )


# ADMIN: View feedback and account deletion records
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def admin_feedback_list(request):
    if not is_admin_user(request.user):
        return Response(
            {"error": "You do not have permission to access this resource."},
            status=status.HTTP_403_FORBIDDEN,
        )

    feedback = Feedback.objects.select_related("user").all()
    deletion_records = AccountDeletionRecord.objects.all()

    return Response(
        {
            "feedback": FeedbackSerializer(feedback, many=True).data,
            "account_deletions": [
                {
                    "id": record.id,
                    "username": record.username,
                    "reason": record.reason,
                    "deleted_at": record.deleted_at,
                }
                for record in deletion_records
            ],
        },
        status=status.HTTP_200_OK,
    )


# ADMIN: Reply to feedback
@api_view(["PATCH"])
@permission_classes([IsAuthenticated])
def admin_reply_feedback(request, pk):
    if not is_admin_user(request.user):
        return Response(
            {"error": "You do not have permission to perform this action."},
            status=status.HTTP_403_FORBIDDEN,
        )

    try:
        feedback = Feedback.objects.get(pk=pk)
    except Feedback.DoesNotExist:
        return Response(
            {"error": "Feedback not found."},
            status=status.HTTP_404_NOT_FOUND,
        )

    admin_reply = request.data.get("admin_reply")

    if feedback.admin_reply:
        return Response(
            {"error": "A reply has already been sent for this feedback."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if not isinstance(admin_reply, str) or not admin_reply.strip():
        return Response(
            {"error": "Admin reply cannot be empty."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    feedback.admin_reply = admin_reply.strip()
    feedback.replied_at = timezone.now()
    feedback.save(update_fields=["admin_reply", "replied_at"])

    # Notify the user only if their account still exists.
    if feedback.user is not None:
        create_notification(
            user=feedback.user,
            notification_type=Notification.NotificationType.FEEDBACK_REPLY,
            title="Admin replied to your feedback",
            message=feedback.admin_reply,
            event_key=f"feedback-reply-{feedback.id}-{uuid.uuid4()}",
            send_email_notification=False,
        )

    return Response(
        FeedbackSerializer(feedback).data,
        status=status.HTTP_200_OK,
    )


# ADMIN: Delete feedback
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def admin_delete_feedback(request, pk):
    if not is_admin_user(request.user):
        return Response(
            {"error": "You do not have permission to access this resource."},
            status=status.HTTP_403_FORBIDDEN,
        )

    try:
        feedback = Feedback.objects.get(pk=pk)
    except Feedback.DoesNotExist:
        return Response(
            {"error": "Feedback not found."},
            status=status.HTTP_404_NOT_FOUND,
        )

    feedback.delete()

    return Response(
        {"message": "Feedback deleted successfully."},
        status=status.HTTP_200_OK,
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def admin_send_announcement(request):
    if not is_admin_user(request.user):
        return Response(
            {"error": "You do not have permission to access this resource."},
            status=status.HTTP_403_FORBIDDEN,
        )

    title = request.data.get("title")
    message = request.data.get("message")

    if (
        not isinstance(title, str)
        or not title.strip()
        or not isinstance(message, str)
        or not message.strip()
    ):
        return Response(
            {"error": "Both title and message are required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    title = title.strip()
    message = message.strip()

    if len(title) > 255:
        return Response(
            {"error": "Title cannot exceed 255 characters."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    recipients = User.objects.filter(is_active=True)

    created_count = 0

    for recipient in recipients.iterator():
        create_notification(
            user=recipient,
            notification_type=(Notification.NotificationType.ADMIN_ANNOUNCEMENT),
            title=title,
            message=message,
            event_key=f"admin-announcement-{uuid.uuid4()}",
            send_email_notification=False,
        )
        created_count += 1

    return Response(
        {
            "message": "Announcement sent successfully.",
            "recipients_count": created_count,
        },
        status=status.HTTP_201_CREATED,
    )
