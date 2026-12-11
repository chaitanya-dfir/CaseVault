from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from audit.models import record
from cases.models import Case

from .forms import CustodyEventForm, EvidenceForm
from .models import CustodyEvent, EvidenceItem
from .services import ingest_evidence, verify_integrity


def _case(request, case_pk):
    # Out-of-scope cases look nonexistent (404).
    return get_object_or_404(Case.objects.visible_to(request.user), pk=case_pk)


def _item(request, case_pk, pk):
    case = _case(request, case_pk)
    return case, get_object_or_404(EvidenceItem, pk=pk, case=case)


def _require_edit(request, case, action, item=None):
    if not case.can_edit(request.user):
        record(request, action, "denied", case=case, detail=f"evidence={item.pk}" if item else "")
        raise PermissionDenied


@login_required
@require_http_methods(["GET", "POST"])
def evidence_create(request, case_pk):
    case = _case(request, case_pk)
    _require_edit(request, case, "evidence.ingest")
    form = EvidenceForm(request.POST or None, request.FILES or None, case=case)
    if request.method == "POST" and form.is_valid():
        try:
            item = ingest_evidence(case=case, user=request.user, upload=form.cleaned_data["upload"],
                                   cleaned=form.cleaned_model_fields())
        except Exception:
            record(request, "evidence.ingest", "failure", case=case)
            messages.error(request, "Ingestion failed; nothing was recorded.")
            return render(request, "evidence/evidence_form.html", {"form": form, "case": case}, status=500)
        record(request, "evidence.ingest", case=case, detail=f"evidence={item.pk} sha256={item.sha256}")
        messages.success(request, "Evidence ingested and hashed.")
        return redirect("evidence_detail", case_pk=case.pk, pk=item.pk)
    return render(request, "evidence/evidence_form.html", {"form": form, "case": case})


@login_required
def evidence_detail(request, case_pk, pk):
    case, item = _item(request, case_pk, pk)
    record(request, "evidence.view", case=case, detail=f"evidence={item.pk}")
    return render(request, "evidence/evidence_detail.html", {
        "case": case, "item": item, "can_edit": case.can_edit(request.user),
        "events": item.custody_events.select_related("actor", "corrects"),
        "verifications": item.verifications.select_related("actor")[:20],
        "derivatives": item.derivatives.all(),
    })


@login_required
@require_POST
def evidence_verify(request, case_pk, pk):
    case, item = _item(request, case_pk, pk)
    _require_edit(request, case, "evidence.verify", item)
    v = verify_integrity(item, request.user)
    record(request, "evidence.verify", "success" if v.matched else "failure", case=case,
           detail=f"evidence={item.pk} matched={v.matched}")
    (messages.success if v.matched else messages.error)(
        request, "Hash verified." if v.matched else "HASH MISMATCH or file unreadable. Recorded.")
    return redirect("evidence_detail", case_pk=case.pk, pk=item.pk)


@login_required
def evidence_download(request, case_pk, pk):
    case, item = _item(request, case_pk, pk)
    v = verify_integrity(item, request.user)  # integrity check at the transfer boundary
    if not v.matched:
        record(request, "evidence.download", "failure", case=case,
               detail=f"evidence={item.pk} integrity check failed")
        return render(request, "evidence/integrity_failed.html", {"case": case, "item": item}, status=409)
    CustodyEvent.objects.create(
        evidence=item, event_type=CustodyEvent.EventType.ACCESS, actor=request.user,
        custodian=request.user.get_username(), reason="Downloaded", event_time=timezone.now())
    record(request, "evidence.download", case=case, detail=f"evidence={item.pk} sha256={item.sha256}")
    try:
        fh = item.file.open("rb")
    except OSError:
        raise Http404
    resp = FileResponse(fh, as_attachment=True, filename=item.original_filename,
                        content_type="application/octet-stream")
    resp["X-Content-SHA256"] = item.sha256
    resp["Cache-Control"] = "private, no-store"
    return resp


@login_required
@require_http_methods(["GET", "POST"])
def custody_add(request, case_pk, pk, correct_id=None):
    case, item = _item(request, case_pk, pk)
    _require_edit(request, case, "custody.add", item)
    target = get_object_or_404(CustodyEvent, pk=correct_id, evidence=item) if correct_id else None
    form = CustodyEventForm(request.POST or None, allow_correction=bool(target),
                            initial={"event_type": "CORRECTION"} if target else None)
    if request.method == "POST" and form.is_valid():
        ev = form.save(commit=False)
        if target:
            ev.event_type = CustodyEvent.EventType.CORRECTION
            ev.corrects = target
        elif ev.event_type == CustodyEvent.EventType.CORRECTION:
            form.add_error("event_type", "Use the correct action on an existing event.")
            return render(request, "evidence/custody_form.html", {"form": form, "case": case, "item": item, "target": target})
        ev.evidence, ev.actor = item, request.user
        ev.save()
        record(request, "custody.correct" if target else "custody.add", case=case,
               detail=f"evidence={item.pk} event={ev.pk} type={ev.event_type}")
        messages.success(request, "Custody event recorded.")
        return redirect("evidence_detail", case_pk=case.pk, pk=item.pk)
    return render(request, "evidence/custody_form.html", {"form": form, "case": case, "item": item, "target": target})
