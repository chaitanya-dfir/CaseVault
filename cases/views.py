from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from .models import Case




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

        if case_title and case_number:
            Case.objects.create(
                case_title=case_title,
                case_number=case_number,
                description=description
            )
            return redirect("case_list")

    return render(request, 'cases/create_case.html')

# View Case Details
@login_required
def case_detail(request, case_number):
    case = get_object_or_404(Case, pk=case_number)
    render(request, 'cases/case_detail.html', {'case': case})