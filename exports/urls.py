from django.urls import path

from . import views

urlpatterns = [path("<int:case_pk>/export/", views.case_export, name="case_export")]
