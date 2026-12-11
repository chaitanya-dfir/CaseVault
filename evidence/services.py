import hashlib

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import CustodyEvent, EvidenceItem, HashVerification

CHUNK = 1024 * 1024


def sha256_of_fieldfile(f):
    h = hashlib.sha256()
    f.open("rb")
    try:
        for chunk in iter(lambda: f.read(CHUNK), b""):
            h.update(chunk)
    finally:
        f.close()
    return h.hexdigest()


def sha256_of_upload(upload):
    h = hashlib.sha256()
    for chunk in upload.chunks(CHUNK):
        h.update(chunk)
    upload.seek(0)
    return h.hexdigest()


@transaction.atomic
def ingest_evidence(*, case, user, upload, cleaned):
    """Hash at ingestion, store privately, and open custody with a RECEIPT event atomically."""
    digest = sha256_of_upload(upload)
    item = EvidenceItem(
        case=case, added_by=user, file=upload, original_filename=upload.name[:255],
        size_bytes=upload.size, sha256=digest, **cleaned,
    )
    item.save()
    CustodyEvent.objects.create(
        evidence=item, event_type=CustodyEvent.EventType.RECEIPT, actor=user,
        custodian=user.get_username(), reason="Ingested; SHA-256 recorded",
        event_time=timezone.now(),
    )
    return item


def verify_integrity(item, user):
    """Re-hash the stored file and record the result (append-only). Never raises on a missing file."""
    try:
        computed = sha256_of_fieldfile(item.file)
    except (OSError, ValueError):
        computed = ""
    matched = computed == item.sha256
    return HashVerification.objects.create(
        evidence=item, actor=user, expected_sha256=item.sha256,
        computed_sha256=computed, matched=matched,
    )


def validate_parent(case, kind, parent):
    if kind == EvidenceItem.Kind.ORIGINAL and parent:
        raise ValidationError("Original evidence cannot have a parent.")
    if kind != EvidenceItem.Kind.ORIGINAL and not parent:
        raise ValidationError("Working copies and derived artifacts must link to a source item.")
    if parent and parent.case_id != case.pk:
        raise ValidationError("Source item must belong to the same case.")
