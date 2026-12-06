from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from applications.models import Application, ApplicationStatusHistory
from notifications.models import Notification
from notifications.services import create_notification

REMINDER_STATUSES = [
    Application.Status.APPLIED,
    Application.Status.VIEWED,
    Application.Status.ASSESSMENT,
    Application.Status.NO_RESPONSE,
    Application.Status.ACCEPTED,
]


class Command(BaseCommand):
    help = "Process application reminders and automatic abandonment."

    def handle(self, *args, **options):
        now = timezone.now()

        self.retry_pending_abandonment_emails()

        applications = (
            Application.objects.filter(status__in=REMINDER_STATUSES)
            .select_related("user")
            .order_by("id")
        )

        processed = 0
        skipped = 0

        for application in applications.iterator():
            history = (
                ApplicationStatusHistory.objects.filter(
                    application=application,
                )
                .order_by("-changed_at", "-id")
                .first()
            )

            if history is None or history.new_status != application.status:
                self.stdout.write(
                    self.style.WARNING(
                        f"Skipped application {application.id}: "
                        "missing or inconsistent status history."
                    )
                )
                skipped += 1
                continue

            elapsed = now - history.changed_at

            if elapsed >= timedelta(days=30):
                self.abandon_application(application.id, now)
                processed += 1
                continue

            if elapsed >= timedelta(days=7):
                self.send_reminder(
                    application=application,
                    history=history,
                    day=7,
                )

            if elapsed >= timedelta(days=14):
                self.send_reminder(
                    application=application,
                    history=history,
                    day=14,
                )

            processed += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Application lifecycle processing completed. "
                f"Processed: {processed}. Skipped: {skipped}."
            )
        )

    def send_reminder(self, *, application, history, day):
        is_accepted = application.status == Application.Status.ACCEPTED

        if is_accepted:
            title = f"Day {day} reminder: Follow up on your selection"
            message = (
                f"You were selected for {application.job_title} "
                f"at {application.company_name}, but there is still "
                "no recorded update about the formal offer letter "
                "or next steps. Consider contacting the company "
                "or recruiter directly."
            )
        else:
            title = f"Day {day} reminder: Application update needed"
            message = (
                f"There has been no status update for your "
                f"{application.job_title} application at "
                f"{application.company_name} for {day} days. "
                "Consider contacting the recruiter or checking "
                "the application status."
            )

        event_key = f"application:{application.id}:" f"status:{history.id}:day{day}"

        create_notification(
            user=application.user,
            application=application,
            notification_type=(Notification.NotificationType.APPLICATION_FOLLOWUP),
            title=title,
            message=message,
            event_key=event_key,
            send_email_notification=True,
        )

    def abandon_application(self, application_id, now):
        notification_data = None

        with transaction.atomic():
            application = (
                Application.objects.select_for_update()
                .select_related("user")
                .get(pk=application_id)
            )

            if application.status not in REMINDER_STATUSES:
                return

            latest_history = (
                ApplicationStatusHistory.objects.filter(
                    application=application,
                )
                .order_by("-changed_at", "-id")
                .first()
            )

            if (
                latest_history is None
                or latest_history.new_status != application.status
                or now - latest_history.changed_at < timedelta(days=30)
            ):
                return

            previous_status = application.status

            application.status = Application.Status.ABANDONED
            application.save(update_fields=["status", "updated_at"])

            abandoned_history = ApplicationStatusHistory.objects.create(
                application=application,
                previous_status=previous_status,
                new_status=Application.Status.ABANDONED,
                changed_by=None,
                change_source=(ApplicationStatusHistory.ChangeSource.SYSTEM),
                reason=(
                    "Automatically abandoned after 30 days " "without a status update."
                ),
            )

            event_key = (
                f"application:{application.id}:" f"abandoned:{abandoned_history.id}"
            )

            title = "Application marked as abandoned"
            message = (
                f"Your application for {application.job_title} "
                f"at {application.company_name} has been marked "
                "as abandoned because its status was not updated "
                "for 30 days. You can wake this application "
                "by updating its status."
            )

            # Create the notification inside the transaction.
            # Email sending happens only after the transaction commits.
            Notification.objects.get_or_create(
                user=application.user,
                event_key=event_key,
                defaults={
                    "application": application,
                    "notification_type": (
                        Notification.NotificationType.APPLICATION_ABANDONED
                    ),
                    "title": title,
                    "message": message,
                },
            )

            notification_data = {
                "user": application.user,
                "application": application,
                "title": title,
                "message": message,
                "event_key": event_key,
            }

        # The database transaction has committed at this point.
        if notification_data:
            create_notification(
                user=notification_data["user"],
                application=notification_data["application"],
                notification_type=(Notification.NotificationType.APPLICATION_ABANDONED),
                title=notification_data["title"],
                message=notification_data["message"],
                event_key=notification_data["event_key"],
                send_email_notification=True,
            )

    def retry_pending_abandonment_emails(self):
        pending_notifications = Notification.objects.filter(
            notification_type=(Notification.NotificationType.APPLICATION_ABANDONED),
            email_sent_at__isnull=True,
        ).select_related("user", "application")

        for notification in pending_notifications:
            create_notification(
                user=notification.user,
                application=notification.application,
                notification_type=notification.notification_type,
                title=notification.title,
                message=notification.message,
                event_key=notification.event_key,
                send_email_notification=True,
            )
