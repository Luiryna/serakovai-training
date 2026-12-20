from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views.decorators.http import require_POST

from .forms import LoginForm, StudentCreateForm, temporary_password
from .models import User


class LoginView(auth_views.LoginView):
    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True


class PasswordChangeView(auth_views.PasswordChangeView):
    template_name = "accounts/password_change.html"
    success_url = reverse_lazy("home")

    def form_valid(self, form):
        response = super().form_valid(form)
        user = self.request.user
        if user.must_change_password:
            user.must_change_password = False
            user.save(update_fields=["must_change_password"])
        messages.success(self.request, "Пароль изменён.")
        return response


def mentor_required(view):
    """Страница только для наставника или администратора."""

    @login_required
    def wrapped(request, *args, **kwargs):
        if not request.user.is_mentor:
            raise PermissionDenied
        return view(request, *args, **kwargs)

    wrapped.__name__ = view.__name__
    wrapped.__doc__ = view.__doc__
    return wrapped


@mentor_required
def students(request):
    """Список учеников наставника и форма для нового ученика."""
    form = StudentCreateForm(request.POST or None, actor=request.user)
    created = None
    if request.method == "POST" and form.is_valid():
        student = form.save()
        created = {"user": student, "password": form.password}
        form = StudentCreateForm(actor=request.user)
    return render(request, "accounts/students.html", {
        "form": form,
        "created": created,
        "students": request.user.students_in_scope().select_related("mentor"),
    })


def student_in_scope(request, pk):
    student = get_object_or_404(User, pk=pk)
    if not request.user.students_in_scope().filter(pk=student.pk).exists():
        raise PermissionDenied
    return student


@require_POST
@mentor_required
def student_reset_password(request, pk):
    """Выдать ученику новый временный пароль. Пароль показывается один раз."""
    student = student_in_scope(request, pk)
    password = temporary_password()
    student.set_password(password)
    student.must_change_password = True
    student.save()
    return render(request, "accounts/students.html", {
        "form": StudentCreateForm(actor=request.user),
        "created": {"user": student, "password": password, "reset": True},
        "students": request.user.students_in_scope().select_related("mentor"),
    })


@require_POST
@mentor_required
def student_toggle_active(request, pk):
    """Отключить или снова включить учётную запись ученика. Работы и прогресс сохраняются."""
    student = student_in_scope(request, pk)
    student.is_active = not student.is_active
    student.save(update_fields=["is_active"])
    messages.success(request, f"Учётная запись {student.username} {'включена' if student.is_active else 'отключена'}.")
    return redirect("students")
