import io
import json
import zipfile

from django.urls import reverse

from audit.models import AppendOnlyError
from evidence.models import EvidenceItem
from evidence.tests import SHA, EvidenceBase

from .models import Finding, ReportVersion, ReviewDecision


class FindingsBase(EvidenceBase):
    def setUp(self):
        self.item = self.make_item()  # logs in as investigator

    def new_finding(self, **kw):
        data = {"kind": "OBSERVATION", "title": "t", "text": "body"}
        data.update(kw)
        return self.client.post(reverse("finding_create", args=[self.case.pk]), data)


class FindingTests(FindingsBase):
    def test_fact_requires_evidence_and_links_to_it(self):
        self.assertEqual(self.new_finding(kind="FACT").status_code, 200)
        self.assertEqual(Finding.objects.count(), 0)
        self.assertEqual(self.new_finding(kind="FACT", evidence=[self.item.pk]).status_code, 302)
        self.assertEqual(Finding.objects.get().evidence.get(), self.item)

    def test_evidence_from_other_case_rejected(self):
        other_item = EvidenceItem.objects.get(pk=self.item.pk)
        self.login(self.other)
        r = self.client.post(reverse("finding_create", args=[self.case2.pk]),
                             {"kind": "FACT", "title": "t", "text": "x", "evidence": [other_item.pk]})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Finding.objects.count(), 0)

    def test_revision_keeps_original_and_only_latest_is_current(self):
        self.new_finding(title="v1")
        v1 = Finding.objects.get()
        self.client.post(reverse("finding_revise", args=[self.case.pk, v1.pk]),
                         {"kind": "OBSERVATION", "title": "v2", "text": "new"})
        self.assertEqual(Finding.objects.count(), 2)
        v1.refresh_from_db()
        self.assertEqual(v1.title, "v1")
        body = self.client.get(reverse("findings_list", args=[self.case.pk])).content.decode()
        self.assertIn("v2", body)
        self.assertNotIn(">v1<", body)

    def test_immutable(self):
        self.new_finding()
        f = Finding.objects.get()
        f.title = "x"
        with self.assertRaises(AppendOnlyError):
            f.save()
        with self.assertRaises(AppendOnlyError):
            f.delete()

    def test_authorization(self):
        self.login(self.viewer)
        self.assertEqual(self.new_finding().status_code, 403)
        self.assertEqual(self.client.get(reverse("findings_list", args=[self.case.pk])).status_code, 200)
        self.login(self.other)
        self.assertEqual(self.new_finding().status_code, 404)
        self.assertEqual(self.client.get(reverse("findings_list", args=[self.case.pk])).status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.get(reverse("findings_list", args=[self.case.pk])).status_code, 302)

    def test_output_escaped(self):
        self.new_finding(text="<script>x</script>")
        body = self.client.get(reverse("findings_list", args=[self.case.pk])).content.decode()
        self.assertNotIn("<script>x</script>", body)


class ReportTests(FindingsBase):
    def make_report(self):
        self.new_finding(kind="FACT", evidence=[self.item.pk])
        self.client.post(reverse("report_create", args=[self.case.pk]),
                         {"title": "R", "limitations": "Synthetic only"})
        return ReportVersion.objects.order_by("-version").first()

    def test_versions_are_snapshots_and_increment(self):
        r1 = self.make_report()
        self.assertEqual(r1.version, 1)
        self.assertEqual(r1.snapshot["findings"][0]["evidence"][0]["sha256"], SHA)
        f = Finding.objects.get()
        self.client.post(reverse("finding_revise", args=[self.case.pk, f.pk]),
                         {"kind": "FACT", "title": "changed", "text": "z", "evidence": [self.item.pk]})
        self.client.post(reverse("report_create", args=[self.case.pk]), {"title": "R2"})
        r2 = ReportVersion.objects.get(version=2)
        r1.refresh_from_db()
        self.assertEqual(r1.snapshot["findings"][0]["title"], "t")        # old version unchanged
        self.assertEqual(r2.snapshot["findings"][0]["title"], "changed")
        with self.assertRaises(AppendOnlyError):
            r1.save()

    def test_review_separation_of_duties(self):
        r = self.make_report()
        url = reverse("report_detail", args=[self.case.pk, r.pk])
        self.assertEqual(self.client.post(url, {"decision": "APPROVED"}).status_code, 403)  # author
        self.assertEqual(ReviewDecision.objects.count(), 0)
        self.login(self.admin)
        self.assertEqual(self.client.post(url, {"decision": "APPROVED", "comment": "ok"}).status_code, 302)
        self.assertEqual(ReviewDecision.objects.get().reviewer, self.admin)
        self.assertIn("APPROVED", self.client.get(url).content.decode())

    def test_viewer_and_foreign_cannot_review_or_create(self):
        r = self.make_report()
        url = reverse("report_detail", args=[self.case.pk, r.pk])
        self.login(self.viewer)
        self.assertEqual(self.client.post(url, {"decision": "APPROVED"}).status_code, 403)
        self.assertEqual(self.client.post(reverse("report_create", args=[self.case.pk]),
                                          {"title": "x"}).status_code, 403)
        self.login(self.other)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_export_includes_reports_with_traceability(self):
        r = self.make_report()
        self.login(self.admin)
        self.client.post(reverse("report_detail", args=[self.case.pk, r.pk]), {"decision": "APPROVED"})
        self.login(self.inv)
        raw = b"".join(self.client.post(reverse("case_export", args=[self.case.pk])).streaming_content)
        m = json.loads(zipfile.ZipFile(io.BytesIO(raw)).read("manifest.json"))
        rv = m["report_versions"][0]
        self.assertEqual(rv["snapshot"]["findings"][0]["evidence"][0]["sha256"], SHA)
        self.assertEqual(rv["review_decisions"][0]["decision"], "APPROVED")
