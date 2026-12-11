from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from audit.models import AppendOnlyError, AuditEvent

from .models import Case

PW = "synthetic-Passw0rd-123"


def mk(username, role):
    return User.objects.create_user(username, password=PW, role=role)


class CaseAccessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = mk("admin1", User.Role.ADMINISTRATOR)
        cls.inv_a = mk("inv_a", User.Role.INVESTIGATOR)
        cls.inv_b = mk("inv_b", User.Role.INVESTIGATOR)
        cls.viewer = mk("viewer1", User.Role.VIEWER)
        cls.case_a = Case.objects.create(case_number="C-A", title="A", created_by=cls.inv_a)
        cls.case_a.members.add(cls.viewer)
        cls.case_b = Case.objects.create(case_number="C-B", title="B", created_by=cls.inv_b)

    def login(self, u):
        self.client.login(username=u.username, password=PW)

    def test_anonymous_redirected_to_login(self):
        for url in (reverse("case_list"), reverse("case_detail", args=[self.case_a.pk]),
                    reverse("case_create"), reverse("case_edit", args=[self.case_a.pk])):
            r = self.client.get(url)
            self.assertEqual(r.status_code, 302)
            self.assertIn("/accounts/login/", r["Location"])

    def test_owner_sees_own_case_only(self):
        self.login(self.inv_a)
        self.assertEqual(self.client.get(reverse("case_detail", args=[self.case_a.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("case_detail", args=[self.case_b.pk])).status_code, 404)
        body = self.client.get(reverse("case_list")).content.decode()
        self.assertIn("C-A", body)
        self.assertNotIn("C-B", body)

    def test_other_case_edit_hidden(self):
        self.login(self.inv_a)
        self.assertEqual(self.client.get(reverse("case_edit", args=[self.case_b.pk])).status_code, 404)
        r = self.client.post(reverse("case_edit", args=[self.case_b.pk]), {"title": "x"})
        self.assertEqual(r.status_code, 404)

    def test_admin_sees_all(self):
        self.login(self.admin)
        self.assertEqual(self.client.get(reverse("case_detail", args=[self.case_b.pk])).status_code, 200)

    def test_viewer_reads_assigned_but_cannot_edit_or_create(self):
        self.login(self.viewer)
        self.assertEqual(self.client.get(reverse("case_detail", args=[self.case_a.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("case_detail", args=[self.case_b.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("case_edit", args=[self.case_a.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("case_create")).status_code, 403)
        self.assertEqual(self.client.post(reverse("case_create"), {"case_number": "X", "title": "t",
                         "status": "OPEN", "priority": "LOW"}).status_code, 403)
        self.assertFalse(Case.objects.filter(case_number="X").exists())
        self.assertTrue(AuditEvent.objects.filter(action="case.create", outcome="denied",
                                                  actor=self.viewer).exists())

    def test_create_valid_and_audited(self):
        self.login(self.inv_a)
        r = self.client.post(reverse("case_create"), {"case_number": " C-NEW ", "title": "t",
                             "status": "OPEN", "priority": "HIGH"})
        self.assertEqual(r.status_code, 302)
        c = Case.objects.get(case_number="C-NEW")
        self.assertEqual(c.created_by, self.inv_a)
        self.assertTrue(AuditEvent.objects.filter(action="case.create", outcome="success",
                                                  case_id_ref=c.pk).exists())

    def test_invalid_input_handled(self):
        self.login(self.inv_a)
        url = reverse("case_create")
        # duplicate case number -> form error, not a 500
        r = self.client.post(url, {"case_number": "C-A", "title": "t", "status": "OPEN", "priority": "LOW"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Case.objects.filter(case_number="C-A").count(), 1)
        # missing fields and invalid choice
        r = self.client.post(url, {"status": "BOGUS"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Case.objects.count(), 2)

    def test_output_is_escaped(self):
        self.login(self.admin)
        c = Case.objects.create(case_number="C-X", title="<script>alert(1)</script>", created_by=self.admin)
        body = self.client.get(reverse("case_detail", args=[c.pk])).content.decode()
        self.assertNotIn("<script>alert(1)</script>", body)

    def test_new_user_defaults_to_viewer(self):
        self.assertEqual(User.objects.create_user("n", password=PW).role, User.Role.VIEWER)

    def test_get_logout_not_allowed(self):
        self.login(self.admin)
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)


class AuditAppendOnlyTests(TestCase):
    def test_cannot_update_or_delete(self):
        e = AuditEvent.objects.create(action="x", outcome="success")
        e.action = "y"
        with self.assertRaises(AppendOnlyError):
            e.save()
        with self.assertRaises(AppendOnlyError):
            e.delete()
        with self.assertRaises(AppendOnlyError):
            AuditEvent.objects.all().delete()
        with self.assertRaises(AppendOnlyError):
            AuditEvent.objects.all().update(action="z")
        self.assertEqual(AuditEvent.objects.get(pk=e.pk).action, "x")


class StatusTransitionTests(CaseAccessTests):
    def edit(self, case, status):
        return self.client.post(reverse("case_edit", args=[case.pk]), {
            "case_number": case.case_number, "title": case.title, "status": status, "priority": "LOW"})

    def test_valid_and_invalid_transitions(self):
        self.login(self.inv_a)
        self.assertEqual(self.edit(self.case_a, "REVIEW").status_code, 200)   # OPEN -> REVIEW not allowed
        self.case_a.refresh_from_db()
        self.assertEqual(self.case_a.status, "OPEN")
        self.assertEqual(self.edit(self.case_a, "IN_PROGRESS").status_code, 302)
        self.assertEqual(self.edit(self.case_a, "REVIEW").status_code, 302)
        self.assertEqual(self.edit(self.case_a, "CLOSED").status_code, 302)

    def test_only_admin_reopens(self):
        self.case_a.status = "CLOSED"
        self.case_a.save()
        self.login(self.inv_a)
        self.assertEqual(self.edit(self.case_a, "IN_PROGRESS").status_code, 200)
        self.login(self.admin)
        self.assertEqual(self.edit(self.case_a, "IN_PROGRESS").status_code, 302)

    def test_new_case_must_be_open(self):
        self.login(self.inv_a)
        r = self.client.post(reverse("case_create"), {"case_number": "N1", "title": "t",
                             "status": "CLOSED", "priority": "LOW"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Case.objects.filter(case_number="N1").exists())
