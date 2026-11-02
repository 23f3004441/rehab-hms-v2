# Application architecture

Browser UI → same-origin FastAPI → request validation → role checks → transaction-scoped services → PostgreSQL.

State is not written to localStorage. Login uses an opaque token in an HTTP-only, SameSite=Strict cookie. Only a hash of that token is stored in the database. CSRF tokens are held in memory and required for authenticated mutations. Production cookies require HTTPS. Passwords use Argon2.

The first implementation retains the buildless frontend to preserve the established screens. Framework migration is not required for persistence; consider React/TypeScript decomposition when screens and staff workflows expand. JavaScript should continue to handle interaction, not business authority.

## Domain structure

Patients, beds, admissions, assessments, care plans, appointments, session notes, progress reviews, charges, payments, day closes, users, login sessions, login attempts, audit events and idempotency commands have separate tables. Clinical form contents use validated JSON payloads, while identity, references, money, statuses and scheduling fields use relational columns. This allows the centre's clinical form details to evolve without placing the entire application in one JSON blob.

Partial unique indexes prevent two active stays for one patient or bed. Session notes have a unique appointment. Charges have a unique source. Domain writes are serialised by a PostgreSQL transaction advisory lock for this initial single-centre application; do not bypass services. The lock makes booking conflict checks and writes atomic across API workers. This is intentionally conservative, not a high-throughput design. Replace it with narrower locking/exclusion constraints only with concurrency tests.

Commands carry an idempotency key. The key, actor, payload digest and result commit with the domain transaction. The same request can be retried without creating a second payment or charge. A changed request using a committed key is rejected. A new key represents a new command, so users still need correct payment reconciliation.

## Access

- Admin: all current workflows, staff creation and recent audit.
- Reception: register patients, admissions, bookings/check-in/cancellation and bed cleaning clearance.
- Therapist: assessment, plans, reviews, scheduling, assigned-session completion and clinical discharge. Therapist may access centre clinical records; assigned-caseload filtering is not implemented.
- Accounts: patient financial accounts, receipts and close. Clinical histories/notes/reviews are omitted from read responses.

Read filtering is separate from UI navigation. This is single-centre access, not tenant isolation. No self-service password reset, MFA, staff deactivation or password change UI yet. Existing CLI does not reset another user's password.

## Current API trade-off

`GET /api/state` returns role-appropriate current records for the existing UI. It is convenient for this small-centre first iteration but must become paginated, patient/episode-scoped endpoints before records grow substantially. It is not an offline sync API. No automatic refresh is performed while a clinician is typing; use Refresh after other staff changes. Server validation handles stale write conflicts.

## References consulted

- FastAPI deployment concepts: https://fastapi.tiangolo.com/deployment/concepts/
- PostgreSQL explicit locking: https://www.postgresql.org/docs/17/explicit-locking.html

## Next work in order

1. Confirm outpatient/inpatient scope, bed meaning, clinical forms and actual tariffs with the centre.
2. Add care episodes, transfers, assessment/discharge sign-off workflow and consent/document attachments. Treatment-note attestation and append-only corrections are now implemented.
3. Add agreed therapy package and invoice/receipt-allocation/refund logic.
4. Add staff account lifecycle, permissions review, MFA strategy, audit review and patient-level read auditing.
5. Replace bulk state reads with paginated endpoints and implement operational monitoring.
6. PostgreSQL concurrency, backup/restore and deployment acceptance tests; clinician user acceptance before live data.

## v0.3 record lifecycle

Session-note content has no edit/delete API. Its original authenticated author may record sign-off and append a correction/addendum with a reason and explicit attestation. The sign-off stores staff identity, timestamp and SHA256 of the original note plus amendments existing at sign-off time. Later amendments carry their own author/timestamp and do not replace the original sign-off hash. This is a record of staff attestation, not a certificate-backed signature or a tamper-proof external audit.

Closed financial days block new receipts. Only an administrator can reopen them. Reopening stores the original reconciliation snapshot and reason before changing the day status. Reclosing updates the active reconciliation; past snapshots remain available. No direct deletion endpoint is exposed.

Signing out or session expiry clears the DOM dialog and print buffer to avoid displaying the prior patient's content behind the login form. Production OpenAPI JSON is disabled alongside the documentation UI.
