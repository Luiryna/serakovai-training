from django.apps import AppConfig
from django.db.models.signals import post_migrate

CONTENT_MODELS = ("module", "week", "step", "link", "task", "taskfield", "reference", "material")
PROTECTED_FROM_DELETE = ("delete_module", "delete_week", "delete_task")


def ensure_editors_group(sender, **kwargs):
    """После миграций создать группу редакторов курса и выдать ей права на содержание.

    Наставники попадают в группу автоматически, см. User.save. Права на пользователей
    и на работы учеников в группу не входят.
    """
    from django.contrib.auth.models import Group, Permission

    from .models import EDITORS_GROUP, User

    group, _ = Group.objects.get_or_create(name=EDITORS_GROUP)
    permissions = Permission.objects.filter(content_type__app_label="course", content_type__model__in=CONTENT_MODELS)
    # Удаление модуля, недели или задания стирает работы учеников, поэтому оно остаётся за администратором.
    # Наставник вместо удаления снимает неделю или модуль с публикации.
    permissions = permissions.exclude(codename__in=PROTECTED_FROM_DELETE)
    if permissions.exists():
        group.permissions.set(permissions)
    for mentor in User.objects.filter(role=User.Role.MENTOR):
        mentor.groups.add(group)


class AccountsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "accounts"
    verbose_name = "Пользователи"

    def ready(self):
        post_migrate.connect(ensure_editors_group)
