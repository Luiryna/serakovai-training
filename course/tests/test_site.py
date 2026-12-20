import json
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import EDITORS_GROUP, User
from course import services, views
from course.models import Module, Reference, Step, StepCheck, Submission, Task, TaskField, Week, WeekProgress
from course.transfer import export_course, import_course

PASSWORD = "uchebny-parol-2026"
SECRET_ANSWER = "sekretny-otvet-9173"
MEDIA = tempfile.mkdtemp(prefix="practicum-test-media-")


def tearDownModule():
    shutil.rmtree(MEDIA, ignore_errors=True)


@override_settings(MEDIA_ROOT=MEDIA)
class SiteCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.mentor = User.objects.create_user("mentor", password=PASSWORD, role=User.Role.MENTOR, first_name="Мария")
        cls.other_mentor = User.objects.create_user("other-mentor", password=PASSWORD, role=User.Role.MENTOR)
        cls.admin = User.objects.create_superuser("root", password=PASSWORD)
        cls.student = User.objects.create_user("student", password=PASSWORD, mentor=cls.mentor, first_name="Олег")
        cls.stranger = User.objects.create_user("stranger", password=PASSWORD, mentor=cls.other_mentor)
        cls.reference = Reference.objects.create(slug="formats", title="Форматы", body="Текст справки", order=10)
        first = Module.objects.create(slug="first", title="Первый модуль", show_title="Показ первого", order=10)
        second = Module.objects.create(slug="second", title="Второй модуль", order=20)
        cls.week_a = Week.objects.create(module=first, slug="week-a", title="Неделя А", lead="Вводная", order=10, hours=12,
                                         due="Сдать файл", self_check="Проверить", reference=cls.reference,
                                         theory_text="Смотрите неделю {w:week-b} и справку {p:formats}.")
        cls.week_b = Week.objects.create(module=second, slug="week-b", title="Неделя Б", lead="Вводная", order=10,
                                         due="Сдать", self_check="Проверить")
        cls.hidden_week = Week.objects.create(module=second, slug="draft-week", title="Черновик", lead="-", order=20,
                                              due="-", self_check="-", is_published=False)
        cls.step = Step.objects.create(week=cls.week_a, order=10, text="Первый шаг")
        cls.report = Task.objects.create(week=cls.week_a, slug="report", title="Отчёт", kind=Task.Kind.REPORT, order=20)
        cls.quiz = Task.objects.create(week=cls.week_a, slug="quiz", title="Числа", kind=Task.Kind.FIELDS, order=10, required=False)
        TaskField.objects.create(task=cls.quiz, key="count", label="Сколько кадров?", kind=TaskField.Kind.NUMBER, answer="48", order=10)
        TaskField.objects.create(task=cls.quiz, key="word", label="Кодовое слово", kind=TaskField.Kind.TEXT, answer=SECRET_ANSWER, order=20)
        TaskField.objects.create(task=cls.quiz, key="free", label="Без ключа", kind=TaskField.Kind.TEXT, order=30)

    def login(self, user):
        self.client.force_login(user)

    def answer_quiz(self, count="48", word="мимо"):
        return self.client.post(reverse("task_submit", args=[self.quiz.id]), {"f_count": count, "f_word": word, "f_free": "x"})

    def send_report(self, **extra):
        return self.client.post(reverse("task_submit", args=[self.report.id]), {"text": "Готово", **extra})


class AccessTests(SiteCase):
    def test_anonymous_is_sent_to_login(self):
        for name, args in (("plan", []), ("week", ["week-a"]), ("materials", []), ("mentor_dashboard", []), ("students", [])):
            response = self.client.get(reverse(name, args=args))
            self.assertEqual(response.status_code, 302, name)
            self.assertIn(reverse("login"), response["Location"], name)

    def test_student_cannot_open_mentor_pages(self):
        self.login(self.student)
        for name, args in (("mentor_dashboard", []), ("students", []), ("mentor_student", [self.student.pk]),
                           ("mentor_week", [self.student.pk, "week-a"])):
            self.assertEqual(self.client.get(reverse(name, args=args)).status_code, 403, name)
        self.assertEqual(self.client.get(reverse("home")).status_code, 302)
        self.assertEqual(self.client.get("/admin/").status_code, 302)

    def test_mentor_sees_only_own_students(self):
        self.login(self.mentor)
        self.assertEqual(self.client.get(reverse("mentor_student", args=[self.student.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("mentor_student", args=[self.stranger.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("mentor_week", args=[self.stranger.pk, "week-a"])).status_code, 403)
        page = self.client.get(reverse("mentor_dashboard")).content.decode()
        self.assertIn("Олег", page)
        self.assertNotIn("stranger", page)

    def test_admin_sees_everyone(self):
        self.login(self.admin)
        self.assertEqual(self.client.get(reverse("mentor_student", args=[self.stranger.pk])).status_code, 200)

    def test_mentor_edits_content_but_not_users(self):
        self.assertTrue(self.mentor.is_staff)
        self.assertTrue(self.mentor.groups.filter(name=EDITORS_GROUP).exists())
        self.assertTrue(self.mentor.has_perm("course.add_week"))
        self.assertTrue(self.mentor.has_perm("course.change_taskfield"))
        self.assertFalse(self.mentor.has_perm("accounts.change_user"))
        self.assertFalse(self.mentor.has_perm("course.change_weekprogress"))
        self.assertFalse(self.student.is_staff)
        self.login(self.mentor)
        self.assertEqual(self.client.get("/admin/course/week/").status_code, 200)
        self.assertEqual(self.client.get("/admin/accounts/user/").status_code, 403)


class OutlineTests(SiteCase):
    def test_numbers_follow_module_order(self):
        outline = services.Outline()
        self.assertEqual([(w.slug, w.number) for w in outline.weeks], [("week-a", 1), ("week-b", 2)])
        Module.objects.filter(slug="second").update(order=5)
        self.assertEqual([(w.slug, w.number) for w in services.Outline().weeks], [("week-b", 1), ("week-a", 2)])

    def test_unpublished_week_is_hidden(self):
        self.login(self.student)
        self.assertEqual(self.client.get(reverse("week", args=["draft-week"])).status_code, 404)
        self.assertNotIn("Черновик", self.client.get(reverse("plan")).content.decode())

    def test_placeholders_become_links(self):
        outline = services.Outline()
        html = str(outline.text("Неделя {w:week-b}, справка {p:formats}, нет {w:nope} <b>"))
        self.assertIn('<a href="/week/week-b/">2</a>', html)
        self.assertIn("«Форматы»", html)
        self.assertIn("нет ?", html)
        self.assertIn("&lt;b&gt;", html)

    def test_markdown_does_not_run_author_html(self):
        outline = services.Outline()
        html = str(outline.markdown("<script>alert(1)</script>\n\n[x](javascript:alert(1)) [ok](https://example.com)\n\n| a | b |\n| - | - |\n| 1 | 2 |"))
        self.assertNotIn("<script>", html)
        self.assertNotIn("javascript:", html)
        self.assertIn('href="https://example.com"', html)
        self.assertIn("<table>", html)


class CheckTests(SiteCase):
    def field(self, **kwargs):
        return TaskField(task=self.quiz, key="k", label="l", **kwargs)

    def test_number_with_tolerance_and_comma(self):
        field = self.field(kind=TaskField.Kind.NUMBER, answer="6.23", tolerance=0.01)
        self.assertTrue(services.check_field(field, "6,24"))
        self.assertTrue(services.check_field(field, " 6.22 "))
        self.assertFalse(services.check_field(field, "6.3"))
        self.assertFalse(services.check_field(field, "много"))
        self.assertFalse(services.check_field(field, ""))

    def test_choice_with_accepted_alternative(self):
        field = self.field(kind=TaskField.Kind.CHOICE, answer="нельзя", also_accepted="спросить")
        self.assertTrue(services.check_field(field, "Спросить"))
        self.assertTrue(services.check_field(field, "нельзя"))
        self.assertFalse(services.check_field(field, "можно"))

    def test_text_ignores_case_and_yo(self):
        field = self.field(kind=TaskField.Kind.TEXT, answer="Ёлка  зелёная")
        self.assertTrue(services.check_field(field, "елка зеленая"))

    def test_field_without_answer_is_not_checked(self):
        self.assertIsNone(services.check_field(self.field(kind=TaskField.Kind.TEXT), "что угодно"))


class StudentFlowTests(SiteCase):
    def test_answers_are_checked_and_keys_stay_on_server(self):
        self.login(self.student)
        self.answer_quiz()
        submission = Submission.objects.get(task=self.quiz)
        self.assertEqual((submission.correct, submission.total), (1, 2))
        self.assertEqual(submission.result, {"count": True, "word": False, "free": None})
        page = self.client.get(reverse("week", args=["week-a"])).content.decode()
        self.assertIn("Верно 1 из 2", page)
        self.assertNotIn(SECRET_ANSWER, page)

    def test_hidden_feedback_shows_nothing_to_student(self):
        Task.objects.filter(pk=self.quiz.pk).update(feedback=Task.Feedback.HIDDEN)
        self.login(self.student)
        self.answer_quiz()
        page = self.client.get(reverse("week", args=["week-a"])).content.decode()
        self.assertNotIn("Верно 1 из 2", page)
        self.assertNotIn('class="mark', page)
        self.assertIn("Результат проверки увидит наставник", page)
        self.login(self.mentor)
        review = self.client.get(reverse("mentor_week", args=[self.student.pk, "week-a"])).content.decode()
        self.assertIn("Верно 1 из 2", review)
        self.assertIn(SECRET_ANSWER, review)

    def test_step_toggle(self):
        self.login(self.student)
        url = reverse("step_toggle", args=[self.step.id])
        self.assertEqual(self.client.post(url, headers={"X-Requested-With": "fetch"}).json(), {"checked": True})
        self.assertTrue(StepCheck.objects.filter(student=self.student, step=self.step).exists())
        self.assertEqual(self.client.post(url, headers={"X-Requested-With": "fetch"}).json(), {"checked": False})
        self.assertEqual(WeekProgress.objects.get(student=self.student, week=self.week_a).status, "in_progress")

    def test_week_cannot_be_submitted_without_required_task(self):
        self.login(self.student)
        self.client.post(reverse("week_update", args=["week-a"]), {"action": "submit", "hours_spent": "9,5"})
        progress = WeekProgress.objects.get(student=self.student, week=self.week_a)
        self.assertEqual(progress.status, "in_progress")
        self.assertEqual(float(progress.hours_spent), 9.5)

    def test_full_review_cycle(self):
        self.login(self.student)
        self.send_report()
        self.client.post(reverse("week_update", args=["week-a"]), {"action": "submit", "hours_spent": "10"})
        progress = WeekProgress.objects.get(student=self.student, week=self.week_a)
        self.assertEqual(progress.status, "submitted")
        # Пока неделя на проверке, ответы и отметки не меняются.
        self.send_report()
        self.assertEqual(Submission.objects.filter(task=self.report).count(), 1)
        locked = self.client.post(reverse("step_toggle", args=[self.step.id]), headers={"X-Requested-With": "fetch"})
        self.assertEqual(locked.status_code, 409)

        self.login(self.mentor)
        review = reverse("mentor_week", args=[self.student.pk, "week-a"])
        self.assertIn("Готово", self.client.get(review).content.decode())
        self.client.post(review, {"action": "return", "mentor_comment": ""})
        progress.refresh_from_db()
        self.assertEqual(progress.status, "submitted")
        self.client.post(review, {"action": "return", "mentor_comment": "Нет файла с рамками"})
        progress.refresh_from_db()
        self.assertEqual((progress.status, progress.reviewed_by), ("returned", self.mentor))

        self.login(self.student)
        self.assertIn("Нет файла с рамками", self.client.get(reverse("week", args=["week-a"])).content.decode())
        self.send_report()
        self.assertEqual(Submission.objects.filter(task=self.report).count(), 2)
        self.client.post(reverse("week_update", args=["week-a"]), {"action": "submit"})
        self.login(self.mentor)
        self.client.post(review, {"action": "accept", "mentor_comment": "Принято"})
        progress.refresh_from_db()
        self.assertEqual(progress.status, "accepted")
        summary = services.student_summary(self.student, services.Outline())
        self.assertEqual((summary["accepted"], summary["total"]), (1, 2))

    def test_student_can_recall_submitted_week(self):
        self.login(self.student)
        self.send_report()
        self.client.post(reverse("week_update", args=["week-a"]), {"action": "submit"})
        self.client.post(reverse("week_update", args=["week-a"]), {"action": "recall"})
        self.assertEqual(WeekProgress.objects.get(student=self.student, week=self.week_a).status, "in_progress")

    def test_mentor_has_no_progress_of_their_own(self):
        self.login(self.mentor)
        self.assertEqual(self.answer_quiz().status_code, 403)
        self.assertEqual(self.client.post(reverse("step_toggle", args=[self.step.id])).status_code, 403)


class FileTests(SiteCase):
    def test_upload_rules_and_download_rights(self):
        self.login(self.student)
        self.send_report(file=SimpleUploadedFile("tool.exe", b"MZ"))
        self.assertFalse(Submission.objects.filter(task=self.report).exists())
        self.send_report(file=SimpleUploadedFile("pilot.xml", b"<annotations/>"))
        submission = Submission.objects.get(task=self.report)
        self.assertEqual(submission.file_name, "pilot.xml")
        self.assertNotIn("pilot", submission.file.name)
        url = reverse("submission_file", args=[submission.id])
        self.assertEqual(b"".join(self.client.get(url).streaming_content), b"<annotations/>")
        # Новый ответ без нового файла сохраняет прежний файл.
        self.send_report(keep_file="1")
        self.assertEqual(Submission.objects.filter(task=self.report).first().file_name, "pilot.xml")
        for user, status in ((self.mentor, 200), (self.admin, 200), (self.stranger, 403), (self.other_mentor, 403)):
            self.login(user)
            response = self.client.get(url)
            self.assertEqual(response.status_code, status, user.username)
            if status == 200:
                response.close()


class AccountTests(SiteCase):
    def test_mentor_creates_student_with_temporary_password(self):
        self.login(self.mentor)
        response = self.client.post(reverse("students"), {"username": "novichok", "first_name": "Анна", "last_name": "Н"})
        created = response.context["created"]
        student = User.objects.get(username="novichok")
        self.assertEqual((student.mentor, student.role, student.must_change_password), (self.mentor, "student", True))
        self.assertTrue(student.check_password(created["password"]))
        self.assertIn(created["password"], response.content.decode())

        self.client.logout()
        self.assertTrue(self.client.login(username="novichok", password=created["password"]))
        self.assertRedirects(self.client.get(reverse("plan")), reverse("password_change"))
        new_password = "sovsem-novy-parol-77"
        self.client.post(reverse("password_change"), {"old_password": created["password"], "new_password1": new_password,
                                                      "new_password2": new_password})
        student.refresh_from_db()
        self.assertFalse(student.must_change_password)
        self.assertEqual(self.client.get(reverse("plan")).status_code, 200)

    def test_mentor_cannot_touch_foreign_student(self):
        self.login(self.mentor)
        self.assertEqual(self.client.post(reverse("student_reset_password", args=[self.stranger.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse("student_toggle_active", args=[self.stranger.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse("student_reset_password", args=[self.other_mentor.pk])).status_code, 403)

    def test_reset_and_deactivate_own_student(self):
        self.login(self.mentor)
        response = self.client.post(reverse("student_reset_password", args=[self.student.pk]))
        self.student.refresh_from_db()
        self.assertTrue(self.student.check_password(response.context["created"]["password"]))
        self.assertTrue(self.student.must_change_password)
        self.client.post(reverse("student_toggle_active", args=[self.student.pk]))
        self.student.refresh_from_db()
        self.assertFalse(self.student.is_active)


class TransferTests(SiteCase):
    def test_export_keeps_answers_out_of_course_file(self):
        course, keys = export_course()
        self.assertNotIn(SECRET_ANSWER, json.dumps(course, ensure_ascii=False))
        self.assertEqual(keys["week-a/quiz"]["word"]["answer"], SECRET_ANSWER)
        self.assertEqual([m["slug"] for m in course["modules"]], ["first", "second"])

    def test_round_trip_and_safe_reimport(self):
        course, keys = export_course()
        StepCheck.objects.create(student=self.student, step=self.step)
        Submission.objects.create(student=self.student, task=self.report, text="Работа")
        # Повторная загрузка без ключей ничего не теряет: ни ответы, ни отметки, ни работы.
        course["modules"][0]["weeks"][0]["title"] = "Неделя А, новая редакция"
        course["modules"][0]["weeks"][0]["steps"].append("Второй шаг")
        report = import_course(course)
        self.assertEqual(Week.objects.get(slug="week-a").title, "Неделя А, новая редакция")
        self.assertEqual(TaskField.objects.get(task=self.quiz, key="word").answer, SECRET_ANSWER)
        self.assertEqual(Week.objects.get(slug="week-a").steps.count(), 2)
        self.assertTrue(StepCheck.objects.filter(student=self.student, step=self.step).exists())
        self.assertTrue(Submission.objects.filter(task=self.report).exists())
        self.assertEqual(report["not_in_file"], [])
        # С ключами ответы обновляются.
        keys["week-a/quiz"]["count"]["answer"] = "50"
        import_course(course, keys=keys)
        self.assertEqual(TaskField.objects.get(task=self.quiz, key="count").answer, "50")

    def test_import_into_empty_database(self):
        course, keys = export_course()
        Week.objects.all().delete()
        Module.objects.all().delete()
        Reference.objects.all().delete()
        report = import_course(course, keys=keys)
        self.assertEqual((report["modules"], report["weeks"], report["tasks"]), (2, 3, 2))
        week = Week.objects.get(slug="week-a")
        self.assertEqual((week.hours, week.reference.slug, week.module.slug), (12, "formats", "first"))
        self.assertEqual(TaskField.objects.get(task__week=week, key="word").answer, SECRET_ANSWER)
        self.assertFalse(Week.objects.get(slug="draft-week").is_published)


class AdminTests(SiteCase):
    def test_content_pages_open_for_admin(self):
        self.login(self.admin)
        pages = ["/admin/", "/admin/course/module/", "/admin/course/module/add/", "/admin/course/week/add/",
                 f"/admin/course/week/{self.week_a.pk}/change/", f"/admin/course/task/{self.quiz.pk}/change/",
                 "/admin/course/task/add/", f"/admin/course/reference/{self.reference.pk}/change/",
                 "/admin/course/material/add/", "/admin/accounts/user/add/", "/admin/course/submission/", "/admin/course/weekprogress/"]
        for url in pages:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_mentor_cannot_delete_what_holds_student_work(self):
        self.assertFalse(self.mentor.has_perm("course.delete_week"))
        self.assertFalse(self.mentor.has_perm("course.delete_task"))
        self.assertFalse(self.mentor.has_perm("course.delete_module"))
        self.assertTrue(self.mentor.has_perm("course.delete_step"))
        self.login(self.mentor)
        self.assertEqual(self.client.get(f"/admin/course/week/{self.week_a.pk}/delete/").status_code, 403)
        self.assertEqual(self.client.get(f"/admin/course/week/{self.week_a.pk}/change/").status_code, 200)

    def test_new_week_added_in_admin_appears_in_plan(self):
        self.login(self.admin)
        module = Module.objects.get(slug="second")
        response = self.client.post("/admin/course/week/add/", {
            "module": module.pk, "order": 30, "title": "Новая тема", "slug": "new-topic", "lead": "Что получится", "hours": 8,
            "is_published": "on", "due": "Сдать отчёт", "self_check": "Проверить себя",
            "need": "", "theory_title": "", "theory_url": "", "theory_text": "", "commands": "", "note": "", "extra": "", "hint": "",
            "steps-TOTAL_FORMS": 1, "steps-INITIAL_FORMS": 0, "steps-0-order": 10, "steps-0-text": "Единственный шаг",
            "tasks-TOTAL_FORMS": 1, "tasks-INITIAL_FORMS": 0, "tasks-0-order": 10, "tasks-0-title": "Отчёт", "tasks-0-slug": "report",
            "tasks-0-kind": "report", "tasks-0-required": "on", "tasks-0-allow_file": "on", "tasks-0-feedback": "items", "tasks-0-description": "",
            "links-TOTAL_FORMS": 0, "links-INITIAL_FORMS": 0,
        })
        self.assertEqual(response.status_code, 302, response.content.decode()[:2000] if response.status_code != 302 else "")
        outline = services.Outline()
        self.assertEqual(outline.by_slug["new-topic"].number, 3)
        self.login(self.student)
        page = self.client.get(reverse("week", args=["new-topic"])).content.decode()
        self.assertIn("Единственный шаг", page)
        self.assertIn("Новая тема", self.client.get(reverse("plan")).content.decode())


class AnswerLayoutTests(SiteCase):
    def test_long_questions_go_as_a_list(self):
        self.assertEqual(views.answer_layout(["Сколько строк данных в train.csv?", "Всего car", "Всего bus", "Всего truck"]), ("list", 0))
        self.assertEqual(views.answer_layout(["Очень длинный вопрос, который не помещается над полем"] * 6), ("list", 0))

    def test_repeating_short_labels_form_rows(self):
        labels = [f"s0{frame}.png · {name}" for frame in range(1, 5) for name in ("car", "bus", "truck")]
        self.assertEqual(views.answer_layout(labels), ("tiles", 3))

    def test_short_labels_without_pattern_fill_the_width(self):
        self.assertEqual(views.answer_layout([f"Q{number}" for number in range(11, 21)]), ("tiles", 0))

    def test_week_page_uses_the_chosen_layout(self):
        self.login(self.student)
        page = self.client.get(reverse("week", args=["week-a"])).content.decode()
        self.assertIn('class="answers list', page)
        self.assertIn('class="tabs"', page)
