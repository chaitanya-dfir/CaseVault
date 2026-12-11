import hashlib
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from audit.models import AppendOnlyError, AuditEvent
from cases.models import Case

from .models import CustodyEvent, EvidenceItem, HashVerification

PW = "synthetic-Passw0rd-123"
DATA = b"synthetic evidence bytes\n" * 10
SHA = hashlib.sha256(DATA).hexdigest()


def mk(name, role):
    return User.objects.create_user(name, password=PW, role=role)


class EvidenceBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.inv = mk("inv", User.Role.INVESTIGATOR)
        cls.other = mk("other", User.Role.INVESTIGATOR)
        cls.viewer = mk("viewer", User.Role.VIEWER)
        cls.admin = mk("adm", User.Role.ADMINISTRATOR)
        cls.case = Case.objects.create(case_number="C-1", title="t", created_by=cls.inv)
        cls.case.members.add(cls.viewer)
        cls.case2 = Case.objects.create(case_number="C-2", title="t2", created_by=cls.other)

    def login(self, u):
        self.client.login(username=u.username, password=PW)

    def ingest(self, number="E-1", name="../../evil.bin", case=None, **extra):
        case = case or self.case
        data = {"evidence_number": number, "name": "disk", "evidence_type": "DISK",
                "kind": "ORIGINAL", "upload": SimpleUploadedFile(name, DATA)}
        data.update(extra)
        return self.client.post(reverse("evidence_create", args=[case.pk]), data)

    def make_item(self):
        self.login(self.inv)
        self.ingest()
        return EvidenceItem.objects.get(evidence_number="E-1", case=self.case)


class IngestTests(EvidenceBase):
    def test_ingest_hashes_stores_privately_and_opens_custody(self):
        item = self.make_item()
        self.assertEqual(item.sha256, SHA)
        self.assertEqual(item.size_bytes, len(DATA))
        path = Path(item.file.path)
        self.assertTrue(path.is_file())
        self.assertNotIn("evil", item.file.name)            # filename does not control storage path
        self.assertNotIn("..", item.file.name)
        self.assertEqual(item.original_filename.replace("\\", "/").split("/")[-1], "evil.bin")
        self.assertEqual(path.read_bytes(), DATA)
        ev = item.custody_events.get()
        self.assertEqual(ev.event_type, "RECEIPT")
        self.assertTrue(AuditEvent.objects.filter(action="evidence.ingest", outcome="success").exists())

    def test_viewer_cannot_ingest(self):
        self.login(self.viewer)
        self.assertEqual(self.ingest().status_code, 403)
        self.assertEqual(EvidenceItem.objects.count(), 0)

    def test_other_case_user_gets_404(self):
        self.login(self.other)
        self.assertEqual(self.ingest().status_code, 404)

    def test_invalid_inputs(self):
        self.login(self.inv)
        self.assertEqual(self.ingest(upload=SimpleUploadedFile("e", b"")).status_code, 200)
        self.assertEqual(self.ingest(kind="DERIVED").status_code, 200)            # needs a parent
        self.assertEqual(self.ingest(acquired_utc_offset="bogus").status_code, 200)
        self.assertEqual(EvidenceItem.objects.count(), 0)
        self.ingest()
        self.assertEqual(self.ingest().status_code, 200)                           # duplicate number
        self.assertEqual(EvidenceItem.objects.count(), 1)

    def test_derived_links_to_source_in_same_case_only(self):
        orig = self.make_item()
        r = self.ingest("E-2", kind="DERIVED", parent=orig.pk, tool_name="tool", tool_version="1.0")
        self.assertEqual(r.status_code, 302)
        d = EvidenceItem.objects.get(evidence_number="E-2")
        self.assertEqual(d.parent, orig)
        self.assertEqual((d.tool_name, d.tool_version), ("tool", "1.0"))
        self.login(self.other)
        foreign = self.client.post(reverse("evidence_create", args=[self.case2.pk]), {
            "evidence_number": "X", "name": "n", "evidence_type": "LOGS", "kind": "DERIVED",
            "parent": orig.pk, "upload": SimpleUploadedFile("a", DATA)})
        self.assertEqual(foreign.status_code, 200)
        self.assertFalse(EvidenceItem.objects.filter(case=self.case2).exists())


class DownloadVerifyTests(EvidenceBase):
    def test_download_success_is_audited_and_logs_custody(self):
        item = self.make_item()
        self.login(self.viewer)
        r = self.client.get(reverse("evidence_download", args=[self.case.pk, item.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(b"".join(r.streaming_content), DATA)
        self.assertEqual(r["X-Content-SHA256"], SHA)
        self.assertEqual(item.custody_events.filter(event_type="ACCESS", actor=self.viewer).count(), 1)
        self.assertTrue(AuditEvent.objects.filter(action="evidence.download", outcome="success").exists())

    def test_other_case_user_cannot_download_or_view(self):
        item = self.make_item()
        self.login(self.other)
        for name in ("evidence_download", "evidence_detail"):
            self.assertEqual(self.client.get(reverse(name, args=[self.case.pk, item.pk])).status_code, 404)
        # case id mismatch cannot reach another case's evidence
        self.assertEqual(self.client.get(
            reverse("evidence_download", args=[self.case2.pk, item.pk])).status_code, 404)

    def test_anonymous_denied(self):
        item = self.make_item()
        self.client.logout()
        r = self.client.get(reverse("evidence_download", args=[self.case.pk, item.pk]))
        self.assertEqual(r.status_code, 302)

    def test_hash_mismatch_detected_and_download_refused(self):
        item = self.make_item()
        Path(item.file.path).write_bytes(b"tampered")
        self.login(self.inv)
        r = self.client.post(reverse("evidence_verify", args=[self.case.pk, item.pk]))
        self.assertEqual(r.status_code, 302)
        v = HashVerification.objects.get()
        self.assertFalse(v.matched)
        r = self.client.get(reverse("evidence_download", args=[self.case.pk, item.pk]))
        self.assertEqual(r.status_code, 409)
        self.assertFalse(item.custody_events.filter(event_type="ACCESS").exists())
        self.assertTrue(AuditEvent.objects.filter(action="evidence.download", outcome="failure").exists())

    def test_missing_file_is_a_failure_not_a_crash(self):
        item = self.make_item()
        Path(item.file.path).unlink()
        self.login(self.inv)
        self.assertEqual(self.client.get(
            reverse("evidence_download", args=[self.case.pk, item.pk])).status_code, 409)

    def test_verify_match_and_viewer_denied(self):
        item = self.make_item()
        self.client.post(reverse("evidence_verify", args=[self.case.pk, item.pk]))
        self.assertTrue(HashVerification.objects.get().matched)
        self.login(self.viewer)
        self.assertEqual(self.client.post(
            reverse("evidence_verify", args=[self.case.pk, item.pk])).status_code, 403)
        self.assertEqual(self.client.get(
            reverse("evidence_verify", args=[self.case.pk, item.pk])).status_code, 405)


class CustodyTests(EvidenceBase):
    def post_event(self, item, **kw):
        data = {"event_type": "TRANSFER", "custodian": "Lab", "location": "Vault",
                "reason": "move", "event_time": "2026-01-02T03:04"}
        data.update(kw)
        return self.client.post(reverse("custody_add", args=[self.case.pk, item.pk]), data)

    def test_add_event_with_event_and_recorded_times(self):
        item = self.make_item()
        self.assertEqual(self.post_event(item).status_code, 302)
        ev = item.custody_events.get(event_type="TRANSFER")
        self.assertEqual(ev.event_time.isoformat(), "2026-01-02T03:04:00+00:00")
        self.assertGreater(ev.recorded_at, ev.event_time)

    def test_correction_creates_linked_event_and_preserves_original(self):
        item = self.make_item()
        self.post_event(item)
        orig = item.custody_events.get(event_type="TRANSFER")
        r = self.client.post(reverse("custody_correct", args=[self.case.pk, item.pk, orig.pk]), {
            "event_type": "CORRECTION", "custodian": "Lab2", "location": "Vault2",
            "reason": "typo", "event_time": "2026-01-02T03:04"})
        self.assertEqual(r.status_code, 302)
        orig.refresh_from_db()
        self.assertEqual(orig.custodian, "Lab")
        corr = item.custody_events.get(event_type="CORRECTION")
        self.assertEqual(corr.corrects, orig)

    def test_cannot_post_bare_correction(self):
        item = self.make_item()
        r = self.post_event(item, event_type="CORRECTION")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(item.custody_events.filter(event_type="CORRECTION").exists())

    def test_custody_append_only(self):
        item = self.make_item()
        ev = item.custody_events.get()
        ev.reason = "x"
        with self.assertRaises(AppendOnlyError):
            ev.save()
        with self.assertRaises(AppendOnlyError):
            ev.delete()
        with self.assertRaises(AppendOnlyError):
            CustodyEvent.objects.all().update(reason="x")
        with self.assertRaises(AppendOnlyError):
            CustodyEvent.objects.all().delete()

    def test_viewer_and_foreign_user_denied(self):
        item = self.make_item()
        self.login(self.viewer)
        self.assertEqual(self.post_event(item).status_code, 403)
        self.login(self.other)
        self.assertEqual(self.post_event(item).status_code, 404)
