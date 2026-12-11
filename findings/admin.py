from django.contrib import admin

from evidence.admin import ReadOnlyAdmin

from .models import Finding, ReportVersion, ReviewDecision

for m in (Finding, ReportVersion, ReviewDecision):
    admin.site.register(m, ReadOnlyAdmin)
