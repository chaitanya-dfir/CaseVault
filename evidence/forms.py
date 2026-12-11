import re

from django import forms
from django.conf import settings

from .models import CustodyEvent, EvidenceItem
from .services import validate_parent

OFFSET_RE = re.compile(r"^[+-](0\d|1\d|2[0-3]):[0-5]\d$")


class EvidenceForm(forms.ModelForm):
    upload = forms.FileField(label="Evidence file")

    class Meta:
        model = EvidenceItem
        fields = ["evidence_number", "name", "evidence_type", "kind", "parent", "source_description",
                  "identifier", "acquired_at", "acquired_utc_offset", "tool_name", "tool_version", "notes"]
        widgets = {"acquired_at": forms.DateTimeInput(attrs={"type": "datetime-local"},
                                                      format="%Y-%m-%dT%H:%M")}

    def __init__(self, *args, case, **kwargs):
        super().__init__(*args, **kwargs)
        self.case = case
        self.fields["parent"].queryset = EvidenceItem.objects.filter(case=case)
        self.fields["acquired_at"].help_text = "UTC"
        self.fields["acquired_utc_offset"].help_text = "Original offset if known, e.g. +05:30"
        for name, f in self.fields.items():
            f.widget.attrs.setdefault(
                "class", "form-select" if isinstance(f.widget, forms.Select) else "form-control")

    def clean_evidence_number(self):
        n = self.cleaned_data["evidence_number"].strip()
        if EvidenceItem.objects.filter(case=self.case, evidence_number=n).exists():
            raise forms.ValidationError("This evidence number already exists in the case.")
        return n

    def clean_acquired_utc_offset(self):
        v = self.cleaned_data["acquired_utc_offset"].strip()
        if v and not OFFSET_RE.match(v):
            raise forms.ValidationError("Use the form +HH:MM or -HH:MM.")
        return v

    def clean_upload(self):
        f = self.cleaned_data["upload"]
        if f.size > settings.EVIDENCE_MAX_UPLOAD_BYTES:
            raise forms.ValidationError("File exceeds the maximum upload size.")
        if f.size == 0:
            raise forms.ValidationError("File is empty.")
        return f

    def clean(self):
        data = super().clean()
        if "kind" in data:
            try:
                validate_parent(self.case, data["kind"], data.get("parent"))
            except Exception as e:  # django ValidationError
                self.add_error("parent", e)
        return data

    def cleaned_model_fields(self):
        return {k: v for k, v in self.cleaned_data.items() if k != "upload"}


class CustodyEventForm(forms.ModelForm):
    class Meta:
        model = CustodyEvent
        fields = ["event_type", "custodian", "location", "reason", "event_time"]
        widgets = {"event_time": forms.DateTimeInput(attrs={"type": "datetime-local"},
                                                     format="%Y-%m-%dT%H:%M")}

    def __init__(self, *args, allow_correction=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["event_time"].help_text = "UTC"
        if not allow_correction:
            self.fields["event_type"].choices = [c for c in CustodyEvent.EventType.choices
                                                 if c[0] != "CORRECTION"]
        for f in self.fields.values():
            f.widget.attrs.setdefault(
                "class", "form-select" if isinstance(f.widget, forms.Select) else "form-control")
