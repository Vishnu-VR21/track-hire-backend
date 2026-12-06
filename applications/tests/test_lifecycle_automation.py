
from datetime import date, timedelta
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from ..models import Application, ApplicationStatusHistory
from notifications.models import Notification


User = get_user_model()


class ApplicationLifecycleAutomationTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="lifecycle_user",
            email="lifecycle@example.com",
            password="testpassword123",
        )

    def create_application(self, status=Application.Status.APPLIED):
        application = Application.objects.create(
            user=self.user,
            company_name="Test Company",
            job_title="Python Developer",
            location="Bengaluru",
            application_date=date.today(),
            status=status,
        )

        history = ApplicationStatusHistory.objects.create(
            application=application,
            previous_status="",
            new_status=status,
            changed_by=self.user,
            reason="Application created.",
        )

        return application, history

    def set_status_age(self, history, days):
        changed_at = timezone.now() - timedelta(days=days)

        ApplicationStatusHistory.objects.filter(
            pk=history.pk
        ).update(changed_at=changed_at)

    @patch("notifications.services.send_email")
    def test_day_7_reminder_is_created(self, mock_send_email):
        mock_send_email.return_value = {"id": "test-email-1"}

        application, history = self.create_application()
        self.set_status_age(history, 7)

        call_command("process_application_lifecycle")

        notification = Notification.objects.get(
            user=self.user,
            event_key=(
                f"application:{application.id}:"
                f"status:{history.id}:day7"
            ),
        )

        self.assertEqual(
            notification.notification_type,
            Notification.NotificationType.APPLICATION_FOLLOWUP,
        )
        self.assertIsNotNone(notification.email_sent_at)
        mock_send_email.assert_called_once()

    @patch("notifications.services.send_email")
    def test_day_14_creates_both_reminders(self, mock_send_email):
        mock_send_email.return_value = {"id": "test-email-2"}

        application, history = self.create_application()
        self.set_status_age(history, 14)

        call_command("process_application_lifecycle")

        self.assertTrue(
            Notification.objects.filter(
                user=self.user,
                event_key=(
                    f"application:{application.id}:"
                    f"status:{history.id}:day7"
                ),
            ).exists()
        )

        self.assertTrue(
            Notification.objects.filter(
                user=self.user,
                event_key=(
                    f"application:{application.id}:"
                    f"status:{history.id}:day14"
                ),
            ).exists()
        )

        self.assertEqual(mock_send_email.call_count, 2)

    @patch("notifications.services.send_email")
    def test_day_30_marks_application_abandoned(self, mock_send_email):
        mock_send_email.return_value = {"id": "test-email-3"}

        application, history = self.create_application()
        self.set_status_age(history, 30)

        call_command("process_application_lifecycle")

        application.refresh_from_db()

        self.assertEqual(
            application.status,
            Application.Status.ABANDONED,
        )

        abandoned_history = ApplicationStatusHistory.objects.filter(
            application=application,
            new_status=Application.Status.ABANDONED,
        ).latest("changed_at")

        self.assertEqual(
            abandoned_history.change_source,
            ApplicationStatusHistory.ChangeSource.SYSTEM,
        )

        self.assertTrue(
            Notification.objects.filter(
                user=self.user,
                notification_type=(
                    Notification.NotificationType.APPLICATION_ABANDONED
                ),
            ).exists()
        )

    @patch("notifications.services.send_email")
    def test_accepted_application_receives_day_7_reminder(
        self, mock_send_email
    ):
        mock_send_email.return_value = {"id": "test-email-4"}

        application, history = self.create_application(
            status=Application.Status.ACCEPTED
        )
        self.set_status_age(history, 7)

        call_command("process_application_lifecycle")

        notification = Notification.objects.get(
            user=self.user,
            event_key=(
                f"application:{application.id}:"
                f"status:{history.id}:day7"
            ),
        )

        self.assertIn("selection", notification.title.lower())
        self.assertIn("offer letter", notification.message.lower())
        mock_send_email.assert_called_once()

    @patch("notifications.services.send_email")
    def test_running_command_twice_does_not_duplicate_reminders(
        self, mock_send_email
    ):
        mock_send_email.return_value = {"id": "test-email-5"}

        application, history = self.create_application()
        self.set_status_age(history, 7)

        call_command("process_application_lifecycle")
        call_command("process_application_lifecycle")

        notifications = Notification.objects.filter(
            user=self.user,
            event_key=(
                f"application:{application.id}:"
                f"status:{history.id}:day7"
            ),
        )

        self.assertEqual(notifications.count(), 1)
        self.assertEqual(mock_send_email.call_count, 1)

    @patch("notifications.services.send_email")
    def test_application_without_status_history_is_skipped(
        self, mock_send_email
    ):
        application = Application.objects.create(
            user=self.user,
            company_name="No History Company",
            job_title="Developer",
            location="Bengaluru",
            application_date=date.today(),
            status=Application.Status.APPLIED,
        )

        output = StringIO()

        call_command(
            "process_application_lifecycle",
            stdout=output,
        )

        application.refresh_from_db()

        self.assertEqual(
            application.status,
            Application.Status.APPLIED,
        )
        self.assertIn("Skipped: 1", output.getvalue())
        mock_send_email.assert_not_called()
