from django.urls import path
from .views import evidence_create

urlpatterns = [
    path("cases/<int:case_id>/evidence/new/", evidence_create, name="evidence_create"),
]