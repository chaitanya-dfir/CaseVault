from django.core.management.base import BaseCommand, CommandError

from audit.models import verify_chain


class Command(BaseCommand):
    help = "Verify the audit log hash chain; exits non-zero if it was altered."

    def handle(self, *args, **opts):
        ok, bad = verify_chain()
        if not ok:
            raise CommandError(f"Audit chain broken at event id {bad}")
        self.stdout.write("Audit chain OK")
