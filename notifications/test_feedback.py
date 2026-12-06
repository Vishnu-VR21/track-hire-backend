
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.urls import reverse

from rest_framework import status
from rest_framework.test import APITestCase

from .models import *
from accounts.models import AccountDeletionRecord

User = get_user_model()


class FeedbackAPITests(APITestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="feedbackuser",
            email="feedback@example.com",
            password="StrongPass@123",
        )

        self.admin = User.objects.create_superuser(
            username="feedbackadmin",
            email="admin@example.com",
            password="StrongPass@123",
        )

        self.submit_url = reverse("submit-feedback")
        self.admin_list_url = reverse("admin-feedback-list")

    def test_user_can_submit_feedback(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.post(
            self.submit_url,
            {"message": "TrackHire needs more dashboard filters."},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        feedback = Feedback.objects.get()

        self.assertEqual(feedback.user, self.user)
        self.assertEqual(
            feedback.message,
            "TrackHire needs more dashboard filters.",
        )
        self.assertEqual(feedback.admin_reply, "")

    def test_user_cannot_list_feedback(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.get(self.submit_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_405_METHOD_NOT_ALLOWED,
        )

    def test_regular_user_cannot_access_admin_feedback(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.get(self.admin_list_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_admin_can_view_feedback(self):
        feedback = Feedback.objects.create(
            user=self.user,
            message="Please improve the dashboard.",
        )

        self.client.force_authenticate(user=self.admin)

        response = self.client.get(self.admin_list_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["feedback"]), 1)
        self.assertEqual(
            response.data["feedback"][0]["id"],
            feedback.id,
        )

    def test_admin_can_reply_to_feedback(self):
        feedback = Feedback.objects.create(
            user=self.user,
            message="Please improve the dashboard.",
        )

        self.client.force_authenticate(user=self.admin)

        response = self.client.patch(
            reverse(
                "admin-reply-feedback",
                kwargs={"pk": feedback.id},
            ),
            {"admin_reply": "Thank you. We will consider this."},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        feedback.refresh_from_db()

        self.assertEqual(
            feedback.admin_reply,
            "Thank you. We will consider this.",
        )
        self.assertIsNotNone(feedback.replied_at)

    def test_admin_can_delete_feedback(self):
        feedback = Feedback.objects.create(
            user=self.user,
            message="Please improve the dashboard.",
        )

        self.client.force_authenticate(user=self.admin)

        response = self.client.delete(
            reverse(
                "admin-delete-feedback",
                kwargs={"pk": feedback.id},
            )
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(
            Feedback.objects.filter(pk=feedback.id).exists()
        )

    @patch("accounts.views.send_email")
    def test_feedback_is_preserved_and_anonymized_after_account_deletion(
        self, mock_send_email
    ):
        mock_send_email.return_value = object()

        feedback = Feedback.objects.create(
            user=self.user,
            message="I no longer need this platform.",
        )

        self.client.force_authenticate(user=self.user)

        response = self.client.post(
            reverse("delete-account"),
            {"reason": "I am no longer job hunting."},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        feedback.refresh_from_db()

        self.assertIsNone(feedback.user)

        self.client.force_authenticate(user=self.admin)

        response = self.client.get(self.admin_list_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.data["feedback"][0]["submitter"],
            "Unknown User",
        )

    def test_admin_reply_creates_in_app_notification(self):
        feedback = Feedback.objects.create(
            user=self.user,
            message="Please improve the dashboard.",
        )

        self.client.force_authenticate(user=self.admin)

        response = self.client.patch(
            f"/api/notifications/admin/feedback/{feedback.id}/reply/",
            {"admin_reply": "Thank you for your feedback."},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        notification = Notification.objects.get(
            user=self.user,
            notification_type=Notification.NotificationType.FEEDBACK_REPLY,
        )

        self.assertEqual(
            notification.title,
            "Admin replied to your feedback",
        )
        self.assertEqual(
            notification.message,
            "Thank you for your feedback.",
        )
        self.assertIsNone(notification.email_sent_at)


    def test_admin_reply_to_deleted_user_feedback_creates_no_notification(self):
        feedback = Feedback.objects.create(
            user=self.user,
            message="Please improve the dashboard.",
        )

        feedback.user.delete()
        feedback.refresh_from_db()

        self.client.force_authenticate(user=self.admin)

        response = self.client.patch(
            f"/api/notifications/admin/feedback/{feedback.id}/reply/",
            {"admin_reply": "Thank you for your feedback."},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIsNone(feedback.user)

        self.assertFalse(
            Notification.objects.filter(
                notification_type=Notification.NotificationType.FEEDBACK_REPLY,
            ).exists()
        )

    def test_admin_can_view_account_deletion_reason(self):
        record = AccountDeletionRecord.objects.create(
            username="deleteduser",
            reason="I found a job.",
        )

        self.client.force_authenticate(user=self.admin)

        response = self.client.get(self.admin_list_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["account_deletions"]), 1)

        deletion = response.data["account_deletions"][0]

        self.assertEqual(deletion["id"], record.id)
        self.assertEqual(deletion["username"], "deleteduser")
        self.assertEqual(deletion["reason"], "I found a job.")

    def test_admin_can_view_account_deletion_without_reason(self):
        AccountDeletionRecord.objects.create(
            username="deleteduser",
            reason="",
        )

        self.client.force_authenticate(user=self.admin)

        response = self.client.get(self.admin_list_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        deletion = response.data["account_deletions"][0]

        self.assertEqual(deletion["username"], "deleteduser")
        self.assertEqual(deletion["reason"], "")