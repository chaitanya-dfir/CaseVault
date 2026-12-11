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
