# Restore — Physiotherapy Rehabilitation Application

Version 0.3.0 • Application foundation • 31 October 2026

This is the continuing application codebase, derived from the approved navigation and screens. It replaces browser-owned clinical state with FastAPI APIs and persistent relational storage. It is a development release, NOT a claim of readiness for live patient care.

## Implemented in this release

- FastAPI backend; SQLAlchemy domain tables; versioned Alembic initial migration.
- PostgreSQL required outside explicit test mode; no browser localStorage patient database.
- Password-hashed staff accounts, HTTP-only session cookies, CSRF checks, expiry, sign-out and DB-backed login throttling.
- Administrator, reception, physiotherapist and accounts permissions enforced in APIs, with role-specific navigation and read filtering.
- Blank centre initialisation: 20 ready beds; no fictional patients, notes, charges or payments.
- Patient registration, assessments, plans, bookings, session notes, reviews, admissions, discharges, payments and day close connected to APIs.
- Server-derived author identity; no trusting a typed clinician name.
- Atomic writes, request idempotency, unique session notes/charge sources and active-admission database constraints.
- Database audit entries for domain changes and logins. No public edit/delete-audit endpoint; this is not a tamper-proof audit system.
- Original-author treatment-note sign-off and append-only corrections; original entries retained.
- Administrator-only day reopening with reason and preserved reconciliation history.
- Existing print layouts retained; configurable centre identity; staff creation and recent audit view in Settings.

## Run locally with PostgreSQL and Docker

1. Copy `.env.example` to `.env`.
2. Set a long random database password. Update BOTH `POSTGRES_PASSWORD` and `DATABASE_URL`; URL-encode reserved URL characters. Keep `APP_ENV=development` for localhost HTTP only.
3. Run `docker compose up -d db`.
4. Run `docker compose build api`.
5. Apply migrations: `docker compose run --rm api alembic upgrade head`.
6. Create centre settings/beds: `docker compose run --rm api python -m app.cli init-centre`.
7. Create your administrator: `docker compose run --rm api python -m app.cli create-user --username admin --name "Centre Administrator" --role admin`. Enter your own password at the prompts (at least 12 characters).
8. Start: `docker compose up -d api`.
9. Open http://localhost:8000 and sign in with the account you just created.
10. In Settings, enter the centre identity and create therapist/reception/accounts staff. Register patients through reception/admin.

There are no default application passwords or credentials in the archive. PostgreSQL is not exposed on a host port. The application binds to host loopback by default.

## Native Python development

Create a Python 3.12 virtual environment in this project and install `requirements-dev.txt`. Set `DATABASE_URL` to your own PostgreSQL database and `APP_ENV=development` in the shell. From `backend/`, run `alembic upgrade head`, `python -m app.cli init-centre`, `python -m app.cli create-user ...`, then `uvicorn app.main:create_app --factory --reload`.

Environment variables must be exported in the shell for native execution; the Python app does not automatically read `.env`. Docker Compose handles `.env` interpolation.

## Clinical and billing assumptions

- The 20-bed configuration currently means overnight inpatient beds. Admissions are disabled until an administrator explicitly confirms this and the tariff rule in Settings. Do not confirm unless the centre actually agrees.
- Bed tariff: elapsed calendar days, minimum one day, posted once on discharge. No bed transfers, leave-day rules, variable tariffs, midnight charge accrual or package inclusion yet.
- Patient account aggregates visits; charge/payment ledger is not a complete statutory invoice/accounting system. No encounter-level allocation, refunds, concessions, insurer claims or package balances yet.
- Day close blocks further receipts for that date. An administrator can reopen a day with a reason. The previous figures are preserved in history, and accounts can close it again after reconciling receipts. Reopening is not a refund or an invoice adjustment.
- Discharge requires resolution of open therapy appointments; outstanding balance does not block clinical discharge.
- Consent checkbox is an acknowledgement by staff, not a patient digital signature. Treatment notes support authenticated staff attestation and append-only corrections. This is not a certificate-based digital signature; assessment and discharge sign-off workflows are still pending.

## Tests

From `backend/`: `python -m pytest tests -q`.

The test fixture sets `APP_ENV=test` and uses isolated disposable SQLite databases. PostgreSQL schema DDL is compiled in tests, but a real PostgreSQL integration/concurrency/restore test is still required. See `docs/TEST-REPORT.md`.

## Code map

- `backend/app/models.py`: relational tables and constraints.
- `backend/app/schemas.py`: request validation and action permissions.
- `backend/app/services.py`: transaction-scoped domain operations and role-filtered reads.
- `backend/app/security.py`: password verification and session/CSRF checks.
- `backend/app/main.py`: HTTP API, cookie lifecycle, idempotency and static frontend serving.
- `backend/app/cli.py`: initialise empty centre and create staff without default passwords.
- `backend/migrations/`: versioned database changes.
- `frontend/`: connected UI and print styles. Browser sends commands, then reloads server state.
- `docs/`: architecture, verification and remaining production work.

The original browser-only application is untouched. No existing HMS database or client data has been changed or imported.

## Upgrading from 0.2

Back up the database first. Replace application source, build the updated image, and run `docker compose run --rm api alembic upgrade head` before restarting the API. Do not initialise a replacement database or delete existing records. Migration `62179d911092` adds note sign-offs, amendments, reopening history and a closed/reopened status. Existing day closes remain Closed. The preservation test passed on SQLite; repeat on a PostgreSQL copy before upgrading a live installation.
