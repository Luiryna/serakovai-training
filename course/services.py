"""Логика курса, которая не привязана к страницам: нумерация недель, тексты, проверка ответов, сводки."""
import re
from collections import defaultdict
from html import escape

import markdown
from django.urls import reverse
from django.utils import timezone
from django.utils.safestring import mark_safe
from markdown.extensions import Extension
from markdown.treeprocessors import Treeprocessor

from .models import Module, Reference, StepCheck, Submission, Task, TaskField, Week, WeekProgress

PLACEHOLDER = re.compile(r"\{([wp]):([-\w]+)\}")
SAFE_LINK = re.compile(r"^(https?://|/|#|mailto:)", re.I)


class Outline:
    """Опубликованная программа с номерами недель. Строится один раз на запрос."""

    def __init__(self):
        weeks_by_module = defaultdict(list)
        weeks = Week.objects.filter(is_published=True, module__is_published=True).select_related("module", "reference")
        for week in weeks:
            weeks_by_module[week.module_id].append(week)
        self.modules, self.weeks, number = [], [], 0
        for module in Module.objects.filter(is_published=True):
            module_weeks = weeks_by_module.get(module.id, [])
            if not module_weeks:
                continue
            module.number = len(self.modules) + 1
            module.week_list = module_weeks
            module.hours = sum(week.hours for week in module_weeks)
            for week in module_weeks:
                number += 1
                week.number = number
                week.module_number = module.number
                week.is_show = week is module_weeks[-1]
                self.weeks.append(week)
            self.modules.append(module)
        self.by_slug = {week.slug: week for week in self.weeks}
        self.references = list(Reference.objects.filter(is_published=True))
        self.reference_by_slug = {ref.slug: ref for ref in self.references}
        self.total_hours = sum(week.hours for week in self.weeks)

    def neighbours(self, week):
        index = self.weeks.index(week)
        return (self.weeks[index - 1] if index else None,
                self.weeks[index + 1] if index + 1 < len(self.weeks) else None)

    # ---- тексты
    def _target(self, kind, slug):
        """Подпись и адрес для {w:код} или {p:код}. Неизвестный код не ломает страницу."""
        if kind == "w":
            week = self.by_slug.get(slug)
            return (str(week.number), week.get_absolute_url()) if week else ("?", "")
        ref = self.reference_by_slug.get(slug)
        return (f"«{ref.title}»", ref.get_absolute_url()) if ref else ("?", "")

    def text(self, value):
        """Обычный текст: всё экранируется, ссылки на недели и справку становятся настоящими ссылками."""
        def link(match):
            label, url = self._target(match.group(1), match.group(2))
            return f'<a href="{escape(url)}">{escape(label)}</a>' if url else escape(label)
        return mark_safe(PLACEHOLDER.sub(link, escape(value or "")))

    def markdown(self, value):
        def link(match):
            label, url = self._target(match.group(1), match.group(2))
            return f"[{label}]({url})" if url else label
        source = PLACEHOLDER.sub(link, value or "")
        html = markdown.markdown(source, extensions=["tables", "fenced_code", "sane_lists", SafeContent()], output_format="html")
        return mark_safe(html)


class LinkFilter(Treeprocessor):
    def run(self, root):
        for element in root.iter("a"):
            href = element.get("href", "")
            if not SAFE_LINK.match(href):
                element.attrib.pop("href", None)
            elif href.lower().startswith("http"):
                element.set("rel", "noopener noreferrer")
                element.set("target", "_blank")
        for element in root.iter("img"):
            if not SAFE_LINK.match(element.get("src", "")):
                element.attrib.pop("src", None)


class SafeContent(Extension):
    """HTML в тексте автора показывается как текст, а не исполняется. Ссылки — только обычные."""

    def extendMarkdown(self, md):
        md.preprocessors.deregister("html_block")
        md.inlinePatterns.deregister("html")
        md.treeprocessors.register(LinkFilter(md), "link_filter", 5)


# ---------------------------------------------------------------------------- проверка ответов
def parse_number(value):
    cleaned = str(value).strip().replace(" ", "").replace("\u00a0", "").replace(",", ".").rstrip("%")
    try:
        return float(cleaned)
    except ValueError:
        return None


def normalize(value):
    return re.sub(r"\s+", " ", str(value)).strip().casefold().replace("ё", "е")


def check_field(field, value):
    """True или False, если у поля есть верный ответ. None, если поле не проверяется автоматически."""
    if not field.answer:
        return None
    if value is None or str(value).strip() == "":
        return False
    accepted = [field.answer] + field.accepted_list
    if field.kind == TaskField.Kind.NUMBER:
        number = parse_number(value)
        if number is None:
            return False
        targets = [parse_number(item) for item in accepted]
        return any(target is not None and abs(number - target) <= field.tolerance + 1e-9 for target in targets)
    return normalize(value) in {normalize(item) for item in accepted}


def check_values(task, values):
    """Проверить ответы на задание. Возвращает (результат по полям, верных, проверено)."""
    result, correct, total = {}, 0, 0
    for field in task.fields.all():
        verdict = check_field(field, values.get(field.key))
        result[field.key] = verdict
        if verdict is not None:
            total += 1
            correct += verdict
    return result, correct, total


# ---------------------------------------------------------------------------- прогресс
def latest_submissions(student, tasks):
    """Последний ответ ученика на каждое из заданий."""
    latest = {}
    for submission in Submission.objects.filter(student=student, task__in=tasks).order_by("task_id", "-created_at", "-id"):
        latest.setdefault(submission.task_id, submission)
    return latest


def touch_progress(student, week):
    """Запись о прогрессе появляется при первом действии ученика на неделе."""
    progress, _ = WeekProgress.objects.get_or_create(student=student, week=week)
    return progress


def missing_required(student, week):
    """Обязательные задания недели, на которые ученик ещё не ответил."""
    tasks = list(week.tasks.filter(required=True))
    done = latest_submissions(student, tasks)
    return [task for task in tasks if task.id not in done]


def submit_week(progress):
    progress.status = WeekProgress.Status.SUBMITTED
    progress.submitted_at = timezone.now()
    progress.save()


def review_week(progress, reviewer, accepted, comment):
    progress.status = WeekProgress.Status.ACCEPTED if accepted else WeekProgress.Status.RETURNED
    progress.mentor_comment = comment
    progress.reviewed_by = reviewer
    progress.reviewed_at = timezone.now()
    progress.save()


def student_summary(student, outline):
    """Сводка по ученику для плана и для кабинета наставника."""
    progress = {item.week_id: item for item in WeekProgress.objects.filter(student=student)}
    rows, accepted, waiting, hours = [], 0, 0, 0
    for week in outline.weeks:
        item = progress.get(week.id)
        status = item.status if item else ""
        accepted += status == WeekProgress.Status.ACCEPTED
        waiting += status == WeekProgress.Status.SUBMITTED
        hours += float(item.hours_spent or 0) if item else 0
        rows.append({"week": week, "progress": item, "status": status,
                     "status_label": item.get_status_display() if item else "Не начато"})
    current = next((row["week"] for row in rows if row["status"] != WeekProgress.Status.ACCEPTED), None)
    last = max((item.updated_at for item in progress.values()), default=None)
    return {"rows": rows, "accepted": accepted, "waiting": waiting, "hours": hours, "total": len(outline.weeks),
            "current": current, "last_activity": last,
            "percent": round(100 * accepted / len(outline.weeks)) if outline.weeks else 0}


def checked_steps(student, week):
    return set(StepCheck.objects.filter(student=student, step__week=week).values_list("step_id", flat=True))


def week_tasks(week):
    return list(Task.objects.filter(week=week).prefetch_related("fields"))
