from django.urls import path

from . import views

urlpatterns = [
    path("<int:case_pk>/evidence/new/", views.evidence_create, name="evidence_create"),
    path("<int:case_pk>/evidence/<int:pk>/", views.evidence_detail, name="evidence_detail"),
    path("<int:case_pk>/evidence/<int:pk>/verify/", views.evidence_verify, name="evidence_verify"),
    path("<int:case_pk>/evidence/<int:pk>/download/", views.evidence_download, name="evidence_download"),
    path("<int:case_pk>/evidence/<int:pk>/custody/new/", views.custody_add, name="custody_add"),
    path("<int:case_pk>/evidence/<int:pk>/custody/<int:correct_id>/correct/", views.custody_add,
         name="custody_correct"),
]
