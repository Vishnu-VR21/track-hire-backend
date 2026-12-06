from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework import status
from django.contrib.auth import authenticate
from rest_framework.authtoken.models import Token
from rest_framework.permissions import IsAuthenticated
from django.utils import timezone
from django.db import transaction
from .serializers import *
from .models import *
import logging
from notifications.email_service import send_email

from django.contrib.auth import get_user_model

logger = logging.getLogger(__name__)

@api_view(["POST"])
@permission_classes([AllowAny])
def register_user(request):
    serializer = RegisterSerializer(data=request.data)

    if serializer.is_valid():
        user = serializer.save()

        return Response(
            {
                "message": "Registration successful.",
                "user": {
                    "id": user.id,
                    "username": user.username,
                    "first_name": user.first_name,
                    "last_name": user.last_name,
                    "email": user.email,
                },
            },
            status=status.HTTP_201_CREATED,
        )

    return Response(
        serializer.errors,
        status=status.HTTP_400_BAD_REQUEST,
    )


@api_view(["POST"])
@permission_classes([AllowAny])
def login_user(request):
    serializer = LoginSerializer(data=request.data)

    if not serializer.is_valid():
        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST,
        )

    username = serializer.validated_data["username"]
    password = serializer.validated_data["password"]

    user = authenticate(
        request,
        username=username,
        password=password,
    )

    if user is None:
        return Response(
            {"message": "Invalid username or password."},
            status=status.HTTP_401_UNAUTHORIZED,
        )

    if not user.is_active:

        return Response(
            {"message": "This account is inactive."},
            status=status.HTTP_403_FORBIDDEN,
        )

    user.last_activity_at = timezone.now()
    user.save(update_fields=["last_activity_at"])

    token, created = Token.objects.get_or_create(user=user)

    return Response(
        {
            "message": "Login successful.",
            "token": token.key,
            "user": {
                "id": user.id,
                "username": user.username,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "email": user.email,
            },
        },
        status=status.HTTP_200_OK,
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def logout_user(request):
    Token.objects.filter(user=request.user).delete()

    return Response(
        {"message": "Logout successful."},
        status=status.HTTP_200_OK,
    )



@api_view(["GET", "PATCH"])
@permission_classes([IsAuthenticated])
def current_user(request):

    if request.method == "GET":
        serializer = UserProfileSerializer(request.user)

        return Response(
            serializer.data,
            status=status.HTTP_200_OK,
        )

    serializer = UserProfileSerializer(
        request.user,
        data=request.data,
        partial=True,
    )

    if serializer.is_valid():
        serializer.save()

        return Response(
            {
                "message": "Profile updated successfully.",
                "user": serializer.data,
            },
            status=status.HTTP_200_OK,
        )

    return Response(
        serializer.errors,
        status=status.HTTP_400_BAD_REQUEST,
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def delete_account(request):
    reason = request.data.get("reason", "")

    if reason is None:
        reason = ""

    if not isinstance(reason, str):
        return Response(
            {"error": "Reason must be a text value."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    reason = reason.strip()

    # Capture these before deleting the user.
    user = request.user
    username = user.username
    email = user.email

    with transaction.atomic():
        AccountDeletionRecord.objects.create(
            username=username,
            reason=reason,
        )

        user.delete()

    # Send confirmation after the database transaction commits.
    try:
        email_response = send_email(
            to_email=email,
            subject="Your TrackHire account has been deleted",
            html_content=(
                f"<h2>Account deleted</h2>"
                f"<p>Hello {username},</p>"
                "<p>Your TrackHire account has been permanently deleted "
                "as requested.</p>"
                "<p>Thank you for using TrackHire.</p>"
            ),
            text_content=(
                f"Hello {username},\n\n"
                "Your TrackHire account has been permanently deleted "
                "as requested.\n\n"
                "Thank you for using TrackHire."
            ),
        )

        if email_response is None:
            logger.error(
                "Account deletion confirmation email failed for user: %s",
                username,
            )

    except Exception:
        logger.exception(
            "Unexpected error sending account deletion confirmation to user: %s",
            username,
        )

    return Response(
        {"message": "Your account has been permanently deleted."},
        status=status.HTTP_200_OK,
    )

@api_view(["GET"])
@permission_classes([IsAuthenticated])
def admin_user_list(request):
    if not (request.user.is_staff or request.user.is_superuser):
        return Response(
            {"error": "You do not have permission to access this resource."},
            status=status.HTTP_403_FORBIDDEN,
        )

    User = get_user_model()

    users = User.objects.filter(
        is_staff=False,
        is_superuser=False,
    ).order_by("-date_joined")

    serializer = UserProfileSerializer(users, many=True)

    return Response(
        serializer.data,
        status=status.HTTP_200_OK,
    )