from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "Практикум: управление курсом"
admin.site.site_title = "Практикум"
admin.site.index_title = "Содержание курса и пользователи"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("accounts.urls")),
    path("", include("course.urls")),
]
