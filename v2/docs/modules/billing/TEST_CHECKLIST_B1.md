# Test checklist for B-1 (Billing part 1)

Plain steps for the tester. Run commands in PowerShell from the project root unless told otherwise.

## Set up

1. `git fetch origin`, `git checkout v2/billing-1`, `git pull`.
2. Delete your old dev database: `v2\hospai_v2.db` and any `hospai_v2.db-wal` and `hospai_v2.db-shm`.
3. From `v2\backend`:
   `..\..\.venv\Scripts\python.exe -m alembic upgrade head`
   `..\..\.venv\Scripts\python.exe ..\scripts\bootstrap.py`
   `..\..\.venv\Scripts\python.exe ..\scripts\create_admin.py --username admin --full-name "Test Admin" --password <password>`
4. Start the app: `..\..\.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --port 8010` and open http://127.0.0.1:8010.

## Automatic tests

`.\.venv\Scripts\python.exe -m pytest .\v2\backend\tests -q`. Expected: 6 skipped placeholders are normal and everything else passes. Also `node v2\scripts\check_frontend.js` from `v2` must say "passed".

## By-eye checklist (sign in as admin)

Setting up prices (Billing, Services and rates tab)
- [ ] Add a service "Consultation" (type Consultation, Rs. 1000, category Consultation). It appears in the list with "Standard price" under Price today.
- [ ] Add a service "Therapy session" (type Therapy session, Rs. 800).
- [ ] Open Rates for Consultation and add a rate of Rs. 1200 starting today for one doctor. Price today shows the doctor-specific price only for that doctor's visits.
- [ ] Add the same rate start date twice: you get a clear "already starts on that date" message.
- [ ] Add a rate whose dates overlap an existing closed rate of the same kind: you get an overlap message.
- [ ] A rate row has no Edit or Delete button.

Billing a visit (Billing, Patient billing tab)
- [ ] Register a patient, book an assessment today and check the patient in (Calendar).
- [ ] Search the patient in Patient billing. The visit shows with the catalogue price. A booked-only visit does not show.
- [ ] Tick the visit, press Preview invoice. Totals appear (gross, discount, tax, total). Nothing is saved yet.
- [ ] Choose a 10 percent discount with a reason, Preview again, then Create draft invoice. As admin it goes through.
- [ ] Sign in as a Reception user and repeat with a discount: you are asked for an approver username and password. A wrong password is refused. Admin credentials are accepted.

Invoices (Billing, Invoices tab)
- [ ] The new draft is in the list with status Draft. Open it: items, discount reason and approver, totals.
- [ ] Press Issue invoice. Status becomes Issued; the balance equals the total; due date is shown.
- [ ] An issued invoice has no edit controls.
- [ ] Press Issue credit note for Rs. 250 with a reason. The balance drops by Rs. 250 and the credit note is listed.
- [ ] Press Print view. The same numbers show. Print or Save as PDF works. The menu and top bar do not print.
- [ ] Create another draft and Void it with a reason. It stays in the list as Void and its visit can be billed again.
- [ ] Open the patient record: the Billing card shows the same Dues as the invoice screen.

Permissions
- [ ] A Pharmacist account cannot open Billing. A Finance Manager can see invoices and services but cannot create invoices.

Console
- [ ] Press F12, open Console while doing the steps above: no red errors.
- [ ] The terminal running the app shows no "Traceback" and no lines ending in 500.
