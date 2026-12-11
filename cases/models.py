from django.conf import settings
from django.db import models
from django.db.models import Q


class CaseQuerySet(models.QuerySet):
    def visible_to(self, user):
        """Deny by default: admins see all; others only cases they own or are assigned to."""
        if not user.is_authenticated or not user.is_active:
            return self.none()
        if user.is_case_admin:
            return self
        return self.filter(Q(created_by=user) | Q(members=user)).distinct()


class Case(models.Model):
    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        IN_PROGRESS = "IN_PROGRESS", "In progress"
        REVIEW = "REVIEW", "In review"
        CLOSED = "CLOSED", "Closed"

    class Priority(models.TextChoices):
        LOW = "LOW", "Low"
        MEDIUM = "MEDIUM", "Medium"
        HIGH = "HIGH", "High"
        CRITICAL = "CRITICAL", "Critical"

    case_number = models.CharField(max_length=50, unique=True)
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    priority = models.CharField(max_length=10, choices=Priority.choices, default=Priority.MEDIUM)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                   related_name="created_cases")
    members = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True,
                                     related_name="assigned_cases")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = CaseQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.case_number} -- {self.title}"

    ALLOWED_TRANSITIONS = {
        "OPEN": {"IN_PROGRESS"},
        "IN_PROGRESS": {"OPEN", "REVIEW"},
        "REVIEW": {"IN_PROGRESS", "CLOSED"},
        "CLOSED": {"IN_PROGRESS"},  # reopening is administrator-only (see can_transition)
    }

    def can_transition(self, user, new_status):
        if new_status == self.status:
            return True
        if new_status not in self.ALLOWED_TRANSITIONS.get(self.status, set()):
            return False
        return not (self.status == "CLOSED" and not user.is_case_admin)

    def can_edit(self, user):
        if not user.is_active or not user.can_create_cases:
            return False
        return (user.is_case_admin or self.created_by_id == user.pk
                or self.members.filter(pk=user.pk).exists())
