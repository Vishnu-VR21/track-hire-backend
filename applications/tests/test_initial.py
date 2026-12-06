from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from rest_framework import status
from rest_framework.test import APITestCase

from ..models import *

User = get_user_model()


class ApplicationAPITests(APITestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="john123",
            email="john@example.com",
            password="StrongPass@123",
        )

        self.other_user = User.objects.create_user(
            username="jane123",
            email="jane@example.com",
            password="StrongPass@123",
        )

        self.list_url = "/api/applications/"

        self.application = Application.objects.create(
            user=self.user,
            company_name="Infosys",
            job_title="Python Developer",
            location="Bengaluru",
            application_date="2026-12-04",
            status=Application.Status.APPLIED,
        )

        self.detail_url = f"/api/applications/{self.application.id}/"

        self.client.force_authenticate(user=self.user)

    def test_user_can_create_application(self):
        data = {
            "company_name": "TCS",
            "job_title": "Django Developer",
            "location": "Hyderabad",
            "application_date": "2026-12-04",
            "status": "APPLIED",
        }

        response = self.client.post(
            self.list_url,
            data,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

        self.assertEqual(
            Application.objects.filter(user=self.user).count(),
            2,
        )

    def test_user_can_list_own_applications(self):
        response = self.client.get(self.list_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(len(response.data), 1)
        self.assertEqual(
            response.data[0]["company_name"],
            "Infosys",
        )

    def test_user_can_retrieve_own_application(self):
        response = self.client.get(self.detail_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["company_name"],
            "Infosys",
        )

    def test_user_can_update_application(self):
        data = {
            "status": "VIEWED",
            "notes": "Recruiter viewed my application.",
        }

        response = self.client.patch(
            self.detail_url,
            data,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.application.refresh_from_db()

        self.assertEqual(
            self.application.status,
            Application.Status.VIEWED,
        )

        self.assertEqual(
            self.application.notes,
            "Recruiter viewed my application.",
        )

    def test_user_can_delete_application(self):
        response = self.client.delete(self.detail_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertFalse(Application.objects.filter(id=self.application.id).exists())

    def test_user_cannot_access_another_users_application(self):
        self.client.force_authenticate(user=self.other_user)

        response = self.client.get(self.detail_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_user_cannot_set_abandoned_status(self):
        data = {
            "status": "ABANDONED",
        }

        response = self.client.patch(
            self.detail_url,
            data,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    
    def test_user_cannot_manually_set_interview_scheduled(self):
        response = self.client.patch(
            self.detail_url,
            {"status": "INTERVIEW_SCHEDULED"},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_user_cannot_manually_set_interviewed(self):
        response = self.client.patch(
            self.detail_url,
            {"status": "INTERVIEWED"},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_user_can_edit_application_already_interviewed(self):
        self.application.status = Application.Status.INTERVIEWED
        self.application.save()

        response = self.client.patch(
            self.detail_url,
            {
                "status": "INTERVIEWED",
                "notes": "Completed all interview rounds.",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.application.refresh_from_db()

        self.assertEqual(
            self.application.status,
            Application.Status.INTERVIEWED,
        )

        self.assertEqual(
            self.application.notes,
            "Completed all interview rounds.",
        )


    def test_unauthenticated_user_cannot_list_applications(self):
        self.client.force_authenticate(user=None)

        response = self.client.get(self.list_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )


class InterviewAPITests(APITestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="interviewuser",
            email="interview@example.com",
            password="StrongPass@123",
        )

        self.other_user = User.objects.create_user(
            username="otheruser",
            email="other@example.com",
            password="StrongPass@123",
        )

        self.application = Application.objects.create(
            user=self.user,
            company_name="Infosys",
            job_title="Python Developer",
            location="Bengaluru",
            application_date="2026-12-04",
            status=Application.Status.APPLIED,
        )

        self.list_url = f"/api/applications/{self.application.id}/interviews/"

        self.client.force_authenticate(user=self.user)

    def test_user_can_create_interview(self):
        data = {
            "interview_date": "2026-12-10",
            "interview_time": "10:30:00",
            "interview_mode": "ONLINE",
            "meeting_link": "https://meet.google.com/abc-defg-hij",
            "notes": "Technical interview.",
        }

        response = self.client.post(
            self.list_url,
            data,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

        self.application.refresh_from_db()

        self.assertEqual(
            self.application.status,
            Application.Status.INTERVIEW_SCHEDULED,
        )

        self.assertEqual(
            Interview.objects.filter(application=self.application).count(),
            1,
        )

    def test_user_can_list_interviews(self):
        Interview.objects.create(
            application=self.application,
            interview_date="2026-12-10",
            interview_time="10:30:00",
            interview_mode=Interview.InterviewMode.ONLINE,
            meeting_link="https://meet.google.com/abc-defg-hij",
        )

        response = self.client.get(self.list_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(len(response.data), 1)

    def test_online_interview_requires_meeting_link(self):
        data = {
            "interview_date": "2026-12-10",
            "interview_time": "10:30:00",
            "interview_mode": "ONLINE",
        }

        response = self.client.post(
            self.list_url,
            data,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_offline_interview_requires_location(self):
        data = {
            "interview_date": "2026-12-10",
            "interview_time": "10:30:00",
            "interview_mode": "OFFLINE",
        }

        response = self.client.post(
            self.list_url,
            data,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_user_can_update_interview(self):
        interview = Interview.objects.create(
            application=self.application,
            interview_date="2026-12-10",
            interview_time="10:30:00",
            interview_mode=Interview.InterviewMode.ONLINE,
            meeting_link="https://meet.google.com/abc-defg-hij",
        )

        detail_url = f"{self.list_url}{interview.id}/"

        response = self.client.patch(
            detail_url,
            {"notes": "Updated interview notes."},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        interview.refresh_from_db()

        self.assertEqual(
            interview.notes,
            "Updated interview notes.",
        )

    def test_user_can_delete_interview(self):
        interview = Interview.objects.create(
            application=self.application,
            interview_date="2026-12-10",
            interview_time="10:30:00",
            interview_mode=Interview.InterviewMode.ONLINE,
            meeting_link="https://meet.google.com/abc-defg-hij",
        )

        detail_url = f"{self.list_url}{interview.id}/"

        response = self.client.delete(detail_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertFalse(Interview.objects.filter(id=interview.id).exists())

    def test_user_cannot_access_another_users_interviews(self):
        interview = Interview.objects.create(
            application=self.application,
            interview_date="2026-12-10",
            interview_time="10:30:00",
            interview_mode=Interview.InterviewMode.ONLINE,
            meeting_link="https://meet.google.com/abc-defg-hij",
        )

        self.client.force_authenticate(user=self.other_user)

        detail_url = f"{self.list_url}{interview.id}/"

        response = self.client.get(detail_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_user_can_retrieve_interview(self):
        interview = Interview.objects.create(
            application=self.application,
            interview_date="2026-12-10",
            interview_time="10:30:00",
            interview_mode=Interview.InterviewMode.ONLINE,
            meeting_link="https://meet.google.com/abc-defg-hij",
        )

        detail_url = f"{self.list_url}{interview.id}/"

        response = self.client.get(detail_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["interview_mode"],
            "ONLINE",
        )

    def test_user_can_fully_update_interview(self):
        interview = Interview.objects.create(
            application=self.application,
            interview_date="2026-12-10",
            interview_time="10:30:00",
            interview_mode=Interview.InterviewMode.ONLINE,
            meeting_link="https://meet.google.com/abc-defg-hij",
        )

        detail_url = f"{self.list_url}{interview.id}/"

        data = {
            "interview_date": "2026-12-12",
            "interview_time": "14:00:00",
            "interview_mode": "OFFLINE",
            "interview_location": "Bengaluru Office",
            "meeting_link": "",
            "notes": "Final technical round.",
        }

        response = self.client.put(
            detail_url,
            data,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        interview.refresh_from_db()

        self.assertEqual(
            str(interview.interview_date),
            "2026-12-12",
        )

        self.assertEqual(
            interview.interview_mode,
            Interview.InterviewMode.OFFLINE,
        )

    def test_unauthenticated_user_cannot_list_interviews(self):
        self.client.force_authenticate(user=None)

        response = self.client.get(self.list_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )


class ApplicationStatusHistoryModelTests(TestCase):

    def setUp(self):
        User = get_user_model()

        self.user = User.objects.create_user(
            username="historyuser",
            email="history@example.com",
            password="TestPassword123!",
        )

        self.application = Application.objects.create(
            user=self.user,
            company_name="Test Company",
            job_title="Python Developer",
            location="Bengaluru",
            application_date=date(2026, 12, 4),
        )

    def test_create_initial_status_history(self):
        history = ApplicationStatusHistory.objects.create(
            application=self.application,
            previous_status="",
            new_status=Application.Status.APPLIED,
            changed_by=self.user,
            change_source=ApplicationStatusHistory.ChangeSource.USER,
            reason="Application created",
        )

        self.assertEqual(history.application, self.application)
        self.assertEqual(history.previous_status, "")
        self.assertEqual(history.new_status, Application.Status.APPLIED)
        self.assertEqual(history.changed_by, self.user)
        self.assertEqual(
            history.change_source,
            ApplicationStatusHistory.ChangeSource.USER,
        )

    def test_create_system_status_history(self):
        history = ApplicationStatusHistory.objects.create(
            application=self.application,
            previous_status=Application.Status.APPLIED,
            new_status=Application.Status.ABANDONED,
            changed_by=None,
            change_source=ApplicationStatusHistory.ChangeSource.SYSTEM,
            reason="Application inactive for 30 days",
        )

        self.assertIsNone(history.changed_by)
        self.assertEqual(
            history.change_source,
            ApplicationStatusHistory.ChangeSource.SYSTEM,
        )
        self.assertEqual(
            history.new_status,
            Application.Status.ABANDONED,
        )

    def test_status_history_string_representation(self):
        history = ApplicationStatusHistory.objects.create(
            application=self.application,
            previous_status=Application.Status.APPLIED,
            new_status=Application.Status.VIEWED,
            changed_by=self.user,
            change_source=ApplicationStatusHistory.ChangeSource.USER,
        )

        self.assertEqual(
            str(history),
            "Test Company: APPLIED → VIEWED",
        )


class ApplicationStatusHistoryAPITests(APITestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="historyapiuser",
            email="historyapi@example.com",
            password="StrongPass@123",
        )

        self.client.force_authenticate(user=self.user)

        self.list_url = "/api/applications/"

        self.application = Application.objects.create(
            user=self.user,
            company_name="Infosys",
            job_title="Python Developer",
            location="Bengaluru",
            application_date="2026-12-04",
            status=Application.Status.APPLIED,
        )

        self.detail_url = f"/api/applications/{self.application.id}/"

        self.interview_url = f"/api/applications/{self.application.id}/interviews/"

    def test_creating_application_records_initial_status(self):
        data = {
            "company_name": "TCS",
            "job_title": "Django Developer",
            "location": "Hyderabad",
            "application_date": "2026-12-04",
            "status": "APPLIED",
        }

        response = self.client.post(
            self.list_url,
            data,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

        application = Application.objects.get(
            company_name="TCS",
            user=self.user,
        )

        history = ApplicationStatusHistory.objects.get(
            application=application,
        )

        self.assertEqual(history.previous_status, "")
        self.assertEqual(
            history.new_status,
            Application.Status.APPLIED,
        )
        self.assertEqual(history.changed_by, self.user)
        self.assertEqual(
            history.change_source,
            ApplicationStatusHistory.ChangeSource.USER,
        )

    def test_changing_application_status_records_history(self):
        response = self.client.patch(
            self.detail_url,
            {"status": "VIEWED"},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        history = ApplicationStatusHistory.objects.get(
            application=self.application,
        )

        self.assertEqual(
            history.previous_status,
            Application.Status.APPLIED,
        )
        self.assertEqual(
            history.new_status,
            Application.Status.VIEWED,
        )
        self.assertEqual(history.changed_by, self.user)
        self.assertEqual(
            history.change_source,
            ApplicationStatusHistory.ChangeSource.USER,
        )

    def test_updating_other_fields_does_not_create_status_history(self):
        response = self.client.patch(
            self.detail_url,
            {"notes": "Recruiter viewed my profile."},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            ApplicationStatusHistory.objects.filter(
                application=self.application,
            ).count(),
            0,
        )

    def test_creating_interview_records_status_history(self):
        data = {
            "interview_date": "2026-12-10",
            "interview_time": "10:30:00",
            "interview_mode": "ONLINE",
            "meeting_link": "https://meet.google.com/abc-defg-hij",
        }

        response = self.client.post(
            self.interview_url,
            data,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

        history = ApplicationStatusHistory.objects.get(
            application=self.application,
        )

        self.assertEqual(
            history.previous_status,
            Application.Status.APPLIED,
        )
        self.assertEqual(
            history.new_status,
            Application.Status.INTERVIEW_SCHEDULED,
        )
        self.assertEqual(history.changed_by, self.user)

    def test_creating_another_interview_does_not_duplicate_status_history(self):
        data = {
            "interview_date": "2026-12-10",
            "interview_time": "10:30:00",
            "interview_mode": "ONLINE",
            "meeting_link": "https://meet.google.com/abc-defg-hij",
        }

        first_response = self.client.post(
            self.interview_url,
            data,
            format="json",
        )

        self.assertEqual(
            first_response.status_code,
            status.HTTP_201_CREATED,
        )

        second_data = {
            **data,
            "interview_date": "2026-12-15",
            "interview_time": "14:00:00",
        }

        second_response = self.client.post(
            self.interview_url,
            second_data,
            format="json",
        )

        self.assertEqual(
            second_response.status_code,
            status.HTTP_201_CREATED,
        )

        self.assertEqual(
            ApplicationStatusHistory.objects.filter(
                application=self.application,
            ).count(),
            1,
        )


class ApplicationStatusHistoryEndpointTests(APITestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="historyendpoint",
            email="historyendpoint@example.com",
            password="StrongPass@123",
        )

        self.other_user = User.objects.create_user(
            username="anotheruser",
            email="another@example.com",
            password="StrongPass@123",
        )

        self.application = Application.objects.create(
            user=self.user,
            company_name="Infosys",
            job_title="Python Developer",
            location="Bengaluru",
            application_date="2026-12-04",
        )

        self.url = f"/api/applications/{self.application.id}/history/"

        self.client.force_authenticate(user=self.user)

    def create_history(self, previous_status, new_status):
        return ApplicationStatusHistory.objects.create(
            application=self.application,
            previous_status=previous_status,
            new_status=new_status,
            changed_by=self.user,
            change_source=ApplicationStatusHistory.ChangeSource.USER,
            reason="Test status change",
        )

    def test_user_can_view_own_application_history(self):
        self.create_history(
            Application.Status.APPLIED,
            Application.Status.VIEWED,
        )

        response = self.client.get(self.url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(len(response.data), 1)
        self.assertEqual(
            response.data[0]["new_status"],
            Application.Status.VIEWED,
        )
        self.assertEqual(
            response.data[0]["changed_by_username"],
            self.user.username,
        )

    def test_history_is_returned_newest_first(self):
        older = self.create_history(
            Application.Status.APPLIED,
            Application.Status.VIEWED,
        )

        newer = self.create_history(
            Application.Status.VIEWED,
            Application.Status.ASSESSMENT,
        )

        response = self.client.get(self.url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data[0]["id"],
            newer.id,
        )

        self.assertEqual(
            response.data[1]["id"],
            older.id,
        )

    def test_user_cannot_view_another_users_history(self):
        self.client.force_authenticate(user=self.other_user)

        response = self.client.get(self.url)

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_unauthenticated_user_cannot_view_history(self):
        self.client.force_authenticate(user=None)

        response = self.client.get(self.url)

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_history_endpoint_does_not_allow_post(self):
        response = self.client.post(
            self.url,
            {
                "new_status": "VIEWED",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_405_METHOD_NOT_ALLOWED,
        )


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

    def test_followup_defaults_to_pending(self):
        followup = self.create_followup()

        self.assertEqual(
            followup.status,
            FollowUp.Status.PENDING,
        )

        self.assertIsNone(followup.completed_at)

    def test_followup_stores_due_and_expiry_dates(self):
        followup = self.create_followup()

        self.assertEqual(followup.due_at, self.due_at)
        self.assertEqual(followup.expires_at, self.expires_at)

    def test_followup_can_be_marked_completed(self):
        followup = self.create_followup()

        completed_at = timezone.now()

        followup.status = FollowUp.Status.COMPLETED
        followup.completed_at = completed_at
        followup.save()

        followup.refresh_from_db()

        self.assertEqual(
            followup.status,
            FollowUp.Status.COMPLETED,
        )

        self.assertEqual(
            followup.completed_at,
            completed_at,
        )

    def test_followup_can_be_marked_expired(self):
        followup = self.create_followup()

        followup.status = FollowUp.Status.EXPIRED
        followup.save()

        followup.refresh_from_db()

        self.assertEqual(
            followup.status,
            FollowUp.Status.EXPIRED,
        )

    def test_application_cannot_have_two_pending_followups(self):
        self.create_followup()

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.create_followup()

    def test_application_can_have_multiple_completed_followups(self):
        first_followup = self.create_followup(
            status=FollowUp.Status.COMPLETED,
            completed_at=timezone.now(),
        )

        second_followup = self.create_followup(
            status=FollowUp.Status.COMPLETED,
            due_at=self.due_at + timedelta(days=21),
            expires_at=self.expires_at + timedelta(days=21),
            completed_at=timezone.now(),
        )

        self.assertEqual(
            FollowUp.objects.filter(
                application=self.application,
                status=FollowUp.Status.COMPLETED,
            ).count(),
            2,
        )

        self.assertNotEqual(
            first_followup.id,
            second_followup.id,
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

        self.list_url = f"/api/applications/{self.application.id}/followups/"

        self.complete_url = f"{self.list_url}{self.followup.id}/complete/"

        self.client.force_authenticate(user=self.user)

    def test_user_can_list_own_followups(self):
        response = self.client.get(self.list_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(len(response.data), 1)
        self.assertEqual(
            response.data[0]["id"],
            self.followup.id,
        )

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
            {"notes": "Sent a follow-up email to the recruiter."},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.followup.refresh_from_db()

        self.assertEqual(
            self.followup.status,
            FollowUp.Status.COMPLETED,
        )

        self.assertIsNotNone(self.followup.completed_at)
        self.assertEqual(
            self.followup.notes,
            "Sent a follow-up email to the recruiter.",
        )

    def test_completing_followup_does_not_change_application_status(self):
        original_status = self.application.status

        response = self.client.post(
            self.complete_url,
            {},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.application.refresh_from_db()

        self.assertEqual(
            self.application.status,
            original_status,
        )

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
