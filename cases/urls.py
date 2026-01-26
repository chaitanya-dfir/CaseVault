from django.urls import path
from .views import case_list, create_case, case_detail

urlpatterns = [
    path('', case_list, name='case_list'),
    path('new/',create_case, name='create_case'),
    path("<int:pk>/", case_detail, name="case_detail"),
]
