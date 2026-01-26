from django.db import models
from django.contrib.auth import get_user_model
from cases.models import Case

# Create your models here.

User = get_user_model()

class EvidenceItem(models.Model):
    class EvidenceType(models.TextChoices):
        DISK = "DISK", "Disk"
        MEMORY = "MEMORY", "Memory"
        MOBILE = "MOBILE", "Mobile"
        LOGS = "LOGS", "Logs"
        CLOUD = "CLOUD", "Cloud"
        OTHER = "OTHER", "Other"

    case = models.ForeignKey(Case, on_delete=models.CASCADE, related_name='evidence_items')
    evidence_name = models.TextField()
    evidence_type = models.CharField(choices=EvidenceType.choices, max_length=10)
    evidence_identifier = models.TextField(max_length=255, blank=True)  # serial/IMEI/hostname/etc.
    evidence_notes = models.TextField(blank=True)

    sha256 = models.CharField(max_length=64, blank=True)
    hash_verified = models.BooleanField(default=False)

    added_by = models.ForeignKey(User, on_delete=models.PROTECT)
    added_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.case.case_number} -- {self.evidence_name}"

