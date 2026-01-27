from django.shortcuts import render , redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from cases.models import Case
from .models import  EvidenceItem
# Create your views here.

@login_required
def evidence_create(request, case_id):

    case = get_object_or_404(Case,pk=case_id)

    if request.method == 'POST':
        evidence_name = request.POST['evidence_name']
        evidence_type = request.POST['evidence_type']
        evidence_identifier = request.POST['evidence_identifier']
        evidence_notes = request.POST['evidence_notes']
        sha256 = request.POST['sha256']

        if evidence_name and evidence_type:
            evidence = EvidenceItem.objects.create(
                case=case,
                evidence_name = evidence_name,
                evidence_type = evidence_type,
                evidence_identifier = evidence_identifier or "",
                sha256 = (sha256 or "").strip(),
                evidence_notes = evidence_notes or "",
                added_by = request.user,
            )
            return redirect('case_detail', pk=case.id)

    return render(request, 'evidence/evidence_create.html',{"case": case, "types": EvidenceItem.EvidenceType.choices})



