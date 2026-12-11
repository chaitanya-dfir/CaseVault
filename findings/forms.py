from django import forms

from evidence.models import EvidenceItem

from .models import Finding


class FindingForm(forms.ModelForm):
    class Meta:
        model = Finding
        fields = ["kind", "title", "text", "evidence"]

    def __init__(self, *args, case, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["evidence"].queryset = EvidenceItem.objects.filter(case=case)
        self.fields["evidence"].required = False
        for n, f in self.fields.items():
            f.widget.attrs.setdefault("class", "form-select" if isinstance(
                f.widget, (forms.Select, forms.SelectMultiple)) else "form-control")

    def clean(self):
        d = super().clean()
        # Facts must be traceable to evidence.
        if d.get("kind") == Finding.Kind.FACT and not d.get("evidence"):
            self.add_error("evidence", "A fact must link to at least one evidence item.")
        return d


class ReportForm(forms.Form):
    title = forms.CharField(max_length=255, widget=forms.TextInput(attrs={"class": "form-control"}))
    limitations = forms.CharField(required=False, widget=forms.Textarea(attrs={"class": "form-control"}))


class ReviewForm(forms.Form):
    decision = forms.ChoiceField(choices=[("APPROVED", "Approve"), ("REJECTED", "Reject")],
                                 widget=forms.Select(attrs={"class": "form-select"}))
    comment = forms.CharField(required=False, max_length=1000,
                              widget=forms.TextInput(attrs={"class": "form-control"}))
