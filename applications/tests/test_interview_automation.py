from datetime import date, timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from applications.models import (
    Application,
    ApplicationStatusHistory,
    Interview,
    HRContact,
)
from notifications.models import Notification

User = get_user_model()


class InterviewLifecycleAutomationTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="interview_user",
            email="interview@example.com",
            password="testpassword123",
        )

        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def create_application(self):
        application = Application.objects.create(
            user=self.user,
            company_name="Interview Company",
            job_title="Python Developer",
            location="Bengaluru",
            application_date=date.today(),
            status=Application.Status.INTERVIEW_SCHEDULED,
        )

        ApplicationStatusHistory.objects.create(
            application=application,
            previous_status=Application.Status.APPLIED,
            new_status=Application.Status.INTERVIEW_SCHEDULED,
            changed_by=self.user,
            reason="Interview scheduled.",
        )

        return application

    def create_interview(
        self,
        application,
        interview_datetime,
        round_type=Interview.RoundType.INITIAL,
        round_status=Interview.RoundStatus.SCHEDULED,
    ):
        interview_datetime = timezone.localtime(interview_datetime)

        return Interview.objects.create(
            application=application,
            round_type=round_type,
            status=round_status,
            interview_date=interview_datetime.date(),
            interview_time=interview_datetime.time().replace(tzinfo=None),
            interview_mode=Interview.InterviewMode.ONLINE,
            meeting_link="https://example.com/meeting",
        )

    def interview_url(self, application, interview):
        return f"/api/applications/{application.id}/" f"interviews/{interview.id}/"

    def complete_url(self, application, interview):
        return self.interview_url(application, interview) + "complete/"

    def cancel_url(self, application, interview):
        return self.interview_url(application, interview) + "cancel/"

    def get_interview_followup_url(self, application):
        return (
            f"/api/applications/{application.id}/" "generate-interview-followup-email/"
        )

    def mark_application_interviewed(self, application):
        previous_status = application.status

        application.status = Application.Status.INTERVIEWED
        application.save(update_fields=["status", "updated_at"])

        ApplicationStatusHistory.objects.create(
            application=application,
            previous_status=previous_status,
            new_status=Application.Status.INTERVIEWED,
            changed_by=None,
            change_source=ApplicationStatusHistory.ChangeSource.SYSTEM,
            reason="All interview rounds completed.",
        )

    def prepare_interviewed_application(self, days_ago=8):
        application = self.create_application()

        interview = self.create_interview(
            application,
            timezone.now() - timedelta(days=days_ago),
            round_status=Interview.RoundStatus.COMPLETED,
        )

        self.mark_application_interviewed(application)

        return application, interview, self.client

    # ---------------------------------------------------------
    # INTERVIEW REMINDERS
    # ---------------------------------------------------------

    @patch("notifications.services.send_email")
    def test_day_before_interview_round_reminder(self, mock_send_email):
        mock_send_email.return_value = {"id": "test-email-1"}

        application = self.create_application()

        interview = self.create_interview(
            application,
            timezone.now() + timedelta(hours=12),
        )

        call_command("process_interview_lifecycle")

        notification = Notification.objects.get(
            user=self.user,
            event_key=f"interview:{interview.id}:reminder:day1",
        )

        self.assertEqual(
            notification.notification_type,
            Notification.NotificationType.INTERVIEW_REMINDER,
        )
        self.assertIsNotNone(notification.email_sent_at)
        self.assertIn("Initial Interview", notification.message)
        mock_send_email.assert_called_once()

    @patch("notifications.services.send_email")
    def test_no_reminder_more_than_one_day_before_round(
        self,
        mock_send_email,
    ):
        application = self.create_application()

        self.create_interview(
            application,
            timezone.now() + timedelta(days=3),
        )

        call_command("process_interview_lifecycle")

        self.assertEqual(Notification.objects.count(), 0)
        mock_send_email.assert_not_called()

    @patch("notifications.services.send_email")
    def test_cancelled_round_does_not_receive_reminder(
        self,
        mock_send_email,
    ):
        application = self.create_application()

        self.create_interview(
            application,
            timezone.now() + timedelta(hours=12),
            round_status=Interview.RoundStatus.CANCELLED,
        )

        call_command("process_interview_lifecycle")

        self.assertEqual(Notification.objects.count(), 0)
        mock_send_email.assert_not_called()

    @patch("notifications.services.send_email")
    def test_command_does_not_auto_complete_past_interview(
        self,
        mock_send_email,
    ):
        application = self.create_application()

        interview = self.create_interview(
            application,
            timezone.now() - timedelta(days=2),
        )

        call_command("process_interview_lifecycle")

        application.refresh_from_db()
        interview.refresh_from_db()

        self.assertEqual(
            application.status,
            Application.Status.INTERVIEW_SCHEDULED,
        )
        self.assertEqual(
            interview.status,
            Interview.RoundStatus.SCHEDULED,
        )

        self.assertFalse(
            ApplicationStatusHistory.objects.filter(
                application=application,
                new_status=Application.Status.INTERVIEWED,
            ).exists()
        )

        mock_send_email.assert_not_called()

    @patch("notifications.services.send_email")
    def test_running_command_twice_does_not_duplicate_reminders(
        self,
        mock_send_email,
    ):
        mock_send_email.return_value = {"id": "test-email-2"}

        application = self.create_application()

        interview = self.create_interview(
            application,
            timezone.now() + timedelta(hours=12),
        )

        call_command("process_interview_lifecycle")
        call_command("process_interview_lifecycle")

        notifications = Notification.objects.filter(
            user=self.user,
            event_key=f"interview:{interview.id}:reminder:day1",
        )

        self.assertEqual(notifications.count(), 1)
        self.assertEqual(mock_send_email.call_count, 1)

    # ---------------------------------------------------------
    # MANUAL ROUND COMPLETION
    # ---------------------------------------------------------

    def test_completing_single_round_marks_application_interviewed(self):
        application = self.create_application()

        interview = self.create_interview(
            application,
            timezone.now() - timedelta(hours=2),
        )

        response = self.client.post(
            self.complete_url(application, interview),
        )

        self.assertEqual(response.status_code, 200)

        interview.refresh_from_db()
        application.refresh_from_db()

        self.assertEqual(
            interview.status,
            Interview.RoundStatus.COMPLETED,
        )
        self.assertEqual(
            application.status,
            Application.Status.INTERVIEWED,
        )

    def test_application_remains_scheduled_while_another_round_is_pending(
        self,
    ):
        application = self.create_application()

        first_round = self.create_interview(
            application,
            timezone.now() - timedelta(days=2),
            round_type=Interview.RoundType.INITIAL,
        )

        second_round = self.create_interview(
            application,
            timezone.now() + timedelta(days=2),
            round_type=Interview.RoundType.TECHNICAL,
        )

        response = self.client.post(
            self.complete_url(application, first_round),
        )

        self.assertEqual(response.status_code, 200)

        application.refresh_from_db()

        self.assertEqual(
            application.status,
            Application.Status.INTERVIEW_SCHEDULED,
        )

        second_round.refresh_from_db()

        self.assertEqual(
            second_round.status,
            Interview.RoundStatus.SCHEDULED,
        )

    def test_completing_all_rounds_marks_application_interviewed(self):
        application = self.create_application()

        first_round = self.create_interview(
            application,
            timezone.now() - timedelta(days=2),
            round_type=Interview.RoundType.INITIAL,
        )

        second_round = self.create_interview(
            application,
            timezone.now() - timedelta(days=1),
            round_type=Interview.RoundType.TECHNICAL,
        )

        self.client.post(
            self.complete_url(application, first_round),
        )

        response = self.client.post(
            self.complete_url(application, second_round),
        )

        self.assertEqual(response.status_code, 200)

        application.refresh_from_db()

        self.assertEqual(
            application.status,
            Application.Status.INTERVIEWED,
        )

    def test_completed_round_cannot_be_completed_again(self):
        application = self.create_application()

        interview = self.create_interview(
            application,
            timezone.now() - timedelta(days=1),
        )

        self.client.post(
            self.complete_url(application, interview),
        )

        response = self.client.post(
            self.complete_url(application, interview),
        )

        self.assertEqual(response.status_code, 400)

    # ---------------------------------------------------------
    # ROUND CANCELLATION
    # ---------------------------------------------------------

    def test_cancelling_last_scheduled_round_marks_application_interviewed(
        self,
    ):
        application = self.create_application()

        completed_round = self.create_interview(
            application,
            timezone.now() - timedelta(days=2),
            round_status=Interview.RoundStatus.COMPLETED,
        )

        scheduled_round = self.create_interview(
            application,
            timezone.now() + timedelta(days=2),
            round_type=Interview.RoundType.TECHNICAL,
        )

        response = self.client.post(
            self.cancel_url(application, scheduled_round),
        )

        self.assertEqual(response.status_code, 200)

        application.refresh_from_db()
        scheduled_round.refresh_from_db()

        self.assertEqual(
            scheduled_round.status,
            Interview.RoundStatus.CANCELLED,
        )
        self.assertEqual(
            application.status,
            Application.Status.INTERVIEWED,
        )

    def test_cancelling_all_rounds_preserves_previous_application_status(
        self,
    ):
        application = self.create_application()

        first_round = self.create_interview(
            application,
            timezone.now() + timedelta(days=1),
        )

        second_round = self.create_interview(
            application,
            timezone.now() + timedelta(days=2),
            round_type=Interview.RoundType.HR,
        )

        self.client.post(
            self.cancel_url(application, first_round),
        )

        self.client.post(
            self.cancel_url(application, second_round),
        )

        application.refresh_from_db()

        self.assertEqual(
            application.status,
            Application.Status.INTERVIEW_SCHEDULED,
        )

    def test_completed_round_cannot_be_cancelled(self):
        application = self.create_application()

        interview = self.create_interview(
            application,
            timezone.now() - timedelta(days=1),
            round_status=Interview.RoundStatus.COMPLETED,
        )

        response = self.client.post(
            self.cancel_url(application, interview),
        )

        self.assertEqual(response.status_code, 400)

    # ---------------------------------------------------------
    # INTERVIEW FOLLOW-UP AUTOMATION
    # ---------------------------------------------------------

    @patch("notifications.services.send_email")
    def test_day_7_followup_after_all_rounds_completed(
        self,
        mock_send_email,
    ):
        mock_send_email.return_value = {"id": "test-email-3"}

        application = self.create_application()

        interview = self.create_interview(
            application,
            timezone.now() - timedelta(days=8),
            round_status=Interview.RoundStatus.COMPLETED,
        )

        self.mark_application_interviewed(application)

        call_command("process_interview_lifecycle")

        notification = Notification.objects.get(
            user=self.user,
            event_key=f"interview:{interview.id}:followup:day7",
        )

        self.assertEqual(
            notification.notification_type,
            Notification.NotificationType.INTERVIEW_FOLLOWUP,
        )
        self.assertIsNotNone(notification.email_sent_at)
        mock_send_email.assert_called_once()

    @patch("notifications.services.send_email")
    def test_no_followup_when_another_round_is_scheduled(
        self,
        mock_send_email,
    ):
        application = self.create_application()

        completed_round = self.create_interview(
            application,
            timezone.now() - timedelta(days=10),
            round_status=Interview.RoundStatus.COMPLETED,
        )

        self.create_interview(
            application,
            timezone.now() + timedelta(days=2),
            round_type=Interview.RoundType.FINAL,
        )

        self.mark_application_interviewed(application)

        call_command("process_interview_lifecycle")

        self.assertEqual(Notification.objects.count(), 0)
        mock_send_email.assert_not_called()

    @patch("notifications.services.send_email")
    def test_cancelled_round_does_not_block_followup(
        self,
        mock_send_email,
    ):
        mock_send_email.return_value = {"id": "test-email-4"}

        application = self.create_application()

        completed_round = self.create_interview(
            application,
            timezone.now() - timedelta(days=8),
            round_status=Interview.RoundStatus.COMPLETED,
        )

        self.create_interview(
            application,
            timezone.now() - timedelta(days=5),
            round_type=Interview.RoundType.TECHNICAL,
            round_status=Interview.RoundStatus.CANCELLED,
        )

        self.mark_application_interviewed(application)

        call_command("process_interview_lifecycle")

        notification = Notification.objects.get(
            user=self.user,
            event_key=f"interview:{completed_round.id}:followup:day7",
        )

        self.assertEqual(
            notification.notification_type,
            Notification.NotificationType.INTERVIEW_FOLLOWUP,
        )
        mock_send_email.assert_called_once()

    @patch("notifications.services.send_email")
    def test_followup_uses_latest_completed_round(
        self,
        mock_send_email,
    ):
        mock_send_email.return_value = {"id": "test-email-5"}

        application = self.create_application()

        self.create_interview(
            application,
            timezone.now() - timedelta(days=20),
            round_type=Interview.RoundType.INITIAL,
            round_status=Interview.RoundStatus.COMPLETED,
        )

        latest_round = self.create_interview(
            application,
            timezone.now() - timedelta(days=3),
            round_type=Interview.RoundType.FINAL,
            round_status=Interview.RoundStatus.COMPLETED,
        )

        self.mark_application_interviewed(application)

        call_command("process_interview_lifecycle")

        self.assertEqual(Notification.objects.count(), 0)
        mock_send_email.assert_not_called()

        latest_round.interview_date = timezone.localdate() - timedelta(days=8)
        latest_round.save(update_fields=["interview_date", "updated_at"])

        call_command("process_interview_lifecycle")

        self.assertTrue(
            Notification.objects.filter(
                event_key=f"interview:{latest_round.id}:followup:day7",
            ).exists()
        )

    @patch("notifications.services.send_email")
    def test_no_followup_when_application_status_changes(
        self,
        mock_send_email,
    ):
        application, interview, _ = self.prepare_interviewed_application()

        application.status = Application.Status.ACCEPTED
        application.save(update_fields=["status", "updated_at"])

        ApplicationStatusHistory.objects.create(
            application=application,
            previous_status=Application.Status.INTERVIEWED,
            new_status=Application.Status.ACCEPTED,
            changed_by=self.user,
            reason="Offer accepted.",
        )

        call_command("process_interview_lifecycle")

        self.assertEqual(Notification.objects.count(), 0)
        mock_send_email.assert_not_called()

    # ---------------------------------------------------------
    # INTERVIEW FOLLOW-UP EMAIL DRAFT
    # ---------------------------------------------------------

    def test_generate_interview_followup_email_successfully(self):
        application, interview, client = self.prepare_interviewed_application()

        response = client.post(
            self.get_interview_followup_url(application),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["interview_id"], interview.id)
        self.assertIn("subject", response.data)
        self.assertIn("body", response.data)
        self.assertIn(application.company_name, response.data["subject"])
        self.assertIn(application.job_title, response.data["body"])

    def test_followup_email_uses_primary_hr_contact_name(self):
        application, interview, client = self.prepare_interviewed_application()

        HRContact.objects.create(
            application=application,
            hr_name="John Recruiter",
            is_primary=True,
        )

        response = client.post(
            self.get_interview_followup_url(application),
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("Dear John Recruiter,", response.data["body"])

    def test_followup_email_uses_application_hr_name_as_fallback(self):
        application, interview, client = self.prepare_interviewed_application()

        application.hr_name = "Jane HR"
        application.save(update_fields=["hr_name"])

        response = client.post(
            self.get_interview_followup_url(application),
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("Dear Jane HR,", response.data["body"])

    def test_followup_email_rejected_for_non_interviewed_application(self):
        application = self.create_application()

        response = self.client.post(
            self.get_interview_followup_url(application),
        )

        self.assertEqual(response.status_code, 400)

    def test_followup_email_rejected_before_seven_days(self):
        application, interview, client = self.prepare_interviewed_application(
            days_ago=3
        )

        response = client.post(
            self.get_interview_followup_url(application),
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("7 days", response.data["message"])

    def test_followup_email_rejected_when_another_round_is_scheduled(self):
        application, interview, client = self.prepare_interviewed_application()

        self.create_interview(
            application,
            timezone.now() + timedelta(days=2),
            round_type=Interview.RoundType.FINAL,
        )

        response = client.post(
            self.get_interview_followup_url(application),
        )

        self.assertEqual(response.status_code, 400)

    def test_followup_email_rejected_when_latest_history_status_differs(
        self,
    ):
        application, interview, client = self.prepare_interviewed_application()

        ApplicationStatusHistory.objects.create(
            application=application,
            previous_status=Application.Status.INTERVIEWED,
            new_status=Application.Status.ACCEPTED,
            changed_by=self.user,
            reason="Status changed.",
        )

        response = client.post(
            self.get_interview_followup_url(application),
        )

        self.assertEqual(response.status_code, 400)

    def test_followup_email_rejected_without_interview_record(self):
        application = self.create_application()

        application.status = Application.Status.INTERVIEWED
        application.save(update_fields=["status", "updated_at"])

        ApplicationStatusHistory.objects.create(
            application=application,
            previous_status=Application.Status.INTERVIEW_SCHEDULED,
            new_status=Application.Status.INTERVIEWED,
            changed_by=None,
            change_source=ApplicationStatusHistory.ChangeSource.SYSTEM,
            reason="Interview completed.",
        )

        response = self.client.post(
            self.get_interview_followup_url(application),
        )

        self.assertEqual(response.status_code, 400)

    def test_user_cannot_generate_another_users_interview_followup(self):
        application, interview, client = self.prepare_interviewed_application()

        another_user = User.objects.create_user(
            username="another_user",
            email="another@example.com",
            password="testpassword123",
        )

        client.force_authenticate(user=another_user)

        response = client.post(
            self.get_interview_followup_url(application),
        )

        self.assertEqual(response.status_code, 404)

    # ---------------------------------------------------------
    # ROUND EDITING AND DELETION
    # ---------------------------------------------------------

    def test_scheduled_round_can_be_rescheduled(self):
        application = self.create_application()

        interview = self.create_interview(
            application,
            timezone.now() + timedelta(days=2),
        )

        future_datetime = timezone.localtime(timezone.now() + timedelta(days=5))

        response = self.client.patch(
            self.interview_url(application, interview),
            {
                "interview_date": future_datetime.date().isoformat(),
                "interview_time": future_datetime.time()
                .replace(tzinfo=None)
                .isoformat(),
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        application.refresh_from_db()

        self.assertEqual(
            application.status,
            Application.Status.INTERVIEW_SCHEDULED,
        )

    def test_completed_round_cannot_be_edited(self):
        application, interview, client = self.prepare_interviewed_application()

        response = client.patch(
            self.interview_url(application, interview),
            {"notes": "Updated notes"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_deleting_last_scheduled_round_syncs_application_status(self):
        application = self.create_application()

        self.create_interview(
            application,
            timezone.now() - timedelta(days=2),
            round_status=Interview.RoundStatus.COMPLETED,
        )

        scheduled_round = self.create_interview(
            application,
            timezone.now() + timedelta(days=2),
            round_type=Interview.RoundType.TECHNICAL,
        )

        response = self.client.delete(
            self.interview_url(application, scheduled_round),
        )

        self.assertEqual(response.status_code, 200)

        application.refresh_from_db()

        self.assertEqual(
            application.status,
            Application.Status.INTERVIEWED,
        )
