import hashlib
import json

from django.conf import settings
from django.db import models, transaction
from django.utils import timezone


class AppendOnlyError(Exception):
    pass


class AppendOnlyQuerySet(models.QuerySet):
    def update(self, *a, **k):
        raise AppendOnlyError("Records are append-only.")

    def delete(self):
        raise AppendOnlyError("Records are append-only.")


class AppendOnlyModel(models.Model):
    """Base for records that must never be edited or deleted through the application."""

    objects = AppendOnlyQuerySet.as_manager()

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise AppendOnlyError("Records are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise AppendOnlyError("Records are append-only.")


class AuditEventQuerySet(models.QuerySet):
    def update(self, *a, **k):
        raise AppendOnlyError("Audit events are append-only.")

    def delete(self):
        raise AppendOnlyError("Audit events are append-only.")


class AuditEvent(models.Model):
    """Append-only record of who did what, when (UTC), and with what outcome.

    Application-level protection only: a DB admin can still alter rows. Tamper-evident
    hashing and independent retention are Phase 3 work.
    """

    timestamp = models.DateTimeField(default=timezone.now, db_index=True)  # UTC (USE_TZ)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                              on_delete=models.PROTECT, related_name="+")
    actor_username = models.CharField(max_length=150, blank=True)
    action = models.CharField(max_length=64, db_index=True)
    outcome = models.CharField(max_length=16)  # success | denied | failure
    case_id_ref = models.BigIntegerField(null=True, blank=True, db_index=True)
    detail = models.CharField(max_length=500, blank=True)
    source_ip = models.GenericIPAddressField(null=True, blank=True)
    prev_hash = models.CharField(max_length=64, blank=True)
    entry_hash = models.CharField(max_length=64, blank=True)

    objects = AuditEventQuerySet.as_manager()

    class Meta:
        ordering = ["-timestamp", "-id"]

    def compute_hash(self):
        payload = json.dumps(
            [self.prev_hash, self.timestamp.astimezone(timezone.UTC).isoformat(), self.actor_id,
             self.actor_username, self.action, self.outcome, self.case_id_ref, self.detail,
             self.source_ip], separators=(",", ":"), sort_keys=True)
        return hashlib.sha256(payload.encode()).hexdigest()

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise AppendOnlyError("Audit events are append-only.")
        with transaction.atomic():
            last = AuditEvent.objects.select_for_update().order_by("-id").first()
            self.prev_hash = last.entry_hash if last else ""
            self.entry_hash = self.compute_hash()
            super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise AppendOnlyError("Audit events are append-only.")

    def __str__(self):
        return f"{self.timestamp:%Y-%m-%dT%H:%M:%SZ} {self.actor_username} {self.action} {self.outcome}"


def record(request, action, outcome="success", case=None, detail=""):
    """Write one audit event. Never put secrets or raw evidence in `detail`."""
    user = getattr(request, "user", None)
    authed = bool(user and user.is_authenticated)
    return AuditEvent.objects.create(
        actor=user if authed else None,
        actor_username=user.get_username() if authed else "",
        action=action,
        outcome=outcome,
        case_id_ref=getattr(case, "pk", None),
        detail=detail[:500],
        source_ip=request.META.get("REMOTE_ADDR") or None,
    )


def verify_chain():
    """Return (ok, first_bad_id). Detects edited, removed (gap in links) or reordered entries.

    Tamper-evidence only: truncating the newest rows is undetectable without an external anchor.
    """
    prev = ""
    for e in AuditEvent.objects.order_by("id").iterator():
        if e.prev_hash != prev or e.compute_hash() != e.entry_hash:
            return False, e.pk
        prev = e.entry_hash
    return True, None
