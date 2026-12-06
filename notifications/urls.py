
from django.urls import path

from .views import *

urlpatterns = [
    path("", notification_list, name="notification-list"),
    path("<int:pk>/read/", mark_notification_read, name="notification-read"),
    path("read-all/", mark_all_notifications_read, name="notification-read-all"),

    path("feedback/", submit_feedback, name="submit-feedback"),
    path("admin/feedback/", admin_feedback_list, name="admin-feedback-list"),
    path("admin/feedback/<int:pk>/reply/", admin_reply_feedback, name="admin-reply-feedback"),
    path("admin/feedback/<int:pk>/", admin_delete_feedback, name="admin-delete-feedback"),

    path("admin/announcements/", admin_send_announcement, name="admin-send-announcement"),
]
