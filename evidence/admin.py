from django.contrib import admin
from .models import EvidenceItem

# Register your models here.

class EvidenceItemAdmin(admin.ModelAdmin):
    list_display = ("evidence_name", "evidence_type", "case", "added_by", "added_at", "hash_verified")
    list_filter = ("evidence_type", "hash_verified")
    search_fields = ("evidence_name", "evidence_identifier", "sha256", "case__case_number")

