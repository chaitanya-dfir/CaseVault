from django import forms

from .models import Case


class CaseForm(forms.ModelForm):
    class Meta:
        model = Case
        fields = ["case_number", "title", "description", "status", "priority", "members"]
        widgets = {"members": forms.SelectMultiple(attrs={"class": "form-select"})}

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        for name, f in self.fields.items():
            if name != "members":
                f.widget.attrs.setdefault(
                    "class", "form-select" if isinstance(f.widget, forms.Select) else "form-control")

    def clean_case_number(self):
        return self.cleaned_data["case_number"].strip()

    def clean_status(self):
        new = self.cleaned_data["status"]
        if self.instance.pk:
            if not self.instance.can_transition(self.user, new):
                raise forms.ValidationError("This status change is not allowed.")
        elif new != Case.Status.OPEN:
            raise forms.ValidationError("New cases must start as Open.")
        return new
