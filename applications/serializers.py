from rest_framework import serializers

from .models import *


class ApplicationSerializer(serializers.ModelSerializer):

    class Meta:
        model = Application
        fields = [
            "id",
            "company_name",
            "job_title",
            "location",
            "application_date",
            "description",
            "job_url",
            "work_mode",
            "salary",
            "application_source",
            "notes",
            "hr_name",
            "hr_email",
            "hr_url",
            "status",
            "created_at",
            "updated_at",
        ]

        read_only_fields = [
            "id",
            "created_at",
            "updated_at",
        ]

    def validate_status(self, value):
        if value == Application.Status.ABANDONED:
            raise serializers.ValidationError(
                "Abandoned status can only be assigned by the system."
            )

        interview_managed_statuses = [
            Application.Status.INTERVIEW_SCHEDULED,
            Application.Status.INTERVIEWED,
        ]

        if value in interview_managed_statuses and (
            self.instance is None or value != self.instance.status
        ):
            raise serializers.ValidationError(
                "This status is managed by interview rounds. "
                "Add or complete interview rounds to update it."
            )

        return value


class InterviewSerializer(serializers.ModelSerializer):

    class Meta:
        model = Interview
        fields = [
            "id",
            "application",
            "round_type",
            "status",
            "interview_date",
            "interview_time",
            "interview_mode",
            "interview_location",
            "meeting_link",
            "notes",
            "created_at",
            "updated_at",
        ]

        read_only_fields = [
            "id",
            "application",
            "status",
            "created_at",
            "updated_at",
        ]

    def validate(self, attrs):
        mode = attrs.get(
            "interview_mode",
            getattr(self.instance, "interview_mode", None),
        )

        meeting_link = attrs.get(
            "meeting_link",
            getattr(self.instance, "meeting_link", ""),
        )

        interview_location = attrs.get(
            "interview_location",
            getattr(self.instance, "interview_location", ""),
        )

        if mode == Interview.InterviewMode.ONLINE and not meeting_link:
            raise serializers.ValidationError(
                {"meeting_link": ("Meeting link is required for online interviews.")}
            )

        if mode == Interview.InterviewMode.OFFLINE and not interview_location:
            raise serializers.ValidationError(
                {"interview_location": ("Location is required for offline interviews.")}
            )

        return attrs


class ApplicationStatusHistorySerializer(serializers.ModelSerializer):

    changed_by_username = serializers.SerializerMethodField()

    class Meta:
        model = ApplicationStatusHistory
        fields = [
            "id",
            "previous_status",
            "new_status",
            "changed_by_username",
            "change_source",
            "reason",
            "changed_at",
        ]

        read_only_fields = fields

    def get_changed_by_username(self, obj):
        if obj.changed_by:
            return obj.changed_by.username

        return None


class FollowUpSerializer(serializers.ModelSerializer):

    class Meta:
        model = FollowUp
        fields = [
            "id",
            "application",
            "status",
            "due_at",
            "expires_at",
            "completed_at",
            "notes",
            "created_at",
            "updated_at",
        ]

        read_only_fields = fields


class FollowUpCompletionSerializer(serializers.Serializer):

    notes = serializers.CharField(
        required=False,
        allow_blank=True,
    )


class HRContactSerializer(serializers.ModelSerializer):

    class Meta:
        model = HRContact
        fields = [
            "id",
            "application",
            "hr_name",
            "hr_email",
            "hr_profile_url",
            "hr_contact_url",
            "is_primary",
            "created_at",
            "updated_at",
        ]

        read_only_fields = [
            "id",
            "application",
            "created_at",
            "updated_at",
        ]
