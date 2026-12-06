
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User, AccountDeletionRecord


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    pass


@admin.register(AccountDeletionRecord)
class AccountDeletionRecordAdmin(admin.ModelAdmin):
    list_display = ("username", "deleted_at")
    search_fields = ("username", "reason")
    ordering = ("-deleted_at",)
    readonly_fields = ("username", "reason", "deleted_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
