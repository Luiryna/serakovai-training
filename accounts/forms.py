import secrets

from django import forms
from django.contrib.auth.forms import AuthenticationForm

from .models import User

# Буквы и цифры без похожих знаков: пароль диктуют голосом и переписывают с экрана.
PASSWORD_ALPHABET = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def temporary_password(length=14):
    return "".join(secrets.choice(PASSWORD_ALPHABET) for _ in range(length))


class LoginForm(AuthenticationForm):
    error_messages = {
        "invalid_login": "Логин или пароль не подошли. Проверьте раскладку и регистр букв.",
        "inactive": "Учётная запись отключена. Обратитесь к наставнику.",
    }


class StudentCreateForm(forms.ModelForm):
    """Наставник заводит ученика. Пароль не вводится: сайт выдаёт временный."""

    class Meta:
        model = User
        fields = ["username", "first_name", "last_name", "mentor"]
        labels = {"username": "Логин", "first_name": "Имя", "last_name": "Фамилия", "mentor": "Наставник"}
        help_texts = {"username": "Латинские буквы, цифры и знаки @ . + - _"}

    def __init__(self, *args, actor, **kwargs):
        super().__init__(*args, **kwargs)
        self.actor = actor
        self.fields["first_name"].required = True
        if actor.is_superuser:
            self.fields["mentor"].queryset = User.objects.filter(role=User.Role.MENTOR, is_active=True)
            self.fields["mentor"].required = True
        else:
            del self.fields["mentor"]

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.Role.STUDENT
        if not self.actor.is_superuser:
            user.mentor = self.actor
        self.password = temporary_password()
        user.set_password(self.password)
        user.must_change_password = True
        if commit:
            user.save()
        return user
