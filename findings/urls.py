from django.urls import path

from . import views

urlpatterns = [
    path("<int:case_pk>/findings/", views.findings_list, name="findings_list"),
    path("<int:case_pk>/findings/new/", views.finding_save, name="finding_create"),
    path("<int:case_pk>/findings/<int:supersedes_id>/revise/", views.finding_save, name="finding_revise"),
    path("<int:case_pk>/reports/new/", views.report_create, name="report_create"),
    path("<int:case_pk>/reports/<int:pk>/", views.report_detail, name="report_detail"),
]
