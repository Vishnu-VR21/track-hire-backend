from django.urls import path

from .views import *

urlpatterns = [
    path("", application_list_create, name="application-list-create"),
    path("<int:pk>/", application_detail, name="application-detail"),
    path("<int:application_pk>/history/", application_status_history, name="application-status-history"),
    path("<int:application_pk>/interviews/", interview_list_create, name="interview-list-create"),
    path("interviews/", all_interviews, name="all-interviews"),
    path("<int:application_pk>/interviews/<int:interview_pk>/", interview_detail, name="interview-detail"),
    path("<int:application_pk>/interviews/<int:interview_pk>/complete/", complete_interview_round, name="complete-interview-round"),
    path("<int:application_pk>/interviews/<int:interview_pk>/cancel/", cancel_interview_round, name="cancel-interview-round"),
    path("<int:application_pk>/followups/", followup_list, name="followup-list"),
    path("<int:application_pk>/followups/<int:followup_pk>/complete/", complete_followup, name="followup-complete"),
    path("<int:application_pk>/generate-followup-email/", generate_followup_email, name="generate-followup-email"),
    path("<int:application_pk>/hr-contacts/", hr_contact_list_create, name="hr-contact-list-create"),
    path("hr-contacts/<int:contact_pk>/", hr_contact_detail, name="hr-contact-detail"),
    path("<int:application_pk>/generate-interview-followup-email/", generate_interview_followup_email, name="generate-interview-followup-email"),
]
