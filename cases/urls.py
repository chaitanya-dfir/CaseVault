from django.urls import path
from .views import case_list, create_case

urlpatterns = [
    path('', case_list, name='case_list'),
    path('new/',create_case, name='create_case'),
]
