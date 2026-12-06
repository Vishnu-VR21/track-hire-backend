from django.conf import settings
from django.db import models
from django.db.models import Q


class Application(models.Model):

    class Status(models.TextChoices):
        APPLIED = "APPLIED", "Applied"
        VIEWED = "VIEWED", "Viewed"
        ASSESSMENT = "ASSESSMENT", "Assessment"
        INTERVIEW_SCHEDULED = "INTERVIEW_SCHEDULED", "Interview Scheduled"
        INTERVIEWED = "INTERVIEWED", "Interviewed"
        REJECTED = "REJECTED", "Rejected"
        OFFER_RECEIVED = "OFFER_RECEIVED", "Offer Received"
        ACCEPTED = "ACCEPTED", "Accepted"
        NO_RESPONSE = "NO_RESPONSE", "No Response"
        ABANDONED = "ABANDONED", "Abandoned"

    class WorkMode(models.TextChoices):
        ONSITE = "ONSITE", "On-site"
        REMOTE = "REMOTE", "Remote"
        HYBRID = "HYBRID", "Hybrid"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="applications",
    )

    # Job details
    company_name = models.CharField(max_length=255)
    job_title = models.CharField(max_length=255)
    location = models.CharField(max_length=255)
    application_date = models.DateField()
    description = models.TextField(blank=True)
    job_url = models.URLField(blank=True)
    work_mode = models.CharField(
        max_length=20,
        choices=WorkMode.choices,
        blank=True,
    )
    salary = models.CharField(max_length=100, blank=True)
    application_source = models.CharField(max_length=100, blank=True)
    notes = models.TextField(blank=True)

    # HR details
    hr_name = models.CharField(max_length=255, blank=True)
    hr_email = models.EmailField(blank=True)
    hr_url = models.URLField(blank=True)

    # Application tracking
    status = models.CharField(
        max_length=30,
        choices=Status.choices,
        default=Status.APPLIED,
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.job_title} at {self.company_name}"


class ApplicationStatusHistory(models.Model):

    class ChangeSource(models.TextChoices):
        USER = "USER", "User"
        SYSTEM = "SYSTEM", "System"

    application = models.ForeignKey(
        Application,
        on_delete=models.CASCADE,
        related_name="status_history",
    )

    previous_status = models.CharField(
        max_length=30,
        choices=Application.Status.choices,
        blank=True,
    )

    new_status = models.CharField(
        max_length=30,
        choices=Application.Status.choices,
    )

    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="application_status_changes",
    )

    change_source = models.CharField(
        max_length=10,
        choices=ChangeSource.choices,
    )

    reason = models.TextField(blank=True)

    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-changed_at"]

    def __str__(self):
        return (
            f"{self.application.company_name}: "
            f"{self.previous_status or 'NEW'} → {self.new_status}"
        )



class Interview(models.Model):

    class InterviewMode(models.TextChoices):
        ONLINE = "ONLINE", "Online"
        OFFLINE = "OFFLINE", "Offline"
        PHONE = "PHONE", "Phone"

    class RoundType(models.TextChoices):
        INITIAL = "INITIAL", "Initial Interview"
        TECHNICAL = "TECHNICAL", "Technical Interview"
        HR = "HR", "HR Interview"
        FINAL = "FINAL", "Final Interview"
        OTHER = "OTHER", "Other"

    class RoundStatus(models.TextChoices):
        SCHEDULED = "SCHEDULED", "Scheduled"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    application = models.ForeignKey(
        Application,
        on_delete=models.CASCADE,
        related_name="interviews",
    )

    round_type = models.CharField(
        max_length=20,
        choices=RoundType.choices,
        default=RoundType.OTHER,
    )

    status = models.CharField(
        max_length=20,
        choices=RoundStatus.choices,
        default=RoundStatus.SCHEDULED,
    )

    interview_date = models.DateField()
    interview_time = models.TimeField()

    interview_mode = models.CharField(
        max_length=20,
        choices=InterviewMode.choices,
    )

    interview_location = models.CharField(
        max_length=255,
        blank=True,
    )

    meeting_link = models.URLField(blank=True)
    notes = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["interview_date", "interview_time", "id"]

    def __str__(self):
        return (
            f"{self.application.job_title} - "
            f"{self.get_round_type_display()} - "
            f"{self.interview_date}"
        )



class FollowUp(models.Model):

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        COMPLETED = "COMPLETED", "Completed"
        EXPIRED = "EXPIRED", "Expired"

    application = models.ForeignKey(
        Application,
        on_delete=models.CASCADE,
        related_name="followups",
    )

    status = models.CharField(
        max_length=15,
        choices=Status.choices,
        default=Status.PENDING,
    )

    # When the system made the follow-up available
    due_at = models.DateTimeField()

    # Deadline for completing this follow-up
    expires_at = models.DateTimeField()

    # Set when the user confirms that they followed up
    completed_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    notes = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

        constraints = [
            models.UniqueConstraint(
                fields=["application"],
                condition=Q(status="PENDING"),
                name="unique_pending_followup_per_application",
            )
        ]

    def __str__(self):
        return f"{self.application.company_name} - " f"{self.get_status_display()}"


class HRContact(models.Model):

    application = models.ForeignKey(
        Application,
        on_delete=models.CASCADE,
        related_name="hr_contacts",
    )

    hr_name = models.CharField(
        max_length=255,
        blank=True,
    )

    hr_email = models.EmailField(
        blank=True,
    )

    hr_profile_url = models.URLField(
        blank=True,
    )

    hr_contact_url = models.URLField(
        blank=True,
    )

    is_primary = models.BooleanField(
        default=False,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    class Meta:
        ordering = ["-is_primary", "created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["application"],
                condition=models.Q(is_primary=True),
                name="unique_primary_hr_contact_per_application",
            )
        ]

    def __str__(self):
        return f"{self.hr_name or 'HR Contact'} - {self.application.company_name}"
