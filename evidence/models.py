import uuid

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.db import models

from audit.models import AppendOnlyModel
from cases.models import Case

def get_evidence_storage():
    # Callable so the (environment-specific) location is not frozen into migrations.
    return FileSystemStorage(location=str(settings.EVIDENCE_ROOT), base_url=None)


def evidence_upload_path(instance, filename):
    # Storage path is server-generated; the user-supplied filename never touches it.
    return f"{instance.case_id}/{uuid.uuid4().hex}"


class EvidenceItem(models.Model):
    class Kind(models.TextChoices):
        ORIGINAL = "ORIGINAL", "Original evidence"
        WORKING_COPY = "WORKING_COPY", "Working copy"
        DERIVED = "DERIVED", "Derived artifact"

    class EvidenceType(models.TextChoices):
        DISK = "DISK", "Disk"
        MEMORY = "MEMORY", "Memory"
        MOBILE = "MOBILE", "Mobile"
        LOGS = "LOGS", "Logs"
        CLOUD = "CLOUD", "Cloud"
        OTHER = "OTHER", "Other"

    # PROTECT: evidence is never silently removed with its case.
    case = models.ForeignKey(Case, on_delete=models.PROTECT, related_name="evidence_items")
    evidence_number = models.CharField(max_length=64)
    name = models.CharField(max_length=255)
    evidence_type = models.CharField(max_length=10, choices=EvidenceType.choices)
    kind = models.CharField(max_length=14, choices=Kind.choices, default=Kind.ORIGINAL)
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT,
                               related_name="derivatives")
    source_description = models.CharField(max_length=500, blank=True)
    identifier = models.CharField(max_length=255, blank=True)  # serial / IMEI / hostname
    acquired_at = models.DateTimeField(null=True, blank=True)  # stored UTC
    acquired_utc_offset = models.CharField(max_length=6, blank=True)  # original offset, e.g. +05:30
    tool_name = models.CharField(max_length=100, blank=True)
    tool_version = models.CharField(max_length=50, blank=True)
    notes = models.TextField(blank=True)

    file = models.FileField(storage=get_evidence_storage, upload_to=evidence_upload_path, max_length=255)
    original_filename = models.CharField(max_length=255)  # display only
    size_bytes = models.BigIntegerField()
    sha256 = models.CharField(max_length=64)  # computed server-side at ingestion

    added_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-added_at"]
        constraints = [models.UniqueConstraint(fields=["case", "evidence_number"],
                                               name="uniq_evidence_number_per_case")]

    def __str__(self):
        return f"{self.case.case_number}/{self.evidence_number}"


class CustodyEvent(AppendOnlyModel):
    """Append-only custody record. Corrections are new events linked via `corrects`."""

    class EventType(models.TextChoices):
        RECEIPT = "RECEIPT", "Receipt"
        TRANSFER = "TRANSFER", "Transfer"
        ACCESS = "ACCESS", "Access"
        SEALING = "SEALING", "Sealing"
        RELEASE = "RELEASE", "Release"
        CORRECTION = "CORRECTION", "Correction"

    evidence = models.ForeignKey(EvidenceItem, on_delete=models.PROTECT, related_name="custody_events")
    event_type = models.CharField(max_length=12, choices=EventType.choices)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    custodian = models.CharField(max_length=150, blank=True)
    location = models.CharField(max_length=200, blank=True)
    reason = models.CharField(max_length=500, blank=True)
    event_time = models.DateTimeField()  # when it happened (UTC)
    recorded_at = models.DateTimeField(auto_now_add=True)  # when it was recorded (UTC)
    corrects = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT,
                                 related_name="corrections")

    class Meta:
        ordering = ["event_time", "id"]

    def __str__(self):
        return f"{self.evidence} {self.event_type} {self.event_time:%Y-%m-%dT%H:%M:%SZ}"


class HashVerification(AppendOnlyModel):
    evidence = models.ForeignKey(EvidenceItem, on_delete=models.PROTECT, related_name="verifications")
    verified_at = models.DateTimeField(auto_now_add=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    expected_sha256 = models.CharField(max_length=64)
    computed_sha256 = models.CharField(max_length=64, blank=True)  # blank if file unreadable
    matched = models.BooleanField()

    class Meta:
        ordering = ["-verified_at", "-id"]
