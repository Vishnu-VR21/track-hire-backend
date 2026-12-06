from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from rest_framework.authtoken.models import Token

from notifications.models import Notification

User = get_user_model()


class AccountLifecycleTests(TestCase):

    def create_user(self, username, days_inactive):
        user = User.objects.create_user(
            username=username,
            email=f"{username}@example.com",
            password="StrongPass@123",
        )

        User.objects.filter(pk=user.pk).update(
            last_activity_at=timezone.now() - timedelta(days=days_inactive)
        )

        user.refresh_from_db()
        return user

    def create_sent_warning(self, user):
        return Notification.objects.create(
            user=user,
            notification_type=(Notification.NotificationType.ACCOUNT_DELETION_WARNING),
            title="Account deletion warning",
            message="Your account will be deleted.",
            event_key=(
                f"account-deletion-warning-" f"{user.last_activity_at.isoformat()}"
            ),
            email_sent_at=timezone.now() - timedelta(days=7, minutes=1),
        )

    @patch("notifications.services.send_email")
    def test_warning_is_created_after_53_days(self, mock_send_email):
        mock_send_email.return_value = object()

        user = self.create_user("warninguser", 54)

        call_command("process_account_lifecycle")

        notification = Notification.objects.get(
            user=user,
            notification_type=(Notification.NotificationType.ACCOUNT_DELETION_WARNING),
        )

        self.assertIsNotNone(notification.email_sent_at)
        mock_send_email.assert_called_once()

    @patch("notifications.services.send_email")
    def test_failed_warning_email_can_be_retried(self, mock_send_email):
        mock_send_email.return_value = None

        user = self.create_user("retryuser", 54)

        call_command("process_account_lifecycle")

        notification = Notification.objects.get(
            user=user,
            notification_type=(Notification.NotificationType.ACCOUNT_DELETION_WARNING),
        )

        self.assertIsNone(notification.email_sent_at)
        mock_send_email.assert_called_once()

        mock_send_email.return_value = object()

        call_command("process_account_lifecycle")

        notification.refresh_from_db()

        self.assertIsNotNone(notification.email_sent_at)
        self.assertEqual(mock_send_email.call_count, 2)

        self.assertEqual(
            Notification.objects.filter(user=user).count(),
            1,
        )

    @patch("notifications.services.send_email")
    def test_account_is_deleted_after_60_days(self, mock_send_email):
        mock_send_email.return_value = object()

        user = self.create_user("deleteuser", 61)
        self.create_sent_warning(user)

        token = Token.objects.create(user=user)
        user_id = user.id

        call_command("process_account_lifecycle")

        self.assertFalse(User.objects.filter(pk=user_id).exists())

        self.assertFalse(Token.objects.filter(pk=token.pk).exists())

        mock_send_email.assert_not_called()

    @patch("notifications.services.send_email")
    def test_missed_day_53_run_sends_warning_before_deletion(self, mock_send_email):
        mock_send_email.return_value = object()

        user = self.create_user("missedwarninguser", 61)
        user_id = user.id

        call_command("process_account_lifecycle")

        self.assertTrue(User.objects.filter(pk=user_id).exists())

        notification = Notification.objects.get(
            user=user,
            notification_type=(Notification.NotificationType.ACCOUNT_DELETION_WARNING),
        )

        self.assertIsNotNone(notification.email_sent_at)
        mock_send_email.assert_called_once()

    @patch("notifications.services.send_email")
    def test_superuser_is_never_deleted(self, mock_send_email):
        admin = User.objects.create_superuser(
            username="adminuser",
            email="admin@example.com",
            password="StrongPass@123",
        )

        User.objects.filter(pk=admin.pk).update(
            last_activity_at=timezone.now() - timedelta(days=90)
        )

        admin_id = admin.id

        call_command("process_account_lifecycle")

        self.assertTrue(User.objects.filter(pk=admin_id).exists())

        mock_send_email.assert_not_called()

    @patch("notifications.services.send_email")
    def test_recently_active_user_is_not_deleted(self, mock_send_email):
        user = self.create_user("activeuser", 10)

        user_id = user.id

        call_command("process_account_lifecycle")

        self.assertTrue(User.objects.filter(pk=user_id).exists())

        self.assertFalse(Notification.objects.filter(user=user).exists())

        mock_send_email.assert_not_called()
