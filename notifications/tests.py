
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase

from rest_framework import status
from rest_framework.test import APITestCase

from unittest.mock import patch
from django.test import override_settings

from .models import *

User = get_user_model()


class NotificationModelTests(TestCase):

    def setUp(self):
        self.user1 = User.objects.create_user(
            username="user1",
            email="user1@example.com",
            password="TestPassword123!",
        )

        self.user2 = User.objects.create_user(
            username="user2",
            email="user2@example.com",
            password="TestPassword123!",
        )

    def test_user_can_create_notification(self):
        notification = Notification.objects.create(
            user=self.user1,
            notification_type=Notification.NotificationType.INTERVIEW_REMINDER,
            title="Interview Reminder",
            message="Your interview is tomorrow.",
            event_key="interview:1:reminder",
        )

        self.assertEqual(Notification.objects.count(), 1)
        self.assertEqual(notification.user, self.user1)
        self.assertIsNone(notification.read_at)
        self.assertIsNone(notification.email_sent_at)

    def test_duplicate_event_for_same_user_is_rejected(self):
        Notification.objects.create(
            user=self.user1,
            notification_type=Notification.NotificationType.INTERVIEW_REMINDER,
            title="Interview Reminder",
            message="Your interview is tomorrow.",
            event_key="interview:1:reminder",
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Notification.objects.create(
                    user=self.user1,
                    notification_type=Notification.NotificationType.INTERVIEW_REMINDER,
                    title="Duplicate Reminder",
                    message="Duplicate notification.",
                    event_key="interview:1:reminder",
                )

    def test_same_event_can_exist_for_different_users(self):
        Notification.objects.create(
            user=self.user1,
            notification_type=Notification.NotificationType.ADMIN_ANNOUNCEMENT,
            title="Announcement",
            message="New announcement.",
            event_key="announcement:1",
        )

        Notification.objects.create(
            user=self.user2,
            notification_type=Notification.NotificationType.ADMIN_ANNOUNCEMENT,
            title="Announcement",
            message="New announcement.",
            event_key="announcement:1",
        )

        self.assertEqual(Notification.objects.count(), 2)

class NotificationAPITests(APITestCase):

    def setUp(self):
        self.user1 = User.objects.create_user(
            username="apiuser1",
            email="apiuser1@example.com",
            password="TestPassword123!",
        )

        self.user2 = User.objects.create_user(
            username="apiuser2",
            email="apiuser2@example.com",
            password="TestPassword123!",
        )

        self.notification = Notification.objects.create(
            user=self.user1,
            notification_type=Notification.NotificationType.INTERVIEW_REMINDER,
            title="Interview Reminder",
            message="Your interview is tomorrow.",
            event_key="interview:1:reminder",
        )

        self.client.force_authenticate(user=self.user1)

    def test_user_can_list_own_notifications(self):
        response = self.client.get("/api/notifications/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)

    def test_user_cannot_see_another_users_notifications(self):
        self.client.force_authenticate(user=self.user2)

        response = self.client.get("/api/notifications/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 0)

    def test_user_can_mark_notification_as_read(self):
        response = self.client.patch(
            f"/api/notifications/{self.notification.id}/read/"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.notification.refresh_from_db()
        self.assertIsNotNone(self.notification.read_at)

    def test_user_cannot_mark_another_users_notification_as_read(self):
        self.client.force_authenticate(user=self.user2)

        response = self.client.patch(
            f"/api/notifications/{self.notification.id}/read/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_mark_all_notifications_as_read(self):
        response = self.client.post("/api/notifications/read-all/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["updated_count"], 1)

        self.notification.refresh_from_db()
        self.assertIsNotNone(self.notification.read_at)

    def test_unauthenticated_user_cannot_list_notifications(self):
        self.client.force_authenticate(user=None)

        response = self.client.get("/api/notifications/")

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )


class EmailServiceTests(TestCase):

    @override_settings(
        RESEND_API_KEY="test-resend-key",
        DEFAULT_FROM_EMAIL="TrackHire <onboarding@resend.dev>",
    )
    @patch("notifications.email_service.resend.Emails.send")
    def test_email_is_sent_successfully(self, mock_send):
        from notifications.email_service import send_email

        mock_send.return_value = {"id": "test-email-id"}

        response = send_email(
            to_email="test@example.com",
            subject="Test Email",
            html_content="<h1>Hello TrackHire</h1>",
        )

        self.assertEqual(response["id"], "test-email-id")
        mock_send.assert_called_once()

    @override_settings(
        RESEND_API_KEY="test-resend-key",
    )
    @patch("notifications.email_service.resend.Emails.send")
    def test_failed_email_returns_none(self, mock_send):
        from notifications.email_service import send_email

        mock_send.side_effect = Exception("Resend API error")

        response = send_email(
            to_email="test@example.com",
            subject="Test Email",
            html_content="<h1>Hello</h1>",
        )

        self.assertIsNone(response)

    @override_settings(RESEND_API_KEY="")
    @patch("notifications.email_service.resend.Emails.send")
    def test_missing_api_key_returns_none(self, mock_send):
        from notifications.email_service import send_email

        response = send_email(
            to_email="test@example.com",
            subject="Test Email",
            html_content="<h1>Hello</h1>",
        )

        self.assertIsNone(response)
        mock_send.assert_not_called()


class NotificationServiceTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="serviceuser",
            email="serviceuser@example.com",
            password="TestPassword123!",
        )

    @patch("notifications.services.send_email")
    def test_creates_notification_without_sending_email(self, mock_send):
        from .services import create_notification

        notification = create_notification(
            user=self.user,
            notification_type=Notification.NotificationType.INTERVIEW_REMINDER,
            title="Interview Reminder",
            message="Your interview is tomorrow.",
            event_key="interview:10:reminder",
        )

        self.assertTrue(notification.pk)
        self.assertIsNone(notification.email_sent_at)
        mock_send.assert_not_called()

    @patch("notifications.services.send_email")
    def test_duplicate_event_does_not_create_duplicate_notification(
        self, mock_send
    ):
        from .services import create_notification

        first = create_notification(
            user=self.user,
            notification_type=Notification.NotificationType.INTERVIEW_REMINDER,
            title="Interview Reminder",
            message="Your interview is tomorrow.",
            event_key="interview:11:reminder",
        )

        second = create_notification(
            user=self.user,
            notification_type=Notification.NotificationType.INTERVIEW_REMINDER,
            title="Interview Reminder",
            message="Your interview is tomorrow.",
            event_key="interview:11:reminder",
        )

        self.assertEqual(first.pk, second.pk)
        self.assertEqual(
            Notification.objects.filter(
                user=self.user,
                event_key="interview:11:reminder",
            ).count(),
            1,
        )
        mock_send.assert_not_called()

    @patch("notifications.services.send_email")
    def test_successful_email_updates_email_sent_at(self, mock_send):
        from .services import create_notification

        mock_send.return_value = {"id": "test-email-id"}

        notification = create_notification(
            user=self.user,
            notification_type=Notification.NotificationType.INTERVIEW_REMINDER,
            title="Interview Reminder",
            message="Your interview is tomorrow.",
            event_key="interview:12:reminder",
            send_email_notification=True,
        )

        notification.refresh_from_db()

        self.assertIsNotNone(notification.email_sent_at)
        mock_send.assert_called_once()

        self.assertEqual(
            mock_send.call_args.kwargs["to_email"],
            self.user.email,
        )

    @patch("notifications.services.send_email")
    def test_failed_email_does_not_update_email_sent_at(self, mock_send):
        from .services import create_notification

        mock_send.return_value = None

        notification = create_notification(
            user=self.user,
            notification_type=Notification.NotificationType.INTERVIEW_REMINDER,
            title="Interview Reminder",
            message="Your interview is tomorrow.",
            event_key="interview:13:reminder",
            send_email_notification=True,
        )

        notification.refresh_from_db()

        self.assertIsNone(notification.email_sent_at)
        mock_send.assert_called_once()

    @patch("notifications.services.send_email")
    def test_successfully_sent_email_is_not_sent_again(self, mock_send):
        from .services import create_notification

        mock_send.return_value = {"id": "test-email-id"}

        first = create_notification(
            user=self.user,
            notification_type=Notification.NotificationType.INTERVIEW_REMINDER,
            title="Interview Reminder",
            message="Your interview is tomorrow.",
            event_key="interview:14:reminder",
            send_email_notification=True,
        )

        second = create_notification(
            user=self.user,
            notification_type=Notification.NotificationType.INTERVIEW_REMINDER,
            title="Interview Reminder",
            message="Your interview is tomorrow.",
            event_key="interview:14:reminder",
            send_email_notification=True,
        )

        self.assertEqual(first.pk, second.pk)
        mock_send.assert_called_once()
