from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from audit.models import record
from cases.models import Case

from .forms import FindingForm, ReportForm, ReviewForm
from .models import Finding, ReportVersion, ReviewDecision
from .services import create_report_version, current_findings, current_review_status


def _case(request, pk):
    return get_object_or_404(Case.objects.visible_to(request.user), pk=pk)


def _edit(request, case, action):
    if not case.can_edit(request.user):
        record(request, action, "denied", case=case)
        raise PermissionDenied


@login_required
def findings_list(request, case_pk):
    case = _case(request, case_pk)
    return render(request, "findings/list.html", {
        "case": case, "findings": current_findings(case), "can_edit": case.can_edit(request.user),
        "reports": [(r, current_review_status(r)) for r in case.report_versions.all()]})


@login_required
@require_http_methods(["GET", "POST"])
def finding_save(request, case_pk, supersedes_id=None):
    case = _case(request, case_pk)
    _edit(request, case, "finding.save")
    old = get_object_or_404(Finding, pk=supersedes_id, case=case) if supersedes_id else None
    form = FindingForm(request.POST or None, case=case,
                       initial={"kind": old.kind, "title": old.title, "text": old.text,
                                "evidence": old.evidence.all()} if old else None)
    if request.method == "POST" and form.is_valid():
        f = form.save(commit=False)
        f.case, f.created_by, f.supersedes = case, request.user, old
        f.save()
        form.save_m2m()
        record(request, "finding.revise" if old else "finding.create", case=case, detail=f"finding={f.pk}")
        return redirect("findings_list", case_pk=case.pk)
    return render(request, "findings/form.html", {"form": form, "case": case, "old": old})


@login_required
@require_http_methods(["GET", "POST"])
def report_create(request, case_pk):
    case = _case(request, case_pk)
    _edit(request, case, "report.create")
    form = ReportForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        r = create_report_version(case, request.user, **form.cleaned_data)
        record(request, "report.create", case=case, detail=f"report={r.pk} v{r.version}")
        return redirect("report_detail", case_pk=case.pk, pk=r.pk)
    return render(request, "findings/report_form.html", {"form": form, "case": case})


@login_required
@require_http_methods(["GET", "POST"])
def report_detail(request, case_pk, pk):
    case = _case(request, case_pk)
    report = get_object_or_404(ReportVersion, pk=pk, case=case)
    form = ReviewForm(request.POST or None)
    if request.method == "POST":
        _edit(request, case, "report.review")
        # Separation of duties: the author of a version cannot approve their own report.
        if report.created_by_id == request.user.pk:
            record(request, "report.review", "denied", case=case, detail=f"report={report.pk} self-review")
            raise PermissionDenied
        if form.is_valid():
            ReviewDecision.objects.create(report=report, reviewer=request.user, **form.cleaned_data)
            record(request, "report.review", case=case,
                   detail=f"report={report.pk} {form.cleaned_data['decision']}")
            messages.success(request, "Review recorded.")
            return redirect("report_detail", case_pk=case.pk, pk=report.pk)
    return render(request, "findings/report_detail.html", {
        "case": case, "report": report, "status": current_review_status(report),
        "decisions": report.decisions.select_related("reviewer"), "form": form,
        "can_edit": case.can_edit(request.user)})
