from django.db import connection
from django.test import TestCase

from audit.models import AuditEvent, verify_chain


class ChainTests(TestCase):
    def make(self, n=3):
        for i in range(n):
            AuditEvent.objects.create(action=f"a{i}", outcome="success")

    def test_chain_valid(self):
        self.make()
        self.assertEqual(verify_chain(), (True, None))
        first, second = AuditEvent.objects.order_by("id")[:2]
        self.assertEqual(second.prev_hash, first.entry_hash)

    def test_empty_chain_valid(self):
        self.assertEqual(verify_chain(), (True, None))

    def _raw(self, sql, params):
        with connection.cursor() as c:
            c.execute(sql, params)

    def test_detects_edit(self):
        self.make()
        mid = AuditEvent.objects.order_by("id")[1]
        self._raw("UPDATE audit_auditevent SET detail=%s WHERE id=%s", ["tampered", mid.pk])
        self.assertEqual(verify_chain(), (False, mid.pk))

    def test_detects_deleted_entry(self):
        self.make(4)
        ids = list(AuditEvent.objects.order_by("id").values_list("id", flat=True))
        self._raw("DELETE FROM audit_auditevent WHERE id=%s", [ids[1]])
        self.assertEqual(verify_chain(), (False, ids[2]))
