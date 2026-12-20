"""Раздел управления курсом. Здесь добавляются модули, недели, задания, справка и материалы."""
from django.contrib import admin
from django.db import models
from django.forms import Textarea

from .models import Link, Material, Module, Reference, Step, Submission, Task, TaskField, Week, WeekProgress

SMALL_TEXT = {models.TextField: {"widget": Textarea(attrs={"rows": 3, "cols": 90})}}


class WeekInline(admin.TabularInline):
    model = Week
    fields = ("order", "title", "slug", "hours", "is_published")
    extra = 0
    show_change_link = True
    verbose_name_plural = "недели модуля. Полный текст недели открывается по ссылке «Изменить»"

    def has_add_permission(self, request, obj=None):
        # У недели много обязательных полей: новую неделю добавляют на её собственной странице.
        return False


@admin.register(Module)
class ModuleAdmin(admin.ModelAdmin):
    list_display = ("title", "order", "week_count", "show_title", "is_published")
    list_editable = ("order", "is_published")
    search_fields = ("title", "slug")
    inlines = [WeekInline]

    @admin.display(description="недель")
    def week_count(self, obj):
        return obj.weeks.count()


class StepInline(admin.TabularInline):
    model = Step
    fields = ("order", "text")
    extra = 1
    formfield_overrides = SMALL_TEXT


class LinkInline(admin.TabularInline):
    model = Link
    fields = ("order", "title", "url")
    extra = 0


class TaskInline(admin.StackedInline):
    model = Task
    fields = ("order", "title", "slug", "kind", "required", "allow_file", "feedback", "description")
    extra = 0
    show_change_link = True
    formfield_overrides = SMALL_TEXT
    verbose_name_plural = "задания. Поля с ответами добавляются на странице задания, по ссылке «Изменить»"


@admin.register(Week)
class WeekAdmin(admin.ModelAdmin):
    list_display = ("title", "module", "order", "hours", "task_count", "is_published")
    list_editable = ("order", "hours", "is_published")
    list_filter = ("module", "is_published")
    search_fields = ("title", "slug", "lead")
    save_on_top = True
    formfield_overrides = SMALL_TEXT
    fieldsets = (
        (None, {"fields": ("module", "order", "title", "slug", "lead", "hours", "is_published")}),
        ("Материалы и теория", {"fields": ("need", "theory_title", "theory_url", "theory_text", "reference")}),
        ("Практика", {"fields": ("commands", "note", "extra")}),
        ("Сдача", {"fields": ("due", "self_check", "hint")}),
    )
    inlines = [StepInline, TaskInline, LinkInline]

    @admin.display(description="заданий")
    def task_count(self, obj):
        return obj.tasks.count()


class TaskFieldInline(admin.TabularInline):
    model = TaskField
    fields = ("order", "key", "label", "kind", "options", "answer", "also_accepted", "tolerance")
    extra = 1
    formfield_overrides = {models.TextField: {"widget": Textarea(attrs={"rows": 2, "cols": 24})}}


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ("title", "week", "kind", "required", "feedback", "field_count")
    list_filter = ("kind", "required", "week__module")
    search_fields = ("title", "slug", "week__title")
    autocomplete_fields = ("week",)
    inlines = [TaskFieldInline]

    @admin.display(description="полей")
    def field_count(self, obj):
        return obj.fields.count()


@admin.register(Reference)
class ReferenceAdmin(admin.ModelAdmin):
    list_display = ("title", "nav_title", "order", "is_published")
    list_editable = ("order", "is_published")
    search_fields = ("title", "slug", "body")
    formfield_overrides = {models.TextField: {"widget": Textarea(attrs={"rows": 24, "cols": 110})}}


@admin.register(Material)
class MaterialAdmin(admin.ModelAdmin):
    list_display = ("title", "filename", "order", "is_published")
    list_editable = ("order", "is_published")


class ReadOnlyAdmin(admin.ModelAdmin):
    """Работы учеников в этом разделе только для просмотра администратором: проверка идёт в кабинете наставника."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(WeekProgress)
class WeekProgressAdmin(ReadOnlyAdmin):
    list_display = ("student", "week", "status", "hours_spent", "submitted_at", "reviewed_at", "reviewed_by")
    list_filter = ("status", "week__module")
    search_fields = ("student__username", "student__last_name", "week__title")


@admin.register(Submission)
class SubmissionAdmin(ReadOnlyAdmin):
    list_display = ("student", "task", "created_at", "correct", "total", "file_name")
    list_filter = ("task__week__module",)
    search_fields = ("student__username", "student__last_name", "task__title")
