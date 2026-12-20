from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from course.models import Module
from course.transfer import import_course, read_json


class Command(BaseCommand):
    help = ("Загрузить содержание курса из файла. Существующие недели и задания обновляются по коду, "
            "новые создаются, ничего не удаляется. Работы учеников не затрагиваются.")

    def add_arguments(self, parser):
        parser.add_argument("path", help="файл курса, например content/course.json")
        parser.add_argument("--keys", help="файл с верными ответами. Без него ответы в базе не меняются")
        parser.add_argument("--if-empty", action="store_true", help="ничего не делать, если в базе уже есть модули")

    def handle(self, *args, **options):
        if options["if_empty"] and Module.objects.exists():
            self.stdout.write("В базе уже есть содержание курса, загрузка пропущена.")
            return
        path = Path(options["path"])
        if not path.is_file():
            raise CommandError(f"Файл не найден: {path}")
        keys = None
        if options["keys"]:
            keys_path = Path(options["keys"])
            if keys_path.is_file():
                keys = read_json(keys_path)
            else:
                self.stdout.write(self.style.WARNING(f"Файл ключей не найден: {keys_path}. Верные ответы не загружены."))
        try:
            report = import_course(read_json(path), keys=keys, base_dir=path.parent)
        except (ValueError, KeyError) as error:
            raise CommandError(f"Файл курса не загружен: {error}")
        self.stdout.write(self.style.SUCCESS(
            "Загружено: модулей {modules}, недель {weeks}, заданий {tasks}, полей {fields}, верных ответов {answers}, "
            "страниц справки {references}, материалов {materials}.".format(**report)))
        if report["not_in_file"]:
            self.stdout.write("Есть в базе, но нет в файле (не тронуто): " + ", ".join(report["not_in_file"]))
