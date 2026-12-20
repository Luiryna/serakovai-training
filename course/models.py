"""Содержание курса и прогресс учеников.

Содержание: модуль → неделя → шаги, ссылки и задания. Справочные страницы и материалы живут отдельно.
Номера недель нигде не хранятся: они считаются по порядку модулей и недель, поэтому после перестановки
ничего править не нужно. В текстах на другую неделю ссылаются как {w:код-недели}, на справку — как {p:код-справки}.
"""
import os
import uuid

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse

PLACEHOLDER_HELP = "Можно сослаться на другую неделю как {w:код-недели} и на справку как {p:код-справки}."
MARKDOWN_HELP = "Поддерживается разметка Markdown: заголовки ##, списки, таблицы, `код`."


class Module(models.Model):
    slug = models.SlugField("код", unique=True, help_text="Латинскими буквами, без пробелов. Меняется редко: на код ссылается экспорт.")
    title = models.CharField("название", max_length=120)
    short_title = models.CharField("короткое название", max_length=60, blank=True, help_text="Для шапки страницы. Можно не заполнять.")
    show_title = models.CharField("название показа", max_length=120, blank=True,
                                  help_text="Показ проходит на последней неделе модуля.")
    order = models.PositiveIntegerField("порядок", default=0, help_text="Модули идут по возрастанию этого числа.")
    is_published = models.BooleanField("опубликован", default=True, help_text="Неопубликованный модуль ученики не видят.")

    class Meta:
        ordering = ["order", "id"]
        verbose_name = "модуль"
        verbose_name_plural = "модули"

    def __str__(self):
        return self.title


class Reference(models.Model):
    slug = models.SlugField("код", unique=True)
    title = models.CharField("заголовок", max_length=160)
    nav_title = models.CharField("короткое название", max_length=40, blank=True)
    lead = models.TextField("вводная строка", blank=True)
    body = models.TextField("текст", help_text=MARKDOWN_HELP + " " + PLACEHOLDER_HELP)
    order = models.PositiveIntegerField("порядок", default=0)
    is_published = models.BooleanField("опубликована", default=True)

    class Meta:
        ordering = ["order", "id"]
        verbose_name = "страница справки"
        verbose_name_plural = "справка"

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("reference", args=[self.slug])


class Week(models.Model):
    module = models.ForeignKey(Module, verbose_name="модуль", on_delete=models.PROTECT, related_name="weeks")
    slug = models.SlugField("код", unique=True, help_text="Латинскими буквами. По коду на неделю ссылаются другие тексты.")
    title = models.CharField("название", max_length=160)
    lead = models.TextField("что получится за неделю", help_text="Одна-две фразы под заголовком.")
    hours = models.PositiveSmallIntegerField("часов на неделю", default=10, validators=[MinValueValidator(1), MaxValueValidator(60)])
    need = models.TextField("понадобится", blank=True, help_text="Файлы, программы и доступы через знак ·")
    theory_title = models.CharField("теория: название", max_length=200, blank=True)
    theory_url = models.URLField("теория: ссылка", max_length=500, blank=True)
    theory_text = models.TextField("теория: что читать", blank=True, help_text=PLACEHOLDER_HELP)
    reference = models.ForeignKey(Reference, verbose_name="справка к неделе", null=True, blank=True,
                                  on_delete=models.SET_NULL, related_name="weeks")
    commands = models.TextField("команды", blank=True, help_text="По одной команде в строке.")
    note = models.TextField("заметка под шагами", blank=True, help_text=PLACEHOLDER_HELP)
    extra = models.TextField("дополнительный блок", blank=True, help_text=MARKDOWN_HELP)
    due = models.TextField("что сдать", help_text=PLACEHOLDER_HELP)
    self_check = models.TextField("как проверить себя", help_text=PLACEHOLDER_HELP)
    hint = models.TextField("подсказка", blank=True, help_text=PLACEHOLDER_HELP)
    order = models.PositiveIntegerField("порядок в модуле", default=0)
    is_published = models.BooleanField("опубликована", default=True)

    class Meta:
        ordering = ["module__order", "module_id", "order", "id"]
        verbose_name = "неделя"
        verbose_name_plural = "недели"

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("week", args=[self.slug])

    @property
    def command_list(self):
        return [line.strip() for line in self.commands.splitlines() if line.strip()]


class Step(models.Model):
    week = models.ForeignKey(Week, on_delete=models.CASCADE, related_name="steps")
    order = models.PositiveIntegerField("порядок", default=0)
    text = models.TextField("текст шага", help_text=PLACEHOLDER_HELP)

    class Meta:
        ordering = ["order", "id"]
        verbose_name = "шаг"
        verbose_name_plural = "практика по шагам"

    def __str__(self):
        return self.text[:60]


class Link(models.Model):
    week = models.ForeignKey(Week, on_delete=models.CASCADE, related_name="links")
    order = models.PositiveIntegerField("порядок", default=0)
    title = models.CharField("название", max_length=200)
    url = models.URLField("ссылка", max_length=500)

    class Meta:
        ordering = ["order", "id"]
        verbose_name = "дополнительная ссылка"
        verbose_name_plural = "дополнительные ссылки"

    def __str__(self):
        return self.title


class Task(models.Model):
    """Задание недели. Отчёт проверяет наставник, задание с ответами сайт проверяет сам."""

    class Kind(models.TextChoices):
        REPORT = "report", "Отчёт: текст и файл, проверяет наставник"
        FIELDS = "fields", "Ответы в полях, проверяет сайт"

    class Feedback(models.TextChoices):
        ITEMS = "items", "Показать, какие ответы неверны"
        SCORE = "score", "Показать только число верных"
        HIDDEN = "hidden", "Ничего не показывать: результат видит наставник"

    week = models.ForeignKey(Week, verbose_name="неделя", on_delete=models.CASCADE, related_name="tasks")
    slug = models.SlugField("код")
    order = models.PositiveIntegerField("порядок", default=0)
    title = models.CharField("название", max_length=200)
    kind = models.CharField("вид задания", max_length=16, choices=Kind.choices, default=Kind.REPORT)
    description = models.TextField("описание", blank=True, help_text=MARKDOWN_HELP + " " + PLACEHOLDER_HELP)
    required = models.BooleanField("обязательное", default=True, help_text="Без обязательных заданий неделю нельзя сдать.")
    allow_file = models.BooleanField("можно приложить файл", default=True, help_text="Для отчёта.")
    feedback = models.CharField("что видит ученик после проверки", max_length=16, choices=Feedback.choices, default=Feedback.ITEMS,
                                help_text="Для задания с ответами. Для контрольных выбирайте «ничего не показывать».")

    class Meta:
        ordering = ["order", "id"]
        unique_together = [("week", "slug")]
        verbose_name = "задание"
        verbose_name_plural = "задания"

    def __str__(self):
        return self.title


class TaskField(models.Model):
    """Одно поле задания с ответами: число, выбор из списка или короткий текст."""

    class Kind(models.TextChoices):
        NUMBER = "number", "Число"
        CHOICE = "choice", "Выбор из списка"
        TEXT = "text", "Короткий текст"

    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="fields")
    key = models.SlugField("код поля", max_length=60)
    order = models.PositiveIntegerField("порядок", default=0)
    label = models.CharField("вопрос или подпись", max_length=400)
    kind = models.CharField("вид", max_length=16, choices=Kind.choices, default=Kind.NUMBER)
    options = models.TextField("варианты", blank=True, help_text="Для выбора из списка: по одному варианту в строке.")
    answer = models.CharField("верный ответ", max_length=200, blank=True,
                              help_text="Ученик его не видит. Если пусто, поле не проверяется автоматически.")
    also_accepted = models.CharField("допустимые ответы", max_length=400, blank=True, help_text="Через точку с запятой.")
    tolerance = models.FloatField("допуск для числа", default=0, help_text="Например 0.01: ответ засчитывается, если отличается не больше.")

    class Meta:
        ordering = ["order", "id"]
        unique_together = [("task", "key")]
        verbose_name = "поле с ответом"
        verbose_name_plural = "поля с ответами"

    def __str__(self):
        return self.label[:60]

    @property
    def option_list(self):
        return [line.strip() for line in self.options.splitlines() if line.strip()]

    @property
    def accepted_list(self):
        return [item.strip() for item in self.also_accepted.split(";") if item.strip()]


def material_path(instance, filename):
    return f"materials/{filename}"


class Material(models.Model):
    title = models.CharField("название", max_length=200)
    description = models.TextField("описание", blank=True)
    file = models.FileField("файл", upload_to=material_path)
    order = models.PositiveIntegerField("порядок", default=0)
    is_published = models.BooleanField("опубликован", default=True)

    class Meta:
        ordering = ["order", "id"]
        verbose_name = "материал для скачивания"
        verbose_name_plural = "материалы для скачивания"

    def __str__(self):
        return self.title

    @property
    def filename(self):
        return os.path.basename(self.file.name)


# ---------------------------------------------------------------------------- прогресс учеников
class WeekProgress(models.Model):
    class Status(models.TextChoices):
        IN_PROGRESS = "in_progress", "В работе"
        NEEDS_STAND = "needs_stand", "Нужен стенд"
        SUBMITTED = "submitted", "На проверке"
        RETURNED = "returned", "Сдать повторно"
        ACCEPTED = "accepted", "Принято"

    student = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="ученик", on_delete=models.CASCADE, related_name="week_progress")
    week = models.ForeignKey(Week, verbose_name="неделя", on_delete=models.CASCADE, related_name="progress")
    status = models.CharField("статус", max_length=16, choices=Status.choices, default=Status.IN_PROGRESS)
    hours_spent = models.DecimalField("потрачено часов", max_digits=5, decimal_places=1, null=True, blank=True,
                                      validators=[MinValueValidator(0), MaxValueValidator(200)])
    student_note = models.TextField("заметка ученика", blank=True)
    mentor_comment = models.TextField("комментарий наставника", blank=True)
    submitted_at = models.DateTimeField("сдано", null=True, blank=True)
    reviewed_at = models.DateTimeField("проверено", null=True, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="проверил", null=True, blank=True,
                                    on_delete=models.SET_NULL, related_name="reviews")
    updated_at = models.DateTimeField("изменено", auto_now=True)

    class Meta:
        unique_together = [("student", "week")]
        verbose_name = "прогресс по неделе"
        verbose_name_plural = "прогресс по неделям"

    def __str__(self):
        return f"{self.student} · {self.week} · {self.get_status_display()}"

    @property
    def is_locked(self):
        """Пока неделя на проверке или принята, ученик её не меняет."""
        return self.status in (self.Status.SUBMITTED, self.Status.ACCEPTED)


class StepCheck(models.Model):
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="step_checks")
    step = models.ForeignKey(Step, on_delete=models.CASCADE, related_name="checks")
    checked_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("student", "step")]
        verbose_name = "отметка шага"
        verbose_name_plural = "отметки шагов"


def submission_path(instance, filename):
    """Файл ученика кладётся под случайным именем: исходное имя хранится отдельно и в путь не попадает."""
    extension = os.path.splitext(filename)[1].lower()
    return f"submissions/{instance.student_id}/{uuid.uuid4().hex}{extension}"


class Submission(models.Model):
    """Ответ ученика на задание. Каждая отправка — новая запись, последняя считается действующей."""

    student = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="ученик", on_delete=models.CASCADE, related_name="submissions")
    task = models.ForeignKey(Task, verbose_name="задание", on_delete=models.CASCADE, related_name="submissions")
    created_at = models.DateTimeField("отправлено", auto_now_add=True)
    text = models.TextField("текст", blank=True)
    file = models.FileField("файл", upload_to=submission_path, blank=True, max_length=200)
    file_name = models.CharField("имя файла", max_length=200, blank=True)
    values = models.JSONField("ответы", default=dict, blank=True)
    result = models.JSONField("результат проверки", default=dict, blank=True)
    correct = models.PositiveIntegerField("верных", null=True, blank=True)
    total = models.PositiveIntegerField("проверено полей", null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "ответ на задание"
        verbose_name_plural = "ответы на задания"

    def __str__(self):
        return f"{self.student} · {self.task}"
