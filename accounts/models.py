from django.contrib.auth.models import AbstractUser, Group
from django.db import models

EDITORS_GROUP = "Редакторы курса"


class User(AbstractUser):
    """Пользователь сайта. Ролей две: ученик и наставник. Администратор — это суперпользователь Django."""

    class Role(models.TextChoices):
        STUDENT = "student", "Ученик"
        MENTOR = "mentor", "Наставник"

    role = models.CharField("роль", max_length=16, choices=Role.choices, default=Role.STUDENT)
    mentor = models.ForeignKey(
        "self", verbose_name="наставник", null=True, blank=True, on_delete=models.SET_NULL, related_name="students",
        limit_choices_to={"role": "mentor"},
        help_text="Заполняется у учеников. Наставник видит только своих учеников.",
    )
    must_change_password = models.BooleanField(
        "сменить пароль при входе", default=False,
        help_text="Включается, когда наставник выдал временный пароль.",
    )

    class Meta(AbstractUser.Meta):
        verbose_name = "пользователь"
        verbose_name_plural = "пользователи"
        ordering = ["last_name", "first_name", "username"]

    @property
    def is_mentor(self):
        return self.is_superuser or self.role == self.Role.MENTOR

    @property
    def is_student(self):
        return not self.is_mentor

    @property
    def display_name(self):
        return self.get_full_name() or self.username

    @property
    def role_label(self):
        return "Администратор" if self.is_superuser else self.get_role_display()

    def can_review(self, student):
        """Может ли этот пользователь смотреть и проверять работы ученика."""
        if not self.is_active or not student.is_student:
            return False
        return self.is_superuser or (self.role == self.Role.MENTOR and student.mentor_id == self.pk)

    def students_in_scope(self):
        """Ученики, которых видит пользователь: все для администратора, свои для наставника."""
        students = User.objects.filter(role=self.Role.STUDENT, is_superuser=False)
        if self.is_superuser:
            return students
        if self.role == self.Role.MENTOR:
            return students.filter(mentor=self)
        return students.none()

    def save(self, *args, **kwargs):
        # Наставник и администратор входят в раздел управления курсом, ученик — нет.
        self.is_staff = self.is_superuser or self.role == self.Role.MENTOR
        if self.is_mentor:
            self.mentor = None
        super().save(*args, **kwargs)
        group = Group.objects.filter(name=EDITORS_GROUP).first()
        if group:
            if self.role == self.Role.MENTOR:
                self.groups.add(group)
            else:
                self.groups.remove(group)
