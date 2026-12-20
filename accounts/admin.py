from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    """Пользователей в этом разделе видит только администратор. Наставник заводит учеников на своей странице."""

    list_display = ("username", "last_name", "first_name", "role", "mentor", "is_active", "is_superuser", "last_login")
    list_filter = ("role", "is_active", "is_superuser", "mentor")
    search_fields = ("username", "first_name", "last_name")
    fieldsets = (
        (None, {"fields": ("username", "password")}),
        ("Человек", {"fields": ("first_name", "last_name", "email")}),
        ("Роль", {"fields": ("role", "mentor", "must_change_password")}),
        ("Доступ", {"fields": ("is_active", "is_superuser")}),
        ("Даты", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": ("username", "first_name", "last_name", "role", "mentor",
                                                  "usable_password", "password1", "password2")}),
    )
