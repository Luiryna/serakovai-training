import os

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from accounts.models import User


class Command(BaseCommand):
    help = ("Создать пробных пользователей для просмотра сайта на своём компьютере: наставника demo-mentor "
            "и учеников demo-student-1, demo-student-2. Работает только при DEBUG=1. Пароль берётся из DEMO_PASSWORD.")

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Пробные пользователи создаются только при DEBUG=1. На рабочем сервере они не нужны.")
        password = os.environ.get("DEMO_PASSWORD", "")
        if len(password) < 10:
            raise CommandError("Задайте в .env переменную DEMO_PASSWORD длиной от 10 знаков.")
        mentor, _ = User.objects.get_or_create(username="demo-mentor", defaults={
            "first_name": "Пробный", "last_name": "Наставник", "role": User.Role.MENTOR})
        mentor.role = User.Role.MENTOR
        mentor.set_password(password)
        mentor.save()
        for number, first_name in ((1, "Первый"), (2, "Второй")):
            student, _ = User.objects.get_or_create(username=f"demo-student-{number}", defaults={
                "first_name": first_name, "last_name": "Ученик"})
            student.role, student.mentor = User.Role.STUDENT, mentor
            student.set_password(password)
            student.save()
        self.stdout.write(self.style.SUCCESS("Готово: demo-mentor, demo-student-1, demo-student-2. Пароль — значение DEMO_PASSWORD."))
