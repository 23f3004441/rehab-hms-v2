# Old app vs v2: parity matrix (written 2026-12-09 by Claude)

Goal set by Yumna: everything the old app could do, v2 can do too, plus the things the old app was supposed to do but could not. Old app code lives in the repo root outside v2/.

## A. Already built in v2 (Phases 1 to 4, V, C-1 fixes, billing B-1 to B-4)
- Login, lockout, sessions, forced password change, reset password, revoke sessions
- Roles and permissions (multi-role, approvals and scope as permissions, break glass)
- Staff accounts, deactivate and reactivate
- Audit history (append-only)
- Centre settings, holidays, autocorrect list, catalogues (services, packages, exercises, inventory, lab tests, diagnoses, outcome measures)
- Patient registration, duplicate handling, directory, record, guardian, allergies
- Enquiries with convert to patient
- Calendar, booking, check-in, episodes, follow-ups list, working hours, leave
- Input validation everywhere
- Billing: service and rate master, patient billing, invoices, discounts, credit notes, payments, advances, refunds, waivers, registration fee, statements, packages and memberships, receivables and ageing, corporate billing, expenses and payables, daily close, billing dashboard, exports

## B. In the plan, owned by a phase (old feature -> v2 phase)
- Vitals (old nursing observations) -> Phase 5
- Assessment, sign-off, amendments -> Phase 5
- Outcome measure tracking, readings, suggestions -> Phase 5 and 9 (needs DB-2B depth)
- Care plan, goals, plan versions, consent, cost estimate (quotation) -> Phase 6
- Manual scheduling worklist (day-of-week picker, editable slot table; no auto-booking on approval) -> Phase 6 and 8
- Sessions, session notes, sign-off, amendments, exercise library, session history, supplies used -> Phase 8
- Home visits (address, travel, check-in and out) -> Phase 8
- Progress review, clinical discharge, financial clearance, follow-ups -> Phase 9
- Bed board, admissions, bed transfer, ward and room set-up, housekeeping state, nursing tasks, shift handover -> Inpatient
- Pharmacy: medicines, suppliers, purchases, prescriptions, counter sales, bill payment, reports -> Pharmacy
- Lab: test catalogue, requests, external referrals, report upload and review -> Lab
- HRMS: employees, attendance check-in and out, leave review, shifts, payroll, performance, training, CSV -> HR
- Reports and Home dashboard -> M-1, M-2, M-3
- Clinic supplies and equipment inventory, usage in sessions -> Phase 8 and Pharmacy and Lab

## C. Was in the old app, added to the plan
1. Printable documents: patient ID card, registration slip, intake form, discharge summary, receipt and statement, prescription, purchase voucher, pharmacy bill, lab requisition, lab report, referral slip, payslip, session note, clinical summary. Rule: every module ships its own print view using the print_* settings. Patient prints in P-2.
2. Patient QR code and public verification page (random token exists). May show diagnosis, never address, phone or allergies. Add revoke and regenerate. P-2.
3. WhatsApp: messaging permission, confirmations (Cloud API templates, webhook statuses, retry, "Open in WhatsApp" manual hand-off, audit). Messaging phase.
4. Document AI intake: upload referral or discharge summary (or paste text), pre-fill registration, staff must review before saving. Last phase.
5. Backup: create, list, download, restore, including a tested restore. Hardening.
6. File upload and storage service with login-protected download and size and type limits. D-1.
7. CSV export and print list: patient directory, outcomes per plan, HR monthly, pharmacy report, revenue register. Each module ships its export.
8. Safe double-click: idempotency helper. Hardening.
9. Health endpoint and deployment (Docker, compose, PostgreSQL, env, timezone). Hardening.
10. Dashboard attention list: sessions awaiting invoice, notes awaiting signature, reviews due, patients who missed 2 or more sessions. M-3 and Home.
11. Workflow stage chip per patient (Awaiting consultation ... Follow-up pending), derived not stored. Phase 9.
12. Patient fields: email, blood group, marital status, priority, referring doctor, referral centre, known conditions. DB-2B.
13. Equipment maintenance: serial number, last service, next service due, status, due-soon list. DB-2B and Lab.
14. Exercise defaults: default sets and reps. DB-2B.
15. Lab test details: sample type, fasting required, turnaround hours; external diagnostic centre catalogue. DB-2B and Lab.
16. Outcome measure depth: body region, side, movement, method; observation status Recorded, Not recorded, Not applicable, Unable to assess, Declined (last two need a reason); measure version; keyword suggestions never auto-create; starter catalogue of 12 measures: NPRS, ROM, MMT (MRC), LEFS, ODI, NDI, QuickDASH, Berg, TUG, 6MWT, PSFS, girth. DB-2B.
17. HR fields: department, employment type, weekly off, allowances, default deductions. DB-2B and HR.
18. Therapy templates: saved session-note templates. DB-2B and Phase 8.

## D. Old app limits that v2 fixes
No refunds, concessions, package balances, encounter-level allocation, bed transfers, variable tariffs, assessment and discharge sign-off, real consent record. Insurance claims remain parked.

## E. Dropped on purpose
"Register anyway" for duplicates; a manager role (approvals are permissions); auto-booking on plan approval (manual allocation instead); discharge with dues and no waiver; typed clinician names; assessment queue worklist; nested sub-modules in the sidebar (v2 has nine fixed items).
