from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path
from django.views.generic import RedirectView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/login/", auth_views.LoginView.as_view(), name="login"),
    path("accounts/logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("cases/", include("cases.urls")),
    path("cases/", include("evidence.urls")),
    path("cases/", include("exports.urls")),
    path("cases/", include("findings.urls")),
    path("", RedirectView.as_view(pattern_name="case_list", permanent=False)),
]
