from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("plan/", views.plan, name="plan"),
    path("week/<slug:slug>/", views.week, name="week"),
    path("week/<slug:slug>/update/", views.week_update, name="week_update"),
    path("step/<int:pk>/toggle/", views.step_toggle, name="step_toggle"),
    path("task/<int:pk>/submit/", views.task_submit, name="task_submit"),
    path("submission/<int:pk>/file/", views.submission_file, name="submission_file"),
    path("reference/", views.reference_list, name="reference_list"),
    path("reference/<slug:slug>/", views.reference, name="reference"),
    path("materials/", views.materials, name="materials"),
    path("materials/<int:pk>/download/", views.material_download, name="material_download"),
    path("trainers/", views.trainers, name="trainers"),
    path("mentor/", views.mentor_dashboard, name="mentor_dashboard"),
    path("mentor/student/<int:pk>/", views.mentor_student, name="mentor_student"),
    path("mentor/student/<int:pk>/week/<slug:slug>/", views.mentor_week, name="mentor_week"),
]
