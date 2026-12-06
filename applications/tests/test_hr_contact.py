
from datetime import date

from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase

from ..models import Application, HRContact


User = get_user_model()


class HRContactAPITests(APITestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="testuser",
            email="test@example.com",
            password="TestPassword123!",
        )

        self.other_user = User.objects.create_user(
            username="otheruser",
            email="other@example.com",
            password="TestPassword123!",
        )

        self.application = Application.objects.create(
            user=self.user,
            company_name="Google",
            job_title="Python Developer",
            location="Bangalore",
            application_date=date.today(),
        )

        self.other_application = Application.objects.create(
            user=self.other_user,
            company_name="Microsoft",
            job_title="Frontend Developer",
            location="Hyderabad",
            application_date=date.today(),
        )

        self.client.force_authenticate(user=self.user)

        self.list_url = (
            f"/api/applications/{self.application.id}/hr-contacts/"
        )

    def create_contact(self, application=None, **kwargs):
        return HRContact.objects.create(
            application=application or self.application,
            **kwargs,
        )

    def test_user_can_list_own_hr_contacts(self):
        self.create_contact(hr_name="Rahul")

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["hr_name"], "Rahul")

    def test_user_can_create_hr_contact(self):
        payload = {
            "hr_name": "Rahul",
            "hr_email": "rahul@example.com",
            "hr_profile_url": "https://example.com/profile",
            "hr_contact_url": "https://example.com/contact",
            "is_primary": True,
        }

        response = self.client.post(
            self.list_url,
            payload,
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(HRContact.objects.count(), 1)

        contact = HRContact.objects.get()

        self.assertEqual(contact.application, self.application)
        self.assertTrue(contact.is_primary)

    def test_user_cannot_list_another_users_contacts(self):
        url = (
            f"/api/applications/{self.other_application.id}/hr-contacts/"
        )

        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_user_cannot_create_contact_for_another_users_application(self):
        url = (
            f"/api/applications/{self.other_application.id}/hr-contacts/"
        )

        response = self.client.post(
            url,
            {"hr_name": "Unauthorized Contact"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(HRContact.objects.count(), 0)

    def test_user_can_retrieve_own_contact(self):
        contact = self.create_contact(hr_name="Rahul")

        url = f"/api/applications/hr-contacts/{contact.id}/"

        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["hr_name"], "Rahul")

    def test_user_can_update_own_contact(self):
        contact = self.create_contact(hr_name="Rahul")

        url = f"/api/applications/hr-contacts/{contact.id}/"

        response = self.client.patch(
            url,
            {"hr_name": "Rahul Updated"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        contact.refresh_from_db()

        self.assertEqual(contact.hr_name, "Rahul Updated")

    def test_user_cannot_update_another_users_contact(self):
        contact = self.create_contact(
            application=self.other_application,
            hr_name="Other Contact",
        )

        url = f"/api/applications/hr-contacts/{contact.id}/"

        response = self.client.patch(
            url,
            {"hr_name": "Unauthorized Update"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

        contact.refresh_from_db()

        self.assertEqual(contact.hr_name, "Other Contact")

    def test_user_can_delete_own_contact(self):
        contact = self.create_contact(hr_name="Rahul")

        url = f"/api/applications/hr-contacts/{contact.id}/"

        response = self.client.delete(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(
            HRContact.objects.filter(pk=contact.id).exists()
        )

    def test_user_cannot_delete_another_users_contact(self):
        contact = self.create_contact(
            application=self.other_application,
            hr_name="Other Contact",
        )

        url = f"/api/applications/hr-contacts/{contact.id}/"

        response = self.client.delete(url)

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertTrue(
            HRContact.objects.filter(pk=contact.id).exists()
        )

    def test_multiple_contacts_can_belong_to_same_application(self):
        self.create_contact(hr_name="Rahul")
        self.create_contact(hr_name="Priya")

        self.assertEqual(
            HRContact.objects.filter(
                application=self.application
            ).count(),
            2,
        )

    def test_new_primary_contact_replaces_existing_primary(self):
        first_contact = self.create_contact(
            hr_name="Rahul",
            is_primary=True,
        )

        response = self.client.post(
            self.list_url,
            {
                "hr_name": "Priya",
                "is_primary": True,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        first_contact.refresh_from_db()

        second_contact = HRContact.objects.get(hr_name="Priya")

        self.assertFalse(first_contact.is_primary)
        self.assertTrue(second_contact.is_primary)

    def test_updating_contact_to_primary_replaces_existing_primary(self):
        first_contact = self.create_contact(
            hr_name="Rahul",
            is_primary=True,
        )

        second_contact = self.create_contact(
            hr_name="Priya",
            is_primary=False,
        )

        url = f"/api/applications/hr-contacts/{second_contact.id}/"

        response = self.client.patch(
            url,
            {"is_primary": True},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        first_contact.refresh_from_db()
        second_contact.refresh_from_db()

        self.assertFalse(first_contact.is_primary)
        self.assertTrue(second_contact.is_primary)

    def test_unauthenticated_user_cannot_access_hr_contacts(self):
        self.client.force_authenticate(user=None)

        response = self.client.get(self.list_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_deleting_application_deletes_its_hr_contacts(self):
        self.create_contact(hr_name="Rahul")
        self.create_contact(hr_name="Priya")

        self.application.delete()

        self.assertEqual(
            HRContact.objects.filter(
                application_id=self.application.id
            ).count(),
            0,
        )
