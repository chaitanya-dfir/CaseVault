from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from audit.models import record

from .forms import CaseForm
from .models import Case


@login_required
def case_list(request):
    cases = Case.objects.visible_to(request.user)
    record(request, "case.list")
    return render(request, "cases/case_list.html", {"cases": cases})


@login_required
@require_http_methods(["GET", "POST"])
def case_create(request):
    if not request.user.can_create_cases:
        record(request, "case.create", "denied")
        raise PermissionDenied
    form = CaseForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        case = form.save(commit=False)
        case.created_by = request.user
        case.save()
        form.save_m2m()
        record(request, "case.create", case=case, detail=case.case_number)
        messages.success(request, "Case created.")
        return redirect("case_detail", pk=case.pk)
    return render(request, "cases/case_form.html", {"form": form, "title": "New case"})


@login_required
def case_detail(request, pk):
    # 404 (not 403) for cases outside the user's scope, so existence is not disclosed.
    case = get_object_or_404(Case.objects.visible_to(request.user), pk=pk)
    record(request, "case.view", case=case)
    return render(request, "cases/case_detail.html",
                  {"case": case, "can_edit": case.can_edit(request.user)})


@login_required
@require_http_methods(["GET", "POST"])
def case_edit(request, pk):
    case = get_object_or_404(Case.objects.visible_to(request.user), pk=pk)
    if not case.can_edit(request.user):
        record(request, "case.edit", "denied", case=case)
        raise PermissionDenied
    form = CaseForm(request.POST or None, instance=case, user=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        record(request, "case.edit", case=case, detail="fields: " + ",".join(form.changed_data))
        messages.success(request, "Case updated.")
        return redirect("case_detail", pk=case.pk)
    return render(request, "cases/case_form.html", {"form": form, "title": f"Edit {case.case_number}"})
