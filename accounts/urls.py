from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path("login/", views.LoginView.as_view(), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("password/", views.PasswordChangeView.as_view(), name="password_change"),
    path("mentor/students/", views.students, name="students"),
    path("mentor/students/<int:pk>/reset-password/", views.student_reset_password, name="student_reset_password"),
    path("mentor/students/<int:pk>/toggle-active/", views.student_toggle_active, name="student_toggle_active"),
]
