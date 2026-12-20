"""Собрать начальное содержание сайта из материалов практикума.

python tools/build_seed.py <папка практикума>

Папка практикума — та, где лежат «Наставнику» и «Дорога_24_недели». Скрипт читает программу
(Наставнику/инструменты/программа.json), тексты справки из tools/seed/references и, если есть, задания с ответами из tools/private_seed_tasks.py
и пишет:
  content/course.json              содержание курса без верных ответов
  content/keys.json                верные ответы. В репозиторий не попадает, см. .gitignore
  content/files/practicum-kit.zip  комплект файлов для учеников
  static/img/first-frame.png       пример первого кадра с рамками

Это разовый инструмент для первого наполнения. Дальше содержание меняют в разделе «Управление курсом»
на сайте и выгружают командой: python manage.py export_course content/course.json --keys content/keys.json
Нужен PyMuPDF (pip install pymupdf) только для картинки с рамками.
"""
import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEEK_SLUGS = {
    "privacy": "customer-data", "frames": "first-frames", "cvat": "cvat-project", "rules": "labeling-rules", "tracks": "video-tracks",
    "python": "python-first-check", "counts": "class-counter", "intake": "intake-check", "xmlcsv": "xml-to-table",
    "errors": "annotation-errors", "formats3": "box-formats", "split": "camera-split", "metrics": "box-metrics",
    "linux": "linux-diagnostics", "restore": "cvat-restore", "api": "api-report", "s3": "backup-and-access",
    "pivot": "pivot-table", "sql": "sql-queries", "draft": "prelabel-audit", "sampling": "sampling-control",
    "control": "independent-check", "release": "release", "text": "text-labeling", "audio": "audio-labeling",
    "knn": "simple-classifier", "llm": "llm-basics", "prompt": "prompt-writing", "twoprompts": "prompt-comparison",
    "rubric": "answer-rubric", "sbs": "answer-comparison", "accept": "answer-acceptance",
}
REF_SLUGS = {"formats": "formats", "metrics": "metrics", "sqlref": "sql", "sampling": "sampling", "handover": "handover",
             "experiments": "experiments", "model": "language-model", "promptref": "prompt", "rubricref": "rubric", "review": "model-review"}
MODULE_SLUGS = ["data-and-cvat", "first-programs", "dataset-check", "project-support", "reports", "acceptance", "text-and-audio", "models"]


def remap(text):
    """Коды недель и справки из программы практикума заменить кодами сайта."""
    def one(match):
        table = WEEK_SLUGS if match.group(1) == "w" else REF_SLUGS
        return "{%s:%s}" % (match.group(1), table[match.group(2)])
    return re.sub(r"\{([wp]):(\w+)\}", one, text or "")


def load_seed_tasks(practicum):
    """Задания с ответами лежат в tools/private_seed_tasks.py, которого нет в репозитории."""
    try:
        from private_seed_tasks import seed_tasks
    except ImportError:
        print("tools/private_seed_tasks.py не найден: задания с автоматической проверкой не добавлены.")
        return {}
    return seed_tasks(practicum)


def split_keys(week_slug, tasks):
    """Убрать верные ответы из заданий и вернуть их отдельно."""
    keys = {}
    for task in tasks:
        for field in task.get("fields", []):
            answer, also = field.pop("answer", ""), field.pop("also_accepted", [])
            field.setdefault("options", [])
            field.setdefault("tolerance", 0)
            if answer:
                keys.setdefault(f"{week_slug}/{task['slug']}", {})[field["key"]] = {"answer": answer, "also_accepted": also}
    return keys


def first_frame(kit, target):
    """Кадр s01_f00.png с тремя подписанными рамками."""
    import fitz

    boxes = (("car", (1, 0.878, 0.357), (120, 100, 240, 154)), ("bus", (0.384, 1, 0.82), (94, 237, 292, 298)),
             ("truck", (1, 0.631, 0.953), (343, 369, 524, 436)))
    doc = fitz.open()
    page = doc.new_page(width=960, height=540)
    page.insert_image(page.rect, filename=str(kit / "pilot" / "s01_f00.png"))
    for label, color, (x0, y0, x1, y1) in boxes:
        page.draw_rect(fitz.Rect(x0, y0, x1, y1), color=color, width=4)
        page.draw_rect(fitz.Rect(x0 - 2, y0 - 34, x0 + 96, y0), color=color, fill=color)
        page.insert_text((x0 + 8, y0 - 9), label, fontsize=26, fontname="hebo", color=(0.08, 0.17, 0.26))
    target.parent.mkdir(parents=True, exist_ok=True)
    page.get_pixmap(dpi=72).save(target)


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    practicum = Path(sys.argv[1]).resolve()
    kit = practicum / "Дорога_24_недели"
    program = json.loads((practicum / "Наставнику" / "инструменты" / "программа.json").read_text(encoding="utf-8"))
    extra_tasks = load_seed_tasks(practicum)

    references = []
    for ref in program["references"]:
        source = (ROOT / "tools" / "seed" / "references" / f"{ref['id']}.md").read_text(encoding="utf-8")
        first, _, body = source.partition("\n")
        if not first.startswith("LEAD: "):
            raise SystemExit(f"{ref['id']}.md должен начинаться со строки LEAD:")
        references.append({"slug": REF_SLUGS[ref["id"]], "title": ref["title"], "nav_title": ref["nav"],
                           "lead": first[6:].strip(), "body": remap(body.strip()) + "\n", "is_published": True})

    modules, keys = [], {}
    for index, module in enumerate(program["modules"]):
        weeks = []
        for wid in module["weeks"]:
            w = program["weeks"][wid]
            slug = WEEK_SLUGS[wid]
            theory = w["theory"]
            reference = w.get("ref") or theory.get("page")
            tasks = extra_tasks.get(wid, []) + [{
                "slug": "report", "title": "Результат недели", "kind": "report", "required": True, "allow_file": True, "feedback": "items",
                "description": "Опишите, что получилось, и приложите файл с результатом. Что именно сдавать, сказано выше в блоке "
                               "«Что сдать». Несколько файлов упакуйте в один архив.", "fields": []}]
            keys.update(split_keys(slug, tasks))
            extra = ""
            if w.get("figure") == "frame":
                extra = ("![Кадр s01_f00.png с тремя рамками: car, bus и truck](/static/img/first-frame.png)\n\n"
                         "**Пример первого кадра, s01_f00.png.** На нём одна легковая машина (car), один автобус (bus) и один грузовик (truck): "
                         "всего три объекта. Рамки на картинке нарисованы для примера, в папке `pilot` кадры без рамок.\n")
            weeks.append({
                "slug": slug, "title": w["title"], "lead": remap(w["lead"]), "hours": w.get("hours", 10), "need": remap(w["need"]),
                "theory": {"title": theory["title"] if theory.get("url") else "", "url": theory.get("url", ""), "text": remap(theory["text"])},
                "reference": REF_SLUGS[reference] if reference else None,
                "steps": [remap(step) for step in w["steps"]], "commands": w.get("commands", []),
                "note": remap(w.get("note", "")), "extra": extra, "due": remap(w["due"]), "self_check": remap(w["check"]),
                "hint": remap(w.get("hint", "")), "links": [{"title": m["title"], "url": m["url"]} for m in w.get("more", [])],
                "tasks": tasks, "is_published": True})
        modules.append({"slug": MODULE_SLUGS[index], "title": module["name"], "short_title": module.get("head", ""),
                        "show_title": module["show"], "is_published": True, "weeks": weeks})

    content = ROOT / "content"
    (content / "files").mkdir(parents=True, exist_ok=True)
    files = sorted(p for p in kit.rglob("*") if p.is_file() and "__pycache__" not in p.parts and "ready" not in p.parts)
    with zipfile.ZipFile(content / "files" / "practicum-kit.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in files:
            archive.write(path, path.relative_to(kit).as_posix())
    course = {"format": 1, "references": references, "modules": modules, "materials": [{
        "title": "Комплект практикума", "file": "files/practicum-kit.zip", "is_published": True,
        "description": "Кадры, разметка, заготовки программ, инструменты проверки и программа в PDF. "
                       "Распакуйте архив целиком в отдельную папку: команды из заданий запускаются из неё."}]}
    blob = json.dumps(course, ensure_ascii=False)
    left = sorted(set(re.findall(r"\{[wp]:[-\w]+\}", blob)) - {"{w:%s}" % s for s in WEEK_SLUGS.values()} - {"{p:%s}" % s for s in REF_SLUGS.values()})
    if left or '"answer"' in blob:
        raise SystemExit(f"В файле курса остались неизвестные ссылки или ответы: {left}")
    (content / "course.json").write_text(json.dumps(course, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    (content / "keys.json").write_text(json.dumps(keys, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    first_frame(kit, ROOT / "static" / "img" / "first-frame.png")
    weeks_total = sum(len(m["weeks"]) for m in modules)
    print(f"course.json: модулей {len(modules)}, недель {weeks_total}, страниц справки {len(references)}")
    print(f"keys.json: заданий с ответами {len(keys)}, ответов {sum(len(v) for v in keys.values())}")
    print(f"practicum-kit.zip: файлов {len(files)}")


if __name__ == "__main__":
    main()
