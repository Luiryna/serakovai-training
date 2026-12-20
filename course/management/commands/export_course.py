from pathlib import Path

from django.core.management.base import BaseCommand

from course.transfer import export_course, export_material_files, write_json


class Command(BaseCommand):
    help = ("Выгрузить содержание курса из базы в файл. Верные ответы в файл курса не попадают: "
            "они пишутся отдельно, если задан --keys.")

    def add_arguments(self, parser):
        parser.add_argument("path", help="куда записать курс, например content/course.json")
        parser.add_argument("--keys", help="куда записать верные ответы. Этот файл не кладут в открытый репозиторий")
        parser.add_argument("--with-files", action="store_true", help="скопировать файлы материалов в папку files рядом с файлом курса")

    def handle(self, *args, **options):
        course, keys = export_course()
        path = Path(options["path"])
        write_json(path, course)
        weeks = sum(len(module["weeks"]) for module in course["modules"])
        self.stdout.write(self.style.SUCCESS(f"Курс записан в {path}: модулей {len(course['modules'])}, недель {weeks}."))
        if options["keys"]:
            write_json(options["keys"], keys)
            self.stdout.write(f"Верные ответы записаны в {options['keys']}: заданий {len(keys)}.")
        elif keys:
            self.stdout.write("Верные ответы не выгружены. Чтобы сохранить их, добавьте --keys путь.")
        if options["with_files"]:
            export_material_files(path.parent / "files")
            self.stdout.write(f"Файлы материалов скопированы в {path.parent / 'files'}.")
