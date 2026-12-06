from django.contrib.auth import get_user_model
from django.urls import reverse

from rest_framework import status
from rest_framework.test import APITestCase
from unittest.mock import patch
from .models import Notification

User = get_user_model()


class AdminAnnouncementTests(APITestCase):

    def setUp(self):
        self.admin = User.objects.create_superuser(
            username="announcementadmin",
            email="admin@example.com",
            password="StrongPass@123",
        )

        self.user1 = User.objects.create_user(
            username="user1",
            email="user1@example.com",
            password="StrongPass@123",
        )

        self.user2 = User.objects.create_user(
            username="user2",
            email="user2@example.com",
            password="StrongPass@123",
        )

        self.url = reverse("admin-send-announcement")

    def test_admin_can_send_announcement_to_all_active_users(self):
        self.client.force_authenticate(user=self.admin)

        response = self.client.post(
            self.url,
            {
                "title": "TrackHire Update",
                "message": "New features are now available.",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

        self.assertEqual(response.data["recipients_count"], 3)

        notifications = Notification.objects.filter(
            notification_type=(Notification.NotificationType.ADMIN_ANNOUNCEMENT)
        )

        self.assertEqual(notifications.count(), 3)

        self.assertSetEqual(
            set(notifications.values_list("user_id", flat=True)),
            {self.admin.id, self.user1.id, self.user2.id},
        )

        self.assertTrue(
            notifications.filter(
                title="TrackHire Update",
                message="New features are now available.",
                email_sent_at__isnull=True,
            ).exists()
        )

    def test_regular_user_cannot_send_announcement(self):
        self.client.force_authenticate(user=self.user1)

        response = self.client.post(
            self.url,
            {
                "title": "Test",
                "message": "Test announcement",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        self.assertFalse(
            Notification.objects.filter(
                notification_type=(Notification.NotificationType.ADMIN_ANNOUNCEMENT)
            ).exists()
        )

    def test_announcement_requires_title_and_message(self):
        self.client.force_authenticate(user=self.admin)

        response = self.client.post(
            self.url,
            {"title": "", "message": "Missing title"},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.assertFalse(
            Notification.objects.filter(
                notification_type=(Notification.NotificationType.ADMIN_ANNOUNCEMENT)
            ).exists()
        )

    def test_inactive_users_do_not_receive_announcements(self):
        inactive_user = User.objects.create_user(
            username="inactiveuser",
            email="inactive@example.com",
            password="StrongPass@123",
            is_active=False,
        )

        self.client.force_authenticate(user=self.admin)

        response = self.client.post(
            self.url,
            {
                "title": "TrackHire Update",
                "message": "New features are now available.",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

        self.assertEqual(response.data["recipients_count"], 3)

        self.assertFalse(Notification.objects.filter(user=inactive_user).exists())

    @patch("notifications.services.send_email")
    def test_announcement_does_not_send_email(self, mock_send_email):
        self.client.force_authenticate(user=self.admin)

        response = self.client.post(
            self.url,
            {
                "title": "TrackHire Update",
                "message": "New features are now available.",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        mock_send_email.assert_not_called()
