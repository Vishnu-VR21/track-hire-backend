
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone

from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase


User = get_user_model()


class ActivityTrackingAuthenticationTests(APITestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="activityuser",
            email="activity@example.com",
            password="StrongPass@123",
        )

        self.token = Token.objects.create(user=self.user)
        self.profile_url = "/api/auth/me/"

    def test_authenticated_request_updates_last_activity(self):
        old_activity = timezone.now() - timedelta(hours=2)

        User.objects.filter(pk=self.user.pk).update(
            last_activity_at=old_activity
        )

        self.client.credentials(
            HTTP_AUTHORIZATION=f"Token {self.token.key}"
        )

        response = self.client.get(self.profile_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.user.refresh_from_db()

        self.assertGreater(
            self.user.last_activity_at,
            old_activity,
        )

    def test_activity_timestamp_is_not_updated_within_one_hour(self):
        recent_activity = timezone.now() - timedelta(minutes=30)

        User.objects.filter(pk=self.user.pk).update(
            last_activity_at=recent_activity
        )

        self.client.credentials(
            HTTP_AUTHORIZATION=f"Token {self.token.key}"
        )

        response = self.client.get(self.profile_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.user.refresh_from_db()

        self.assertEqual(
            self.user.last_activity_at,
            recent_activity,
        )

    def test_unauthenticated_request_does_not_update_activity(self):
        old_activity = timezone.now() - timedelta(hours=2)

        User.objects.filter(pk=self.user.pk).update(
            last_activity_at=old_activity
        )

        response = self.client.get(self.profile_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

        self.user.refresh_from_db()

        self.assertEqual(
            self.user.last_activity_at,
            old_activity,
        )

    def test_successful_login_updates_last_activity(self):
        old_activity = timezone.now() - timedelta(days=10)

        User.objects.filter(pk=self.user.pk).update(
            last_activity_at=old_activity
        )

        response = self.client.post(
            "/api/auth/login/",
            {
                "username": "activityuser",
                "password": "StrongPass@123",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.user.refresh_from_db()

        self.assertGreater(
            self.user.last_activity_at,
            old_activity,
        )