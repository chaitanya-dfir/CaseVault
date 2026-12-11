from django.conf import settings
from django.db import models

from audit.models import AppendOnlyModel
from cases.models import Case
from evidence.models import EvidenceItem


class Finding(AppendOnlyModel):
    """Immutable finding. Revisions are new rows that `supersede` an earlier one."""

    class Kind(models.TextChoices):
        FACT = "FACT", "Fact"
        OBSERVATION = "OBSERVATION", "Observation"
        INTERPRETATION = "INTERPRETATION", "Interpretation / hypothesis"

    case = models.ForeignKey(Case, on_delete=models.PROTECT, related_name="findings")
    kind = models.CharField(max_length=14, choices=Kind.choices)
    title = models.CharField(max_length=255)
    text = models.TextField()
    evidence = models.ManyToManyField(EvidenceItem, related_name="findings")
    supersedes = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT,
                                   related_name="revisions")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"{self.get_kind_display()}: {self.title}"


class ReportVersion(AppendOnlyModel):
    """Immutable snapshot of a report; includes finding text and evidence hashes at that time."""

    class Review(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"

    case = models.ForeignKey(Case, on_delete=models.PROTECT, related_name="report_versions")
    version = models.PositiveIntegerField()
    title = models.CharField(max_length=255)
    limitations = models.TextField(blank=True)
    snapshot = models.JSONField()
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-version"]
        constraints = [models.UniqueConstraint(fields=["case", "version"], name="uniq_report_version")]


class ReviewDecision(AppendOnlyModel):
    report = models.ForeignKey(ReportVersion, on_delete=models.PROTECT, related_name="decisions")
    decision = models.CharField(max_length=10, choices=ReportVersion.Review.choices)
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    comment = models.CharField(max_length=1000, blank=True)
    decided_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["decided_at", "id"]
