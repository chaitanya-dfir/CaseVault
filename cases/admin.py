from django.contrib import admin

from .models import Case


@admin.register(Case)
class CaseAdmin(admin.ModelAdmin):
    list_display = ("case_number", "title", "status", "priority", "created_by", "created_at")
    list_filter = ("status", "priority")
    search_fields = ("case_number", "title")
    filter_horizontal = ("members",)

    def has_delete_permission(self, request, obj=None):
        return False  # cases are never hard-deleted; use status transitions
