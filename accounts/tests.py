
from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework.authtoken.models import Token

User = get_user_model()


class RegistrationTests(APITestCase):

    def setUp(self):
        self.register_url = "/api/auth/register/"

    def test_user_can_register(self):
        data = {
            "username": "testuser",
            "first_name": "Test",
            "last_name": "User",
            "email": "test@example.com",
            "password": "StrongPass@123",
            "confirm_password": "StrongPass@123",
        }

        response = self.client.post(
            self.register_url,
            data,
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(
            User.objects.filter(username="testuser").exists()
        )

    def test_duplicate_username_is_rejected(self):
        User.objects.create_user(
            username="testuser",
            email="first@example.com",
            password="StrongPass@123",
        )

        data = {
            "username": "testuser",
            "first_name": "Another",
            "last_name": "User",
            "email": "second@example.com",
            "password": "StrongPass@123",
            "confirm_password": "StrongPass@123",
        }

        response = self.client.post(
            self.register_url,
            data,
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_password_mismatch_is_rejected(self):
        data = {
            "username": "testuser",
            "first_name": "Test",
            "last_name": "User",
            "email": "test@example.com",
            "password": "StrongPass@123",
            "confirm_password": "DifferentPass@123",
        }

        response = self.client.post(
            self.register_url,
            data,
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("confirm_password", response.data)


class AuthenticationTests(APITestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="john123",
            first_name="John",
            last_name="David",
            email="john@example.com",
            password="StrongPass@123",
        )

        self.login_url = "/api/auth/login/"
        self.logout_url = "/api/auth/logout/"
        self.profile_url = "/api/auth/me/"

    def test_user_can_login(self):
        data = {
            "username": "john123",
            "password": "StrongPass@123",
        }

        response = self.client.post(
            self.login_url,
            data,
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("token", response.data)
        self.assertEqual(response.data["user"]["username"], "john123")

    def test_login_with_invalid_password(self):
        data = {
            "username": "john123",
            "password": "WrongPassword@123",
        }

        response = self.client.post(
            self.login_url,
            data,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_authenticated_user_can_view_profile(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.get(self.profile_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["username"], "john123")
        self.assertEqual(response.data["first_name"], "John")
        self.assertEqual(response.data["last_name"], "David")

    def test_unauthenticated_user_cannot_view_profile(self):
        response = self.client.get(self.profile_url)

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_authenticated_user_can_update_profile(self):
        self.client.force_authenticate(user=self.user)

        data = {
            "first_name": "Vishnu",
            "last_name": "VR",
        }

        response = self.client.patch(
            self.profile_url,
            data,
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["user"]["first_name"], "Vishnu")
        self.assertEqual(response.data["user"]["last_name"], "VR")

        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, "Vishnu")
        self.assertEqual(self.user.last_name, "VR")


    def test_authenticated_user_can_update_username(self):
        self.client.force_authenticate(user=self.user)

        data = {
            "username": "john_updated",
        }

        response = self.client.patch(
            self.profile_url,
            data,
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["user"]["username"], "john_updated")

        self.user.refresh_from_db()
        self.assertEqual(self.user.username, "john_updated")


    def test_user_cannot_update_email(self):
        self.client.force_authenticate(user=self.user)

        data = {
            "email": "newemail@example.com",
        }

        response = self.client.patch(
            self.profile_url,
            data,
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "john@example.com")


    def test_duplicate_username_is_rejected_during_profile_update(self):
        User.objects.create_user(
            username="anotheruser",
            email="another@example.com",
            password="StrongPass@123",
        )

        self.client.force_authenticate(user=self.user)

        data = {
            "username": "anotheruser",
        }

        response = self.client.patch(
            self.profile_url,
            data,
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


    def test_unauthenticated_user_cannot_update_profile(self):
        data = {
            "first_name": "Vishnu",
        }

        response = self.client.patch(
            self.profile_url,
            data,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_user_can_logout(self):
        Token.objects.create(user=self.user)

        self.client.force_authenticate(user=self.user)

        response = self.client.post(self.logout_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.assertFalse(
            Token.objects.filter(user=self.user).exists()
        )
