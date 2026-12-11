from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import FileResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_POST

from audit.models import record
from cases.models import Case

from .services import IntegrityError, build_case_bundle


@login_required
@require_POST
def case_export(request, case_pk):
    case = get_object_or_404(Case.objects.visible_to(request.user), pk=case_pk)
    if not case.can_edit(request.user):
        record(request, "case.export", "denied", case=case)
        raise PermissionDenied
    try:
        bundle, manifest = build_case_bundle(case, request.user)
    except IntegrityError as e:
        record(request, "case.export", "failure", case=case, detail=f"integrity: {e.item}")
        return render(request, "exports/failed.html", {"case": case, "item": e.item}, status=409)
    record(request, "case.export", case=case, detail=f"items={len(manifest['evidence'])}")
    resp = FileResponse(bundle, as_attachment=True, filename=f"case-{case.pk}-export.zip",
                        content_type="application/zip")
    resp["Cache-Control"] = "private, no-store"
    return resp
