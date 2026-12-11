# Case Vault

Self-hosted Django + PostgreSQL DFIR case management (Phase 1 foundation: custom user, roles, cases, audit events).

## Run locally

    python -m venv .venv && . .venv/bin/activate
    pip install -r requirements.txt
    export DJANGO_DEBUG=1            # local only; production needs DJANGO_SECRET_KEY and DJANGO_ALLOWED_HOSTS
    export DATABASE_URL=postgres://user:pass@localhost/casevault   # optional; defaults to SQLite
    python manage.py migrate && python manage.py createsuperuser && python manage.py runserver

## Test

    DJANGO_DEBUG=1 python manage.py test

Roles: Administrator (all cases), Investigator (create; edit own/assigned), Viewer (read assigned only). New users default to Viewer.

Use synthetic data only in development and tests.

## What is implemented
- Phase 1: custom user + roles, scoped cases with status transitions, append-only audit log (hash-chained; `python manage.py verify_audit_chain`).
- Phase 2: evidence intake (server-side SHA-256, private storage, original/working/derived linkage), append-only custody events with linked corrections, hash verification history, verified downloads.
- Phase 3 (partial): immutable findings (facts must link evidence), versioned report snapshots with separate reviewer, case export bundle with manifest + custody CSV (`exports.services.verify_bundle` re-checks hashes).

Evidence files live under `EVIDENCE_ROOT` (default `./evidence_store`, git-ignored, never served by URL).
