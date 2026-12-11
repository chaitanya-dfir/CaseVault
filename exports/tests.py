import io
import json
import zipfile
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from audit.models import AuditEvent
from evidence.models import EvidenceItem
from evidence.tests import DATA, SHA, EvidenceBase

from .services import verify_bundle


class ExportTests(EvidenceBase):
    def url(self):
        return reverse("case_export", args=[self.case.pk])

    def test_export_has_manifest_hashes_and_verifies(self):
        self.make_item()
        r = self.client.post(self.url())
        self.assertEqual(r.status_code, 200)
        raw = b"".join(r.streaming_content)
        z = zipfile.ZipFile(io.BytesIO(raw))
        m = json.loads(z.read("manifest.json"))
        self.assertEqual(m["case"]["case_number"], "C-1")
        e = m["evidence"][0]
        self.assertEqual(e["sha256"], SHA)
        self.assertEqual(z.read(e["path"]), DATA)
        self.assertEqual(e["path"], f"evidence/{e['evidence_id']}.bin")  # no user-controlled paths
        self.assertIn("RECEIPT", z.read("custody.csv").decode())
        self.assertEqual(verify_bundle(io.BytesIO(raw)), [])
        self.assertTrue(AuditEvent.objects.filter(action="case.export", outcome="success").exists())

    def test_bundle_tampering_detected(self):
        self.make_item()
        raw = b"".join(self.client.post(self.url()).streaming_content)
        src = zipfile.ZipFile(io.BytesIO(raw))
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as dst:
            for n in src.namelist():
                dst.writestr(n, b"tampered" if n.startswith("evidence/") else src.read(n))
        self.assertTrue(verify_bundle(io.BytesIO(out.getvalue())))

    def test_export_refused_on_hash_mismatch(self):
        item = self.make_item()
        Path(item.file.path).write_bytes(b"tampered")
        r = self.client.post(self.url())
        self.assertEqual(r.status_code, 409)
        self.assertTrue(AuditEvent.objects.filter(action="case.export", outcome="failure").exists())

    def test_authorization(self):
        self.make_item()
        self.client.logout()
        self.assertEqual(self.client.post(self.url()).status_code, 302)
        self.login(self.viewer)
        self.assertEqual(self.client.post(self.url()).status_code, 403)
        self.login(self.other)
        self.assertEqual(self.client.post(self.url()).status_code, 404)
        self.assertEqual(self.client.get(self.url()).status_code, 405)

    def test_csv_formula_injection_neutralised(self):
        self.login(self.inv)
        self.ingest()
        item = EvidenceItem.objects.get()
        self.client.post(reverse("custody_add", args=[self.case.pk, item.pk]), {
            "event_type": "TRANSFER", "custodian": "=HYPERLINK(1)", "event_time": "2026-01-01T00:00"})
        raw = b"".join(self.client.post(self.url()).streaming_content)
        csv_text = zipfile.ZipFile(io.BytesIO(raw)).read("custody.csv").decode()
        self.assertIn("'=HYPERLINK(1)", csv_text)
