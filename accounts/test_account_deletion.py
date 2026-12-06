
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.urls import reverse

from rest_framework import status
from rest_framework.test import APITestCase

from .models import AccountDeletionRecord


User = get_user_model()


class AccountDeletionTests(APITestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="deleteuser",
            email="deleteuser@example.com",
            password="StrongPass@123",
        )

        self.url = reverse("delete-account")
        self.client.force_authenticate(user=self.user)

    @patch("accounts.views.send_email")
    def test_user_can_delete_account_with_reason(self, mock_send_email):
        mock_send_email.return_value = object()

        user_id = self.user.id

        response = self.client.post(
            self.url,
            {"reason": "I no longer need this platform."},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.assertFalse(
            User.objects.filter(id=user_id).exists()
        )

        record = AccountDeletionRecord.objects.get(
            username="deleteuser"
        )

        self.assertEqual(
            record.reason,
            "I no longer need this platform.",
        )

        mock_send_email.assert_called_once()

        self.assertEqual(
            mock_send_email.call_args.kwargs["to_email"],
            "deleteuser@example.com",
        )

    @patch("accounts.views.send_email")
    def test_user_can_delete_account_without_reason(self, mock_send_email):
        mock_send_email.return_value = object()

        user_id = self.user.id

        response = self.client.post(
            self.url,
            {"reason": ""},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.assertFalse(
            User.objects.filter(id=user_id).exists()
        )

        record = AccountDeletionRecord.objects.get(
            username="deleteuser"
        )

        self.assertEqual(record.reason, "")

        mock_send_email.assert_called_once()

    def test_invalid_reason_does_not_delete_account(self):
        user_id = self.user.id

        response = self.client.post(
            self.url,
            {"reason": ["invalid", "data"]},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.assertTrue(
            User.objects.filter(id=user_id).exists()
        )

        self.assertFalse(
            AccountDeletionRecord.objects.exists()
        )

    def test_unauthenticated_user_cannot_delete_account(self):
        self.client.force_authenticate(user=None)

        response = self.client.post(
            self.url,
            {"reason": "Testing"},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )
