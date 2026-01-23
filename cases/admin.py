from django.contrib import admin

from .models import Case


# Register your models here.

@admin.register(Case)

class CaseAdmin(admin.ModelAdmin):
    list_display = ('case_number', 'case_title','created_by','created_at')
    search_fields = ('case_number', 'case_title')