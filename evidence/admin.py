from django.contrib import admin

from .models import CustodyEvent, EvidenceItem, HashVerification


class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(EvidenceItem)
class EvidenceItemAdmin(ReadOnlyAdmin):
    list_display = ("evidence_number", "name", "case", "kind", "evidence_type", "sha256", "added_by", "added_at")
    list_filter = ("kind", "evidence_type")
    search_fields = ("evidence_number", "name", "sha256", "case__case_number")


@admin.register(CustodyEvent)
class CustodyEventAdmin(ReadOnlyAdmin):
    list_display = ("evidence", "event_type", "actor", "event_time", "recorded_at")


@admin.register(HashVerification)
class HashVerificationAdmin(ReadOnlyAdmin):
    list_display = ("evidence", "verified_at", "actor", "matched")
