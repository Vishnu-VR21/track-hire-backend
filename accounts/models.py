from django.contrib.auth.models import AbstractUser
from django.db import models



from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone


class User(AbstractUser):
    email = models.EmailField(unique=True)

    last_activity_at = models.DateTimeField(
        default=timezone.now,
        db_index=True,
    )

    def __str__(self):
        return self.username


class AccountDeletionRecord(models.Model):
    username = models.CharField(max_length=150)
    reason = models.TextField(blank=True, default="")
    deleted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-deleted_at"]

    def __str__(self):
        return f"{self.username} deleted their account"
