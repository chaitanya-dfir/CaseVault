from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from .models import Case
from evidence.models import EvidenceItem




# Create your views here.


# List all the cases
@login_required
def case_list(request):
    cases = Case.objects.order_by('-created_at')
    return render(request, 'cases/case_list.html', {'cases': cases})


# Create the case
@login_required
def create_case(request):
    if request.method == 'POST':
        case_title = request.POST['case_title']
        case_number = request.POST['case_number']
        description = request.POST['description']
        created_by =request.user

        if case_title and case_number:
            Case.objects.create(
                case_title=case_title,
                case_number=case_number,
                description=description,
                created_by=created_by
            )
            return redirect("case_list")

    return render(request, 'cases/create_case.html')

# View Case Details
@login_required
def case_detail(request, pk):
    case = get_object_or_404(Case, pk=pk)
    evidence_items = case.evidence_items.order_by("-added_at")
    return render(request, 'cases/case_detail.html', {'case': case, 'evidence_items' : evidence_items })