from django.db import IntegrityError, transaction

from .models import Finding, ReportVersion


def current_findings(case):
    """Latest revision of each finding chain."""
    superseded = set(case.findings.exclude(supersedes=None).values_list("supersedes_id", flat=True))
    return [f for f in case.findings.prefetch_related("evidence") if f.pk not in superseded]


def build_snapshot(case):
    return {"findings": [{
        "finding_id": f.pk, "kind": f.kind, "title": f.title, "text": f.text,
        "supersedes": f.supersedes_id, "created_by": f.created_by.get_username(),
        "created_at_utc": f.created_at.isoformat(),
        "evidence": [{"evidence_id": e.pk, "evidence_number": e.evidence_number, "sha256": e.sha256}
                     for e in f.evidence.all()],
    } for f in current_findings(case)]}


def create_report_version(case, user, title, limitations):
    for _ in range(3):  # retry if two writers race for the same version number
        last = case.report_versions.order_by("-version").first()
        try:
            with transaction.atomic():
                return ReportVersion.objects.create(
                    case=case, version=(last.version + 1) if last else 1, title=title,
                    limitations=limitations, snapshot=build_snapshot(case), created_by=user)
        except IntegrityError:
            continue
    raise RuntimeError("Could not allocate report version")


def current_review_status(report):
    d = report.decisions.order_by("-decided_at", "-id").first()
    return d.decision if d else ReportVersion.Review.DRAFT
