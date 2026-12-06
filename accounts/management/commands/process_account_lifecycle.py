from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from notifications.models import Notification
from notifications.services import create_notification

User = get_user_model()


class Command(BaseCommand):
    help = "Process inactive user account warnings and permanent deletion."

    def handle(self, *args, **options):
        now = timezone.now()

        warning_cutoff = now - timedelta(days=53)
        deletion_cutoff = now - timedelta(days=60)
        warning_wait_period = timedelta(days=7)

        warnings_processed = 0
        accounts_deleted = 0

        # Process warnings for every account inactive for at least 53 days.
        # This also handles accounts missed by an earlier scheduled run.
        inactive_users = User.objects.filter(
            is_superuser=False,
            last_activity_at__lte=warning_cutoff,
        ).only("id", "username", "email", "last_activity_at")

        for user in inactive_users:
            user.refresh_from_db(fields=["last_activity_at", "is_superuser"])

            if user.is_superuser:
                continue

            if user.last_activity_at > warning_cutoff:
                continue

            deletion_date = timezone.localtime(
                user.last_activity_at + timedelta(days=60)
            ).strftime("%d %B %Y")

            event_key = (
                f"account-deletion-warning-" f"{user.last_activity_at.isoformat()}"
            )

            notification = create_notification(
                user=user,
                notification_type=(
                    Notification.NotificationType.ACCOUNT_DELETION_WARNING
                ),
                title="Your TrackHire account is scheduled for deletion",
                message=(
                    "Your TrackHire account has been inactive for "
                    "53 days. It is scheduled for permanent deletion on "
                    f"{deletion_date}. Sign in or use TrackHire before "
                    "that date to reset your inactivity period."
                ),
                event_key=event_key,
                send_email_notification=True,
            )

            if notification:
                warnings_processed += 1

        # Process accounts that have reached 60 days of inactivity.
        deletion_candidates = User.objects.filter(
            is_superuser=False,
            last_activity_at__lte=deletion_cutoff,
        ).values_list("id", flat=True)

        for user_id in deletion_candidates:
            with transaction.atomic():
                user = (
                    User.objects.select_for_update()
                    .filter(
                        pk=user_id,
                        is_superuser=False,
                    )
                    .first()
                )

                if user is None:
                    continue

                # Recheck activity immediately before deletion.
                if user.last_activity_at > deletion_cutoff:
                    continue

                event_key = (
                    f"account-deletion-warning-" f"{user.last_activity_at.isoformat()}"
                )

                warning = Notification.objects.filter(
                    user=user,
                    event_key=event_key,
                    notification_type=(
                        Notification.NotificationType.ACCOUNT_DELETION_WARNING
                    ),
                    email_sent_at__isnull=False,
                ).first()

                # Never delete without a successfully sent warning email.
                if warning is None:
                    continue

                # Require at least seven days after the warning email.
                if warning.email_sent_at > now - warning_wait_period:
                    continue

                username = user.username
                user.delete()
                accounts_deleted += 1

                self.stdout.write(f"Deleted inactive account: {username}")

        self.stdout.write(
            self.style.SUCCESS(
                "Account lifecycle processing completed. "
                f"Warnings processed: {warnings_processed}. "
                f"Accounts deleted: {accounts_deleted}."
            )
        )
