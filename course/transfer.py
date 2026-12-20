"""Перенос содержания курса между базой и файлом.

Файл курса (content/course.json) не содержит верных ответов: его можно хранить в открытом репозитории.
Ответы выгружаются отдельным файлом ключей, который в репозиторий не кладут.
"""
import json
import shutil
from pathlib import Path

from django.conf import settings
from django.db import transaction

from .models import Link, Material, Module, Reference, Step, Task, TaskField, Week

FORMAT = 1


def export_course():
    """Вернуть (курс, ключи) в виде словарей, готовых для записи в JSON."""
    keys = {}
    references = [{"slug": r.slug, "title": r.title, "nav_title": r.nav_title, "lead": r.lead, "body": r.body,
                   "is_published": r.is_published} for r in Reference.objects.all()]
    modules = []
    for module in Module.objects.all():
        weeks = []
        for week in module.weeks.order_by("order", "id").select_related("reference"):
            tasks = []
            for task in week.tasks.all():
                fields = []
                for field in task.fields.all():
                    fields.append({"key": field.key, "label": field.label, "kind": field.kind, "options": field.option_list,
                                   "tolerance": field.tolerance})
                    if field.answer or field.also_accepted:
                        keys.setdefault(f"{week.slug}/{task.slug}", {})[field.key] = {
                            "answer": field.answer, "also_accepted": field.accepted_list}
                tasks.append({"slug": task.slug, "title": task.title, "kind": task.kind, "description": task.description,
                              "required": task.required, "allow_file": task.allow_file, "feedback": task.feedback, "fields": fields})
            weeks.append({
                "slug": week.slug, "title": week.title, "lead": week.lead, "hours": week.hours, "need": week.need,
                "theory": {"title": week.theory_title, "url": week.theory_url, "text": week.theory_text},
                "reference": week.reference.slug if week.reference else None,
                "steps": [step.text for step in week.steps.all()],
                "commands": week.command_list, "note": week.note, "extra": week.extra,
                "due": week.due, "self_check": week.self_check, "hint": week.hint,
                "links": [{"title": link.title, "url": link.url} for link in week.links.all()],
                "tasks": tasks, "is_published": week.is_published,
            })
        modules.append({"slug": module.slug, "title": module.title, "short_title": module.short_title,
                        "show_title": module.show_title, "is_published": module.is_published, "weeks": weeks})
    materials = [{"title": m.title, "description": m.description, "file": "files/" + m.filename, "is_published": m.is_published}
                 for m in Material.objects.all()]
    return {"format": FORMAT, "references": references, "modules": modules, "materials": materials}, keys


def export_material_files(target_dir):
    """Скопировать файлы материалов рядом с файлом курса, в папку files."""
    target_dir.mkdir(parents=True, exist_ok=True)
    for material in Material.objects.all():
        with material.file.open("rb") as source, open(target_dir / material.filename, "wb") as target:
            shutil.copyfileobj(source, target)


@transaction.atomic
def import_course(data, keys=None, base_dir=None):
    """Загрузить курс из словаря. Записи находятся по коду: существующие обновляются, новые создаются.

    Ничего не удаляется: недели и задания, которых нет в файле, остаются в базе, потому что к ним
    привязаны работы учеников. Их список возвращается в отчёте. Если ключи не переданы, верные ответы
    в базе не меняются.
    """
    if data.get("format") != FORMAT:
        raise ValueError(f"Неизвестный формат файла курса: {data.get('format')!r}. Ожидается {FORMAT}.")
    report = {"references": 0, "modules": 0, "weeks": 0, "tasks": 0, "fields": 0, "materials": 0, "answers": 0, "not_in_file": []}
    references = {}
    for index, item in enumerate(data.get("references", []), 1):
        ref, _ = Reference.objects.update_or_create(slug=item["slug"], defaults={
            "title": item["title"], "nav_title": item.get("nav_title", ""), "lead": item.get("lead", ""),
            "body": item["body"], "order": index * 10, "is_published": item.get("is_published", True)})
        references[ref.slug] = ref
        report["references"] += 1
    seen_weeks, seen_tasks = set(), set()
    for module_index, module_data in enumerate(data.get("modules", []), 1):
        module, _ = Module.objects.update_or_create(slug=module_data["slug"], defaults={
            "title": module_data["title"], "short_title": module_data.get("short_title", ""),
            "show_title": module_data.get("show_title", ""), "order": module_index * 10,
            "is_published": module_data.get("is_published", True)})
        report["modules"] += 1
        for week_index, item in enumerate(module_data.get("weeks", []), 1):
            theory = item.get("theory") or {}
            ref_slug = item.get("reference")
            if ref_slug and ref_slug not in references:
                references[ref_slug] = Reference.objects.filter(slug=ref_slug).first()
                if references[ref_slug] is None:
                    raise ValueError(f"Неделя {item['slug']} ссылается на справку {ref_slug}, которой нет ни в файле, ни в базе.")
            week, _ = Week.objects.update_or_create(slug=item["slug"], defaults={
                "module": module, "order": week_index * 10, "title": item["title"], "lead": item.get("lead", ""),
                "hours": item.get("hours", 10), "need": item.get("need", ""),
                "theory_title": theory.get("title", ""), "theory_url": theory.get("url", ""), "theory_text": theory.get("text", ""),
                "reference": references.get(ref_slug) if ref_slug else None,
                "commands": "\n".join(item.get("commands", [])), "note": item.get("note", ""), "extra": item.get("extra", ""),
                "due": item.get("due", ""), "self_check": item.get("self_check", ""), "hint": item.get("hint", ""),
                "is_published": item.get("is_published", True)})
            seen_weeks.add(week.id)
            report["weeks"] += 1
            sync_steps(week, item.get("steps", []))
            week.links.all().delete()
            Link.objects.bulk_create([Link(week=week, order=i * 10, title=link["title"], url=link["url"])
                                      for i, link in enumerate(item.get("links", []), 1)])
            for task_index, task_data in enumerate(item.get("tasks", []), 1):
                task, _ = Task.objects.update_or_create(week=week, slug=task_data["slug"], defaults={
                    "order": task_index * 10, "title": task_data["title"], "kind": task_data.get("kind", Task.Kind.REPORT),
                    "description": task_data.get("description", ""), "required": task_data.get("required", True),
                    "allow_file": task_data.get("allow_file", True), "feedback": task_data.get("feedback", Task.Feedback.ITEMS)})
                seen_tasks.add(task.id)
                report["tasks"] += 1
                task_keys = (keys or {}).get(f"{week.slug}/{task.slug}", {})
                kept = []
                for field_index, field_data in enumerate(task_data.get("fields", []), 1):
                    defaults = {"order": field_index * 10, "label": field_data["label"], "kind": field_data.get("kind", TaskField.Kind.NUMBER),
                                "options": "\n".join(field_data.get("options", [])), "tolerance": field_data.get("tolerance", 0)}
                    if keys is not None and field_data["key"] in task_keys:
                        answer = task_keys[field_data["key"]]
                        defaults["answer"] = str(answer.get("answer", ""))
                        defaults["also_accepted"] = "; ".join(map(str, answer.get("also_accepted", [])))
                        report["answers"] += 1
                    field, _ = TaskField.objects.update_or_create(task=task, key=field_data["key"], defaults=defaults)
                    kept.append(field.id)
                    report["fields"] += 1
                task.fields.exclude(id__in=kept).delete()
    for week in Week.objects.exclude(id__in=seen_weeks):
        report["not_in_file"].append(f"неделя {week.slug}")
    for task in Task.objects.filter(week_id__in=seen_weeks).exclude(id__in=seen_tasks).select_related("week"):
        report["not_in_file"].append(f"задание {task.week.slug}/{task.slug}")
    for index, item in enumerate(data.get("materials", []), 1):
        source = (Path(base_dir) / item["file"]) if base_dir else None
        if source is None or not source.is_file():
            raise ValueError(f"Файл материала не найден: {item['file']}")
        target = Path(settings.MEDIA_ROOT) / "materials" / source.name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        Material.objects.update_or_create(title=item["title"], defaults={
            "description": item.get("description", ""), "file": f"materials/{source.name}", "order": index * 10,
            "is_published": item.get("is_published", True)})
        report["materials"] += 1
    return report


def sync_steps(week, texts):
    """Шаги сопоставляются по порядку: отметки учеников на сохранившихся шагах не теряются."""
    steps = list(week.steps.all())
    for index, text in enumerate(texts):
        if index < len(steps):
            if steps[index].text != text or steps[index].order != (index + 1) * 10:
                steps[index].text, steps[index].order = text, (index + 1) * 10
                steps[index].save()
        else:
            Step.objects.create(week=week, order=(index + 1) * 10, text=text)
    for extra in steps[len(texts):]:
        extra.delete()


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
