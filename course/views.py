import os
import re
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.models import User
from accounts.views import mentor_required

from . import services
from .models import Material, Step, StepCheck, Submission, Task, WeekProgress

Status = WeekProgress.Status


def get_week(outline, slug):
    week = outline.by_slug.get(slug)
    if week is None:
        raise Http404("Такой недели нет в программе.")
    return week


@login_required
def home(request):
    return redirect("mentor_dashboard" if request.user.is_mentor else "plan")


@login_required
def plan(request):
    outline = services.Outline()
    summary = services.student_summary(request.user, outline) if request.user.is_student else None
    status = {row["week"].id: row for row in summary["rows"]} if summary else {}
    for week in outline.weeks:
        row = status.get(week.id)
        week.status = row["status"] if row else ""
        week.status_label = row["status_label"] if row else ""
    return render(request, "course/plan.html", {"outline": outline, "summary": summary})


def answer_layout(labels):
    """Как расставить поля ответа, чтобы они стояли ровно.

    Длинные вопросы идут списком: вопрос слева, поле справа. Много коротких подписей идут плиткой.
    Если подписи повторяются по кругу («кадр · car», «кадр · bus», «кадр · truck»),
    в ряду столько полей, сколько подписей в круге: одна строка — один кадр.
    """
    if len(labels) < 5 or max(len(label) for label in labels) > 24:
        return "list", 0
    tails = [re.split(r" · |: |, ", label)[-1] for label in labels]
    for period in range(2, 7):
        if len(labels) % period or len(labels) == period or len(set(tails[:period])) != period:
            continue
        if all(tail == tails[index % period] for index, tail in enumerate(tails)):
            return "tiles", period
    return "tiles", 0


def task_cards(tasks, latest, viewer_is_mentor):
    """Задания недели вместе с последним ответом, готовые для шаблона."""
    cards = []
    for task in tasks:
        submission = latest.get(task.id)
        show_items = viewer_is_mentor or task.feedback == task.Feedback.ITEMS
        fields = []
        for field in task.fields.all():
            verdict = submission.result.get(field.key) if submission else None
            fields.append({
                "field": field,
                "value": submission.values.get(field.key, "") if submission else "",
                "verdict": verdict if show_items else None,
            })
        show_score = submission is not None and submission.total and (viewer_is_mentor or task.feedback != task.Feedback.HIDDEN)
        layout, cols = answer_layout([item["field"].label for item in fields])
        numeric = bool(fields) and all(item["field"].kind == "number" for item in fields)
        cards.append({"task": task, "submission": submission, "fields": fields, "show_score": show_score,
                      "layout": layout, "cols": cols, "numeric": numeric})
    return cards


@login_required
def week(request, slug):
    outline = services.Outline()
    current = get_week(outline, slug)
    previous, following = outline.neighbours(current)
    tasks = services.week_tasks(current)
    context = {"outline": outline, "week": current, "previous": previous, "following": following,
               "steps": list(current.steps.all()), "links": list(current.links.all()), "is_student": request.user.is_student}
    if request.user.is_student:
        progress = WeekProgress.objects.filter(student=request.user, week=current).first()
        latest = services.latest_submissions(request.user, tasks)
        context.update({
            "progress": progress,
            "locked": bool(progress and progress.is_locked),
            "checked": services.checked_steps(request.user, current),
            "cards": task_cards(tasks, latest, viewer_is_mentor=False),
            "missing": [task for task in tasks if task.required and task.id not in latest],
        })
    else:
        context["cards"] = task_cards(tasks, {}, viewer_is_mentor=False)
    return render(request, "course/week.html", context)


def student_week_or_403(request, week):
    """Действия с прогрессом доступны только ученику и только пока неделя не на проверке."""
    if not request.user.is_student:
        raise PermissionDenied
    progress = services.touch_progress(request.user, week)
    return progress


@require_POST
@login_required
def step_toggle(request, pk):
    step = get_object_or_404(Step.objects.select_related("week"), pk=pk)
    outline = services.Outline()
    current = get_week(outline, step.week.slug)
    progress = student_week_or_403(request, current)
    wants_json = request.headers.get("X-Requested-With") == "fetch"
    if progress.is_locked:
        if wants_json:
            return JsonResponse({"error": "Неделя на проверке или принята, отметки не меняются."}, status=409)
        messages.error(request, "Неделя на проверке или принята, отметки не меняются.")
        return redirect(current)
    check = StepCheck.objects.filter(student=request.user, step=step).first()
    if check:
        check.delete()
    else:
        StepCheck.objects.create(student=request.user, step=step)
    if wants_json:
        return JsonResponse({"checked": check is None})
    return redirect(current)


@require_POST
@login_required
def week_update(request, slug):
    """Часы, заметка и статус недели. Действие передаётся в поле action."""
    outline = services.Outline()
    current = get_week(outline, slug)
    progress = student_week_or_403(request, current)
    action = request.POST.get("action", "save")
    if action == "recall":
        if progress.status == Status.SUBMITTED:
            progress.status = Status.IN_PROGRESS
            progress.save()
            messages.success(request, "Неделя возвращена в работу. Когда закончите правки, сдайте её снова.")
        return redirect(current)
    if progress.is_locked:
        messages.error(request, "Неделя на проверке или принята. Чтобы что-то поправить, сначала верните её в работу.")
        return redirect(current)
    hours = request.POST.get("hours_spent", "").strip().replace(",", ".")
    if hours:
        try:
            value = Decimal(hours)
            if not 0 <= value <= 200:
                raise InvalidOperation
            progress.hours_spent = value.quantize(Decimal("0.1"))
        except InvalidOperation:
            messages.error(request, "Часы запишите числом, например 9 или 10.5.")
            return redirect(current)
    else:
        progress.hours_spent = None
    progress.student_note = request.POST.get("student_note", "").strip()[:4000]
    if action == "stand":
        progress.status = Status.NEEDS_STAND
    elif action == "work":
        progress.status = Status.IN_PROGRESS
    progress.save()
    if action == "submit":
        missing = services.missing_required(request.user, current)
        if missing:
            names = ", ".join(f"«{task.title}»" for task in missing)
            messages.error(request, f"Сначала ответьте на обязательные задания: {names}.")
        else:
            services.submit_week(progress)
            messages.success(request, "Неделя отправлена наставнику.")
    else:
        messages.success(request, "Сохранено.")
    return redirect(current)


def validate_upload(upload):
    extension = os.path.splitext(upload.name)[1].lower()
    if extension not in settings.ALLOWED_UPLOAD_EXTENSIONS:
        return "Такой файл приложить нельзя. Подходят: " + ", ".join(sorted(settings.ALLOWED_UPLOAD_EXTENSIONS)) + "."
    if upload.size > settings.MAX_UPLOAD_MB * 1024 * 1024:
        return f"Файл больше {settings.MAX_UPLOAD_MB} МБ. Уменьшите его или приложите архив .zip."
    return ""


@require_POST
@login_required
def task_submit(request, pk):
    task = get_object_or_404(Task.objects.select_related("week"), pk=pk)
    outline = services.Outline()
    current = get_week(outline, task.week.slug)
    progress = student_week_or_403(request, current)
    target = current.get_absolute_url() + f"#task-{task.id}"
    if progress.is_locked:
        messages.error(request, "Неделя на проверке или принята. Чтобы изменить ответ, сначала верните её в работу.")
        return redirect(target)
    submission = Submission(student=request.user, task=task)
    if task.kind == task.Kind.FIELDS:
        submission.values = {field.key: request.POST.get(f"f_{field.key}", "").strip()[:200] for field in task.fields.all()}
        if not any(submission.values.values()):
            messages.error(request, "Заполните хотя бы одно поле.")
            return redirect(target)
        submission.result, submission.correct, submission.total = services.check_values(task, submission.values)
    else:
        submission.text = request.POST.get("text", "").strip()[:20000]
        upload = request.FILES.get("file") if task.allow_file else None
        previous = services.latest_submissions(request.user, [task]).get(task.id)
        if upload:
            error = validate_upload(upload)
            if error:
                messages.error(request, error)
                return redirect(target)
            submission.file = upload
            submission.file_name = os.path.basename(upload.name)[:200]
        elif previous and previous.file and request.POST.get("keep_file"):
            submission.file = previous.file.name
            submission.file_name = previous.file_name
        if not submission.text and not submission.file:
            messages.error(request, "Напишите текст или приложите файл.")
            return redirect(target)
    submission.save()
    messages.success(request, f"Ответ на задание «{task.title}» сохранён.")
    return redirect(target)


@login_required
def submission_file(request, pk):
    """Файл из ответа отдаётся только самому ученику, его наставнику и администратору."""
    submission = get_object_or_404(Submission.objects.select_related("student"), pk=pk)
    if not submission.file:
        raise Http404
    if request.user != submission.student and not request.user.can_review(submission.student):
        raise PermissionDenied
    return FileResponse(submission.file.open("rb"), as_attachment=True, filename=submission.file_name or "file")


@login_required
def reference_list(request):
    return render(request, "course/reference_list.html", {"outline": services.Outline()})


@login_required
def reference(request, slug):
    outline = services.Outline()
    page = outline.reference_by_slug.get(slug)
    if page is None:
        raise Http404("Такой страницы справки нет.")
    index = outline.references.index(page)
    weeks = [week for week in outline.weeks if week.reference_id == page.id]
    return render(request, "course/reference.html", {
        "outline": outline, "page": page, "weeks": weeks,
        "previous": outline.references[index - 1] if index else None,
        "following": outline.references[index + 1] if index + 1 < len(outline.references) else None,
    })


@login_required
def materials(request):
    return render(request, "course/materials.html", {"materials": Material.objects.filter(is_published=True)})


@login_required
def material_download(request, pk):
    material = get_object_or_404(Material, pk=pk, is_published=True)
    return FileResponse(material.file.open("rb"), as_attachment=True, filename=material.filename)


@login_required
def trainers(request):
    return render(request, "course/trainers.html")


# ---------------------------------------------------------------------------- наставник
@mentor_required
def mentor_dashboard(request):
    outline = services.Outline()
    students = list(request.user.students_in_scope().filter(is_active=True).select_related("mentor"))
    rows = [{"student": student, "summary": services.student_summary(student, outline)} for student in students]
    queue = (WeekProgress.objects.filter(student__in=students, status=Status.SUBMITTED, week__in=outline.weeks)
             .select_related("student", "week").order_by("submitted_at"))
    queue = list(queue)
    for item in queue:
        item.week_number = outline.by_slug[item.week.slug].number
    return render(request, "course/mentor_dashboard.html", {"rows": rows, "queue": queue, "outline": outline})


def student_or_403(request, pk):
    student = get_object_or_404(User, pk=pk)
    if not request.user.can_review(student):
        raise PermissionDenied
    return student


@mentor_required
def mentor_student(request, pk):
    student = student_or_403(request, pk)
    outline = services.Outline()
    summary = services.student_summary(student, outline)
    status = {row["week"].id: row for row in summary["rows"]}
    for week in outline.weeks:
        week.status = status[week.id]["status"]
        week.status_label = status[week.id]["status_label"]
        week.student_progress = status[week.id]["progress"]
    return render(request, "course/mentor_student.html", {"student": student, "outline": outline, "summary": summary})


@mentor_required
def mentor_week(request, pk, slug):
    """Работа ученика за неделю: отметки шагов, ответы, файлы. Здесь наставник принимает или возвращает неделю."""
    student = student_or_403(request, pk)
    outline = services.Outline()
    current = get_week(outline, slug)
    tasks = services.week_tasks(current)
    progress = WeekProgress.objects.filter(student=student, week=current).first()
    if request.method == "POST":
        if progress is None:
            messages.error(request, "Ученик ещё не начинал эту неделю.")
            return redirect("mentor_week", pk=student.pk, slug=current.slug)
        action = request.POST.get("action")
        comment = request.POST.get("mentor_comment", "").strip()[:4000]
        if action == "return" and not comment:
            messages.error(request, "Напишите, что нужно исправить: без комментария ученик не поймёт, почему неделя возвращена.")
        elif action in ("accept", "return"):
            services.review_week(progress, request.user, accepted=action == "accept", comment=comment)
            messages.success(request, "Неделя принята." if action == "accept" else "Неделя возвращена ученику.")
            return redirect("mentor_student", pk=student.pk)
        return redirect("mentor_week", pk=student.pk, slug=current.slug)
    latest = services.latest_submissions(student, tasks)
    history = {}
    for submission in Submission.objects.filter(student=student, task__in=tasks):
        history[submission.task_id] = history.get(submission.task_id, 0) + 1
    cards = task_cards(tasks, latest, viewer_is_mentor=True)
    for card in cards:
        card["attempts"] = history.get(card["task"].id, 0)
    previous, following = outline.neighbours(current)
    return render(request, "course/mentor_week.html", {
        "student": student, "outline": outline, "week": current, "progress": progress, "cards": cards,
        "steps": list(current.steps.all()), "checked": services.checked_steps(student, current),
        "previous": previous, "following": following,
    })
