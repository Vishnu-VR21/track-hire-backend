
from datetime import timedelta

from django.utils import timezone

from rest_framework.authentication import TokenAuthentication


class ActivityTrackingTokenAuthentication(TokenAuthentication):

    def authenticate(self, request):
        result = super().authenticate(request)

        if result is None:
            return None

        user, token = result

        now = timezone.now()
        activity_threshold = now - timedelta(hours=1)

        user.__class__.objects.filter(
            pk=user.pk,
            last_activity_at__lt=activity_threshold,
        ).update(
            last_activity_at=now
        )

        return user, token
