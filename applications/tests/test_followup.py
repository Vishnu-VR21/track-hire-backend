
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from rest_framework import status
from rest_framework.test import APITestCase

from ..models import *

User = get_user_model()


class FollowUpModelTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="followupuser",
            email="followup@example.com",
            password="StrongPass@123",
        )

        self.application = Application.objects.create(
            user=self.user,
            company_name="Infosys",
            job_title="Python Developer",
            location="Bengaluru",
            application_date=date(2026, 12, 4),
            status=Application.Status.APPLIED,
        )

        self.due_at = timezone.now()
        self.expires_at = self.due_at + timedelta(days=14)

    def create_followup(self, **kwargs):
        defaults = {
            "application": self.application,
            "due_at": self.due_at,
            "expires_at": self.expires_at,
        }
        defaults.update(kwargs)
        return FollowUp.objects.create(**defaults)

    def test_default_status_is_pending(self):
        followup = self.create_followup()

        self.assertEqual(
            followup.status,
            FollowUp.Status.PENDING,
        )

    def test_followup_stores_due_and_expiry_dates(self):
        followup = self.create_followup()

        self.assertEqual(followup.due_at, self.due_at)
        self.assertEqual(followup.expires_at, self.expires_at)

    def test_followup_can_be_marked_completed(self):
        followup = self.create_followup()

        followup.status = FollowUp.Status.COMPLETED
        followup.completed_at = timezone.now()
        followup.save()

        followup.refresh_from_db()

        self.assertEqual(
            followup.status,
            FollowUp.Status.COMPLETED,
        )
        self.assertIsNotNone(followup.completed_at)

    def test_followup_can_be_marked_expired(self):
        followup = self.create_followup()

        followup.status = FollowUp.Status.EXPIRED
        followup.save()

        followup.refresh_from_db()

        self.assertEqual(
            followup.status,
            FollowUp.Status.EXPIRED,
        )

    def test_only_one_pending_followup_per_application(self):
        self.create_followup()

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.create_followup()

    def test_multiple_completed_followups_are_allowed(self):
        self.create_followup(
            status=FollowUp.Status.COMPLETED,
            completed_at=timezone.now(),
        )

        self.create_followup(
            status=FollowUp.Status.COMPLETED,
            completed_at=timezone.now(),
        )

        self.assertEqual(
            FollowUp.objects.filter(
                application=self.application,
                status=FollowUp.Status.COMPLETED,
            ).count(),
            2,
        )


class FollowUpAPITests(APITestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="followupapiuser",
            email="followupapi@example.com",
            password="StrongPass@123",
        )

        self.other_user = User.objects.create_user(
            username="otherfollowupuser",
            email="otherfollowup@example.com",
            password="StrongPass@123",
        )

        self.application = Application.objects.create(
            user=self.user,
            company_name="Infosys",
            job_title="Python Developer",
            location="Bengaluru",
            application_date=date(2026, 12, 4),
            status=Application.Status.APPLIED,
        )

        self.followup = FollowUp.objects.create(
            application=self.application,
            due_at=timezone.now(),
            expires_at=timezone.now() + timedelta(days=14),
        )

        self.list_url = (
            f"/api/applications/{self.application.id}/followups/"
        )

        self.complete_url = (
            f"{self.list_url}{self.followup.id}/complete/"
        )

        self.client.force_authenticate(user=self.user)

    def test_user_can_list_own_followups(self):
        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)

    def test_user_cannot_list_another_users_followups(self):
        self.client.force_authenticate(user=self.other_user)

        response = self.client.get(self.list_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_user_can_complete_pending_followup(self):
        response = self.client.post(
            self.complete_url,
            {"notes": "Contacted the recruiter."},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.followup.refresh_from_db()

        self.assertEqual(
            self.followup.status,
            FollowUp.Status.COMPLETED,
        )

        self.assertIsNotNone(self.followup.completed_at)

    def test_completing_followup_does_not_change_application_status(self):
        original_status = self.application.status

        response = self.client.post(
            self.complete_url,
            {},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.application.refresh_from_db()

        self.assertEqual(self.application.status, original_status)

    def test_expired_followup_cannot_be_completed(self):
        self.followup.expires_at = timezone.now() - timedelta(days=1)
        self.followup.save(update_fields=["expires_at"])

        response = self.client.post(
            self.complete_url,
            {},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.followup.refresh_from_db()

        self.assertEqual(
            self.followup.status,
            FollowUp.Status.EXPIRED,
        )

    def test_already_completed_followup_cannot_be_completed_again(self):
        self.followup.status = FollowUp.Status.COMPLETED
        self.followup.completed_at = timezone.now()
        self.followup.save()

        response = self.client.post(
            self.complete_url,
            {},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_user_cannot_complete_another_users_followup(self):
        self.client.force_authenticate(user=self.other_user)

        response = self.client.post(
            self.complete_url,
            {},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_unauthenticated_user_cannot_list_followups(self):
        self.client.force_authenticate(user=None)

        response = self.client.get(self.list_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )


class FollowUpEmailDraftAPITests(APITestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="draftuser",
            first_name="Vishnu",
            email="draft@example.com",
            password="StrongPass@123",
        )

        self.application = Application.objects.create(
            user=self.user,
            company_name="Infosys",
            job_title="Python Developer",
            location="Bengaluru",
            application_date=date(2026, 12, 4),
            status=Application.Status.APPLIED,
            hr_name="Rahul",
        )

        self.followup = FollowUp.objects.create(
            application=self.application,
            due_at=timezone.now() - timedelta(minutes=1),
            expires_at=timezone.now() + timedelta(days=14),
        )

        self.url = (
            f"/api/applications/{self.application.id}/"
            "generate-followup-email/"
        )

        self.client.force_authenticate(user=self.user)

    def test_user_can_generate_followup_email_draft(self):
        response = self.client.post(self.url, {}, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.assertIn("subject", response.data)
        self.assertIn("body", response.data)

        self.assertIn("Infosys", response.data["subject"])
        self.assertIn("Python Developer", response.data["subject"])
        self.assertIn("Rahul", response.data["body"])

    def test_generating_draft_does_not_complete_followup(self):
        response = self.client.post(self.url, {}, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.followup.refresh_from_db()

        self.assertEqual(
            self.followup.status,
            FollowUp.Status.PENDING,
        )

        self.assertIsNone(self.followup.completed_at)

    def test_draft_cannot_be_generated_without_pending_followup(self):
        self.followup.status = FollowUp.Status.COMPLETED
        self.followup.completed_at = timezone.now()
        self.followup.save()

        response = self.client.post(self.url, {}, format="json")

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_draft_cannot_be_generated_before_due_date(self):
        self.followup.due_at = timezone.now() + timedelta(days=1)
        self.followup.save(update_fields=["due_at"])

        response = self.client.post(self.url, {}, format="json")

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_expired_followup_cannot_generate_draft(self):
        self.followup.expires_at = timezone.now() - timedelta(days=1)
        self.followup.save(update_fields=["expires_at"])

        response = self.client.post(self.url, {}, format="json")

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.followup.refresh_from_db()

        self.assertEqual(
            self.followup.status,
            FollowUp.Status.EXPIRED,
        )

    def test_unsupported_application_status_cannot_generate_draft(self):
        self.application.status = Application.Status.REJECTED
        self.application.save(update_fields=["status"])

        response = self.client.post(self.url, {}, format="json")

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_user_cannot_generate_another_users_draft(self):
        other_user = User.objects.create_user(
            username="otherdraftuser",
            email="otherdraft@example.com",
            password="StrongPass@123",
        )

        self.client.force_authenticate(user=other_user)

        response = self.client.post(self.url, {}, format="json")

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_unauthenticated_user_cannot_generate_draft(self):
        self.client.force_authenticate(user=None)

        response = self.client.post(self.url, {}, format="json")

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )
