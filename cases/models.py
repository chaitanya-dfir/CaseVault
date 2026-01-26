from django.db import models
from django.contrib.auth import get_user_model
# Create your models here.

User = get_user_model()

# Case Modal
class Case(models.Model):
    case_title = models.CharField(max_length=255)
    case_number = models.CharField(max_length=50, unique=True)
    description = models.TextField(blank=True)
    created_by = models.ForeignKey(User, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.case_number} -- {self.case_title}"