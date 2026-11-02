# Verification — application foundation 0.3.0

31 October 2026.

## Passed

Fourteen automated tests (with multiple assertions each) against temporary isolated SQLite databases:

1. Unauthenticated data access denied; sign-in, CSRF enforcement and logout.
2. Patient → assessment → plan → booking → session → discharge → payment → close, with database persistence across new app/session instances, monetary reconciliation and duplicate request protection.
3. Server role restrictions and clinical read redaction.
4. Appointment overlap and active-admission conflict handling.
5. Invalid money, pain, future admission and spoofed clinician fields rejected.
6. Overnight-bed policy confirmation required.
7. Staff creation, password-hash exclusion and audit events.
8. Failed login throttling persists in database.
9. PostgreSQL DDL compilation, including partial unique indexes.
10. Served frontend assets, security headers, HTTPS-only production session cookie and disabled production docs.
11. Original-author sign-off, duplicate prevention, append-only corrections and clinical read restrictions.
12. Admin-only reopening, preserved reconciliation snapshots, additional receipts and reclose.
13. Future session completion rejected without saving a note.
14. Upgrade from the v0.2 schema preserves an existing closed day and its original financial figures.

Alembic initial migration generated and successfully applied to an isolated SQLite QA database. The centre bootstrap and administrator creation succeeded there. Alembic schema comparison found no pending changes. JavaScript syntax checks passed.

## Not verified

A live PostgreSQL server and Docker were unavailable, so PostgreSQL migrations/runtime, advisory-lock concurrency and backup/restore remain unverified. The prior managed browser preview could not access the Python virtual environment; connected browser UI testing could not proceed. Do not confuse the prior browser-only demo's visual tests with end-to-end tests of this server-backed release.

Print layouts are retained from the previous UI; native PDF and physical-printer output were not revalidated. Mobile/device testing, production security review and load testing remain pending.

The dependency test client reports a Starlette deprecation warning about its httpx compatibility. Tests passed; migrate the test transport when upgrading the pinned framework stack.

An attempt to install a local PostgreSQL server was blocked by environment permissions. No live PostgreSQL or browser verification is claimed for this release. The new migration upgrade and schema comparison passed on the isolated SQLite test database.
