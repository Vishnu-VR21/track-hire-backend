from django.urls import path
from .views import *

urlpatterns = [
    path("register/", register_user, name="register"),
    path("login/", login_user, name="login"),
    path("logout/", logout_user, name="logout"),
    path("me/", current_user, name="current-user"),
    path("delete-account/", delete_account, name="delete-account"),

    path("admin/users/", admin_user_list, name="admin-user-list"),
]