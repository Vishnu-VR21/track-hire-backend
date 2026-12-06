from datetime import datetime, timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from applications.models import (
    Application,
    ApplicationStatusHistory,
    Interview,
)
from notifications.models import Notification
from notifications.services import create_notification


class Command(BaseCommand):
    help = "Process interview round reminders and follow-ups."

    def handle(self, *args, **options):
        now = timezone.now()

        reminders = self.process_interview_reminders(now)
        followups = self.process_interview_followups(now)

        self.stdout.write(
            self.style.SUCCESS(
                "Interview lifecycle processing completed. "
                f"Round reminders: {reminders}. "
                f"Follow-ups: {followups}."
            )
        )

    def get_interview_datetime(self, interview):
        naive_datetime = datetime.combine(
            interview.interview_date,
            interview.interview_time,
        )

        return timezone.make_aware(
            naive_datetime,
            timezone.get_current_timezone(),
        )

    def process_interview_reminders(self, now):
        sent = 0

        interviews = Interview.objects.filter(
            status=Interview.RoundStatus.SCHEDULED,
            application__status=Application.Status.INTERVIEW_SCHEDULED,
        ).select_related(
            "application",
            "application__user",
        )

        for interview in interviews:
            interview_datetime = self.get_interview_datetime(interview)
            reminder_time = interview_datetime - timedelta(days=1)

            if not reminder_time <= now < interview_datetime:
                continue

            notification_data = None

            with transaction.atomic():
                application = (
                    Application.objects.select_for_update()
                    .select_related("user")
                    .filter(
                        pk=interview.application_id,
                        status=Application.Status.INTERVIEW_SCHEDULED,
                    )
                    .first()
                )

                if application is None:
                    continue

                fresh_interview = Interview.objects.filter(
                    pk=interview.pk,
                    application=application,
                    status=Interview.RoundStatus.SCHEDULED,
                ).first()

                if fresh_interview is None:
                    continue

                interview_datetime = self.get_interview_datetime(fresh_interview)

                reminder_time = interview_datetime - timedelta(days=1)

                if not reminder_time <= now < interview_datetime:
                    continue

                notification_data = {
                    "user": application.user,
                    "application": application,
                    "interview": fresh_interview,
                    "event_key": (f"interview:{fresh_interview.id}:reminder:day1"),
                }

            if notification_data:
                application = notification_data["application"]
                fresh_interview = notification_data["interview"]

                create_notification(
                    user=notification_data["user"],
                    application=application,
                    notification_type=(
                        Notification.NotificationType.INTERVIEW_REMINDER
                    ),
                    title="Interview reminder: Tomorrow",
                    message=(
                        f"Your {fresh_interview.get_round_type_display()} "
                        f"for {application.job_title} at "
                        f"{application.company_name} is scheduled for "
                        f"tomorrow at "
                        f"{fresh_interview.interview_time.strftime('%I:%M %p')}. "
                        "Prepare well and all the best!"
                    ),
                    event_key=notification_data["event_key"],
                    send_email_notification=True,
                )

                sent += 1

        return sent

    def process_interview_followups(self, now):
        sent = 0

        application_ids = Application.objects.filter(
            status=Application.Status.INTERVIEWED,
        ).values_list("id", flat=True)

        for application_id in application_ids:
            notification_data = None

            with transaction.atomic():
                application = (
                    Application.objects.select_for_update()
                    .select_related("user")
                    .filter(
                        pk=application_id,
                        status=Application.Status.INTERVIEWED,
                    )
                    .first()
                )

                if application is None:
                    continue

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
                    continue

                rounds = application.interviews.exclude(
                    status=Interview.RoundStatus.CANCELLED,
                )

                if not rounds.exists():
                    continue

                # A follow-up is allowed only when every active round
                # has been completed.
                if rounds.filter(
                    status=Interview.RoundStatus.SCHEDULED,
                ).exists():
                    continue

                if rounds.exclude(
                    status=Interview.RoundStatus.COMPLETED,
                ).exists():
                    continue

                latest_completed_round = (
                    rounds.filter(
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
                    continue

                interview_datetime = self.get_interview_datetime(latest_completed_round)

                followup_time = interview_datetime + timedelta(days=7)

                if now < followup_time:
                    continue

                notification_data = {
                    "user": application.user,
                    "application": application,
                    "interview": latest_completed_round,
                    "event_key": (
                        f"interview:{latest_completed_round.id}:followup:day7"
                    ),
                }

            if notification_data:
                application = notification_data["application"]
                interview = notification_data["interview"]

                create_notification(
                    user=notification_data["user"],
                    application=application,
                    notification_type=(
                        Notification.NotificationType.INTERVIEW_FOLLOWUP
                    ),
                    title="Interview follow-up reminder",
                    message=(
                        f"It has been 7 days since your latest completed "
                        f"interview round ({interview.get_round_type_display()}) "
                        f"for {application.job_title} at "
                        f"{application.company_name}. Your application "
                        "is still marked as Interviewed. Consider "
                        "contacting the recruiter to ask for an update."
                    ),
                    event_key=notification_data["event_key"],
                    send_email_notification=True,
                )

                sent += 1

        return sent
