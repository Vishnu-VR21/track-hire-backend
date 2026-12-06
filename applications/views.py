from django.db import transaction
from django.utils import timezone
from datetime import datetime, timedelta
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status

from .models import *
from .serializers import *


def record_status_change(
    *,
    application,
    previous_status,
    new_status,
    changed_by,
    reason,
):
    """
    Create a history record only when the application status changes.
    """

    if previous_status == new_status:
        return

    ApplicationStatusHistory.objects.create(
        application=application,
        previous_status=previous_status,
        new_status=new_status,
        changed_by=changed_by,
        change_source=ApplicationStatusHistory.ChangeSource.USER,
        reason=reason,
    )


def sync_application_interview_status(application, changed_by=None):
    """
    Interview rounds must not automatically change the main
    application status.

    Application status is controlled independently.
    """
    return


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def application_list_create(request):

    if request.method == "GET":
        applications = Application.objects.filter(user=request.user).order_by(
            "-created_at"
        )

        serializer = ApplicationSerializer(
            applications,
            many=True,
        )

        return Response(
            serializer.data,
            status=status.HTTP_200_OK,
        )

    serializer = ApplicationSerializer(data=request.data)

    if serializer.is_valid():
        with transaction.atomic():
            application = serializer.save(user=request.user)

            record_status_change(
                application=application,
                previous_status="",
                new_status=application.status,
                changed_by=request.user,
                reason="Application created.",
            )

        return Response(
            ApplicationSerializer(application).data,
            status=status.HTTP_201_CREATED,
        )

    return Response(
        serializer.errors,
        status=status.HTTP_400_BAD_REQUEST,
    )

@api_view(["GET", "PUT", "PATCH", "DELETE"])
@permission_classes([IsAuthenticated])
def application_detail(request, pk):

    try:
        application = Application.objects.get(
            pk=pk,
            user=request.user,
        )
    except Application.DoesNotExist:
        return Response(
            {"message": "Application not found."},
            status=status.HTTP_404_NOT_FOUND,
        )

    if request.method == "GET":
        serializer = ApplicationSerializer(application)

        return Response(
            serializer.data,
            status=status.HTTP_200_OK,
        )

    if request.method in ["PUT", "PATCH"]:
        previous_status = application.status

        serializer = ApplicationSerializer(
            application,
            data=request.data,
            partial=request.method == "PATCH",
        )

        if serializer.is_valid():
            with transaction.atomic():
                updated_application = serializer.save()

                record_status_change(
                    application=updated_application,
                    previous_status=previous_status,
                    new_status=updated_application.status,
                    changed_by=request.user,
                    reason="Application status updated by user.",
                )

            return Response(
                ApplicationSerializer(updated_application).data,
                status=status.HTTP_200_OK,
            )

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST,
        )

    if request.method == "DELETE":
        application.delete()

        return Response(
            {"message": "Application deleted successfully."},
            status=status.HTTP_200_OK,
        )


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def interview_list_create(request, application_pk):

    try:
        application = Application.objects.get(
            pk=application_pk,
            user=request.user,
        )
    except Application.DoesNotExist:
        return Response(
            {"message": "Application not found."},
            status=status.HTTP_404_NOT_FOUND,
        )

    if request.method == "GET":
        interviews = application.interviews.all().order_by(
            "interview_date",
            "interview_time",
            "id",
        )

        serializer = InterviewSerializer(
            interviews,
            many=True,
        )

        return Response(
            serializer.data,
            status=status.HTTP_200_OK,
        )

    serializer = InterviewSerializer(data=request.data)

    if not serializer.is_valid():
        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST,
        )

    with transaction.atomic():
        application = Application.objects.select_for_update().get(
            pk=application_pk,
            user=request.user,
        )

        interview = serializer.save(application=application)

        sync_application_interview_status(
            application=application,
            changed_by=request.user,
        )

    return Response(
        InterviewSerializer(interview).data,
        status=status.HTTP_201_CREATED,
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def all_interviews(request):
    interviews = (
        Interview.objects
        .filter(application__user=request.user)
        .select_related("application")
        .order_by("interview_date", "interview_time", "id")
    )

    interview_status = request.query_params.get("status")

    if interview_status:
        valid_statuses = [
            choice[0] for choice in Interview.RoundStatus.choices
        ]

        if interview_status not in valid_statuses:
            return Response(
                {"message": "Invalid interview status."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        interviews = interviews.filter(status=interview_status)

    serializer = InterviewSerializer(interviews, many=True)

    results = []

    for interview, serialized_interview in zip(
        interviews,
        serializer.data,
    ):
        item = dict(serialized_interview)

        item["application_details"] = {
            "id": interview.application.id,
            "company_name": interview.application.company_name,
            "job_title": interview.application.job_title,
            "location": interview.application.location,
            "status": interview.application.status,
        }

        results.append(item)

    return Response(results, status=status.HTTP_200_OK)



@api_view(["GET", "PUT", "PATCH", "DELETE"])
@permission_classes([IsAuthenticated])
def interview_detail(request, application_pk, interview_pk):

    if request.method == "GET":
        interview = Interview.objects.filter(
            pk=interview_pk,
            application__pk=application_pk,
            application__user=request.user,
        ).first()

        if interview is None:
            return Response(
                {"message": "Interview not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(
            InterviewSerializer(interview).data,
            status=status.HTTP_200_OK,
        )

    with transaction.atomic():
        application = (
            Application.objects.select_for_update()
            .filter(
                pk=application_pk,
                user=request.user,
            )
            .first()
        )

        if application is None:
            return Response(
                {"message": "Application not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        interview = Interview.objects.filter(
            pk=interview_pk,
            application=application,
        ).first()

        if interview is None:
            return Response(
                {"message": "Interview not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        if request.method in ["PUT", "PATCH"]:

            if interview.status != Interview.RoundStatus.SCHEDULED:
                return Response(
                    {"message": ("Only scheduled interview rounds can be edited.")},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            serializer = InterviewSerializer(
                interview,
                data=request.data,
                partial=request.method == "PATCH",
            )

            if not serializer.is_valid():
                return Response(
                    serializer.errors,
                    status=status.HTTP_400_BAD_REQUEST,
                )

            serializer.save()

            sync_application_interview_status(
                application=application,
                changed_by=request.user,
            )

            response_data = serializer.data

        else:
            interview.delete()

            sync_application_interview_status(
                application=application,
                changed_by=request.user,
            )

            response_data = {"message": "Interview deleted successfully."}

    return Response(
        response_data,
        status=status.HTTP_200_OK,
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def complete_interview_round(request, application_pk, interview_pk):

    with transaction.atomic():
        application = (
            Application.objects.select_for_update()
            .filter(
                pk=application_pk,
                user=request.user,
            )
            .first()
        )

        if application is None:
            return Response(
                {"message": "Application not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        interview = Interview.objects.filter(
            pk=interview_pk,
            application=application,
        ).first()

        if interview is None:
            return Response(
                {"message": "Interview not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        if interview.status != Interview.RoundStatus.SCHEDULED:
            return Response(
                {"message": ("Only scheduled interview rounds can be completed.")},
                status=status.HTTP_400_BAD_REQUEST,
            )

        interview.status = Interview.RoundStatus.COMPLETED
        interview.save(update_fields=["status", "updated_at"])

        sync_application_interview_status(
            application=application,
            changed_by=request.user,
        )

        serializer = InterviewSerializer(interview)

    return Response(
        serializer.data,
        status=status.HTTP_200_OK,
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def cancel_interview_round(request, application_pk, interview_pk):

    with transaction.atomic():
        application = (
            Application.objects.select_for_update()
            .filter(
                pk=application_pk,
                user=request.user,
            )
            .first()
        )

        if application is None:
            return Response(
                {"message": "Application not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        interview = Interview.objects.filter(
            pk=interview_pk,
            application=application,
        ).first()

        if interview is None:
            return Response(
                {"message": "Interview not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        if interview.status != Interview.RoundStatus.SCHEDULED:
            return Response(
                {"message": ("Only scheduled interview rounds can be cancelled.")},
                status=status.HTTP_400_BAD_REQUEST,
            )

        interview.status = Interview.RoundStatus.CANCELLED
        interview.save(update_fields=["status", "updated_at"])

        sync_application_interview_status(
            application=application,
            changed_by=request.user,
        )

        serializer = InterviewSerializer(interview)

    return Response(
        serializer.data,
        status=status.HTTP_200_OK,
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def application_status_history(request, application_pk):

    try:
        application = Application.objects.get(
            pk=application_pk,
            user=request.user,
        )
    except Application.DoesNotExist:
        return Response(
            {"message": "Application not found."},
            status=status.HTTP_404_NOT_FOUND,
        )

    history = (
        ApplicationStatusHistory.objects.filter(
            application=application,
        )
        .select_related(
            "changed_by",
        )
        .order_by(
            "-changed_at",
        )
    )

    serializer = ApplicationStatusHistorySerializer(
        history,
        many=True,
    )

    return Response(
        serializer.data,
        status=status.HTTP_200_OK,
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def followup_list(request, application_pk):

    try:
        application = Application.objects.get(
            pk=application_pk,
            user=request.user,
        )
    except Application.DoesNotExist:
        return Response(
            {"message": "Application not found."},
            status=status.HTTP_404_NOT_FOUND,
        )

    followups = application.followups.all().order_by("-created_at")

    serializer = FollowUpSerializer(
        followups,
        many=True,
    )

    return Response(
        serializer.data,
        status=status.HTTP_200_OK,
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def complete_followup(request, application_pk, followup_pk):

    serializer = FollowUpCompletionSerializer(data=request.data)

    if not serializer.is_valid():
        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        with transaction.atomic():
            followup = (
                FollowUp.objects.select_for_update()
                .select_related("application")
                .get(
                    pk=followup_pk,
                    application__pk=application_pk,
                    application__user=request.user,
                )
            )

            if followup.status != FollowUp.Status.PENDING:
                return Response(
                    {"message": ("Only pending follow-ups can be completed.")},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if followup.expires_at <= timezone.now():
                followup.status = FollowUp.Status.EXPIRED
                followup.save(update_fields=["status", "updated_at"])

                expired = True

            else:
                if "notes" in serializer.validated_data:
                    followup.notes = serializer.validated_data["notes"]

                followup.status = FollowUp.Status.COMPLETED
                followup.completed_at = timezone.now()

                followup.save(
                    update_fields=[
                        "status",
                        "completed_at",
                        "notes",
                        "updated_at",
                    ]
                )

                expired = False

    except FollowUp.DoesNotExist:
        return Response(
            {"message": "Follow-up not found."},
            status=status.HTTP_404_NOT_FOUND,
        )

    if expired:
        return Response(
            {"message": ("This follow-up has expired and cannot be completed.")},
            status=status.HTTP_400_BAD_REQUEST,
        )

    return Response(
        {
            "message": "Follow-up marked as completed.",
            "followup": FollowUpSerializer(followup).data,
        },
        status=status.HTTP_200_OK,
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def generate_followup_email(request, application_pk):

    try:
        application = Application.objects.get(
            pk=application_pk,
            user=request.user,
        )
    except Application.DoesNotExist:
        return Response(
            {"message": "Application not found."},
            status=status.HTTP_404_NOT_FOUND,
        )

    allowed_statuses = [
        Application.Status.APPLIED,
        Application.Status.VIEWED,
        Application.Status.ASSESSMENT,
        Application.Status.NO_RESPONSE,
    ]

    if application.status not in allowed_statuses:
        return Response(
            {
                "message": (
                    "Follow-up email drafts are not available "
                    "for this application status."
                )
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    now = timezone.now()

    with transaction.atomic():

        followup = (
            FollowUp.objects.select_for_update()
            .filter(
                application=application,
                status=FollowUp.Status.PENDING,
            )
            .first()
        )

        if followup is None:
            return Response(
                {"message": "No pending follow-up found."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if followup.due_at > now:
            return Response(
                {"message": "This follow-up is not due yet."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if followup.expires_at <= now:
            followup.status = FollowUp.Status.EXPIRED
            followup.save(update_fields=["status", "updated_at"])

            return Response(
                {"message": "This follow-up has expired."},
                status=status.HTTP_400_BAD_REQUEST,
            )

    company_name = application.company_name
    job_title = application.job_title

    subject = f"Follow-up on {job_title} application at {company_name}"

    greeting = (
        f"Dear {application.hr_name}," if application.hr_name else "Dear Hiring Team,"
    )

    application_date = application.application_date.strftime("%B %d, %Y")

    body = f"""\
{greeting}

I hope you are doing well.

I am writing to follow up on my application for the position of
{job_title} at {company_name}, which I submitted on {application_date}.

I remain interested in this opportunity and would appreciate
any updates regarding the status of my application or the next
steps in the recruitment process.

Thank you for your time and consideration. I look forward
to hearing from you.

Best regards,
{request.user.first_name or request.user.username}
"""

    return Response(
        {
            "followup_id": followup.id,
            "subject": subject,
            "body": body,
        },
        status=status.HTTP_200_OK,
    )


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def hr_contact_list_create(request, application_pk):

    try:
        application = Application.objects.get(
            pk=application_pk,
            user=request.user,
        )
    except Application.DoesNotExist:
        return Response(
            {"message": "Application not found."},
            status=status.HTTP_404_NOT_FOUND,
        )

    if request.method == "GET":
        contacts = application.hr_contacts.all()

        serializer = HRContactSerializer(
            contacts,
            many=True,
        )

        return Response(
            serializer.data,
            status=status.HTTP_200_OK,
        )

    serializer = HRContactSerializer(data=request.data)

    if serializer.is_valid():
        with transaction.atomic():

            locked_application = Application.objects.select_for_update().get(
                pk=application_pk,
                user=request.user,
            )

            if serializer.validated_data.get("is_primary", False):
                HRContact.objects.filter(
                    application=locked_application,
                    is_primary=True,
                ).update(is_primary=False)

            contact = serializer.save(
                application=locked_application,
            )

        return Response(
            HRContactSerializer(contact).data,
            status=status.HTTP_201_CREATED,
        )

    return Response(
        serializer.errors,
        status=status.HTTP_400_BAD_REQUEST,
    )


@api_view(["GET", "PATCH", "DELETE"])
@permission_classes([IsAuthenticated])
def hr_contact_detail(request, contact_pk):

    try:
        contact = HRContact.objects.select_related("application").get(
            pk=contact_pk,
            application__user=request.user,
        )
    except HRContact.DoesNotExist:
        return Response(
            {"message": "HR contact not found."},
            status=status.HTTP_404_NOT_FOUND,
        )

    if request.method == "GET":
        serializer = HRContactSerializer(contact)

        return Response(
            serializer.data,
            status=status.HTTP_200_OK,
        )

    if request.method == "PATCH":
        serializer = HRContactSerializer(
            contact,
            data=request.data,
            partial=True,
        )

        if serializer.is_valid():
            with transaction.atomic():

                locked_application = Application.objects.select_for_update().get(
                    pk=contact.application_id,
                    user=request.user,
                )

                if serializer.validated_data.get("is_primary") is True:
                    HRContact.objects.filter(
                        application=locked_application,
                        is_primary=True,
                    ).exclude(pk=contact.pk,).update(is_primary=False)

                updated_contact = serializer.save()

            return Response(
                HRContactSerializer(updated_contact).data,
                status=status.HTTP_200_OK,
            )

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST,
        )

    if request.method == "DELETE":
        contact.delete()

        return Response(
            {"message": "HR contact deleted successfully."},
            status=status.HTTP_200_OK,
        )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def generate_interview_followup_email(request, application_pk):

    application = Application.objects.filter(
        pk=application_pk,
        user=request.user,
    ).first()

    if application is None:
        return Response(
            {"message": "Application not found."},
            status=status.HTTP_404_NOT_FOUND,
        )

    if application.status != Application.Status.INTERVIEWED:
        return Response(
            {
                "message": (
                    "Interview follow-up email is available only "
                    "for applications marked as Interviewed."
                )
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    latest_history = (
        ApplicationStatusHistory.objects.filter(
            application=application,
        )
        .order_by("-changed_at", "-id")
        .first()
    )

    if (
        latest_history is None
        or latest_history.new_status != Application.Status.INTERVIEWED
    ):
        return Response(
            {
                "message": (
                    "The application status has changed. "
                    "Interview follow-up is not available."
                )
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    active_rounds = application.interviews.exclude(
        status=Interview.RoundStatus.CANCELLED,
    )

    if not active_rounds.exists():
        return Response(
            {"message": "No completed interview rounds found."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if active_rounds.filter(
        status=Interview.RoundStatus.SCHEDULED,
    ).exists():
        return Response(
            {
                "message": (
                    "Interview follow-up is unavailable while "
                    "another interview round is scheduled."
                )
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    if active_rounds.exclude(
        status=Interview.RoundStatus.COMPLETED,
    ).exists():
        return Response(
            {
                "message": (
                    "All non-cancelled interview rounds must be "
                    "completed before generating a follow-up email."
                )
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    latest_completed_round = (
        active_rounds.filter(
            status=Interview.RoundStatus.COMPLETED,
        )
        .order_by(
            "-interview_date",
            "-interview_time",
            "-id",
        )
        .first()
    )

    if latest_completed_round is None:
        return Response(
            {"message": "No completed interview rounds found."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    interview_datetime = timezone.make_aware(
        datetime.combine(
            latest_completed_round.interview_date,
            latest_completed_round.interview_time,
        ),
        timezone.get_current_timezone(),
    )

    followup_available_at = interview_datetime + timedelta(days=7)

    if timezone.now() < followup_available_at:
        return Response(
            {
                "message": (
                    "Interview follow-up email is available "
                    "7 days after the latest completed interview round."
                ),
                "available_at": followup_available_at.isoformat(),
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    hr_contact = HRContact.objects.filter(
        application=application,
        is_primary=True,
    ).first()

    hr_name = (
        hr_contact.hr_name if hr_contact and hr_contact.hr_name else application.hr_name
    )

    greeting = f"Dear {hr_name}," if hr_name else "Dear Hiring Team,"

    sender_name = request.user.first_name or request.user.username

    subject = (
        f"Follow-up on Interview - {application.job_title} "
        f"at {application.company_name}"
    )

    body = (
        f"{greeting}\n\n"
        f"I hope you are doing well.\n\n"
        f"I am writing to follow up on my interview for the "
        f"{application.job_title} position at "
        f"{application.company_name}. It has been a week since "
        f"my latest interview round, and I wanted to kindly check "
        f"whether there are any updates regarding my application "
        f"or the next steps in the selection process.\n\n"
        f"I remain interested in this opportunity and would "
        f"appreciate any update you could share.\n\n"
        f"Thank you for your time and consideration.\n\n"
        f"Best regards,\n"
        f"{sender_name}"
    )

    return Response(
        {
            "interview_id": latest_completed_round.id,
            "subject": subject,
            "body": body,
        },
        status=status.HTTP_200_OK,
    )
