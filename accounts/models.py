from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Custom user model (created before the first migration, per Phase 1)."""

    class Role(models.TextChoices):
        ADMINISTRATOR = "ADMIN", "Administrator"
        INVESTIGATOR = "INVESTIGATOR", "Investigator"
        VIEWER = "VIEWER", "Viewer"

    # Least privilege by default: new accounts are read-only.
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.VIEWER)

    @property
    def is_case_admin(self):
        return self.is_active and (self.is_superuser or self.role == self.Role.ADMINISTRATOR)

    @property
    def can_create_cases(self):
        return self.is_active and (self.is_case_admin or self.role == self.Role.INVESTIGATOR)
