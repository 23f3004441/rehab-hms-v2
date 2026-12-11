# Test checklist for B-3 (packages, receivables and ageing, corporate accounts)

Follow this by eye. Each line is: what to click, then what you should see. Use a fresh database (steps 1 to 4 of `TEST_CHECKLIST_B1.md`), start the app and sign in as admin.

Setup: Billing, Services and rates: add "Consultation" (type Consultation, Rs. 1000) and "Therapy session" (type Therapy session, Rs. 800). Register two patients. Make a Reception user and a Finance Manager user (Admin, Staff).

## Packages
1. Billing, Packages tab, Add package. Name "Rehab 5", type Fixed sessions, Rs. 4000, 5 sessions, valid 60 days, tick "Therapy session". Save. See it in the catalogue with "Sold 0".
2. Add a "Monthly plan" of type Monthly membership, Rs. 3000, 8 sessions in each period. See "30 days" as its length without typing it.
3. Try to save a fixed package without the number of sessions: a clear message appears.
4. Sell a package: press Sell a package, pick patient one, pick "Rehab 5", keep "Issue the invoice now" ticked. You land on the package page: status Active, 5 sessions left, valid until 60 days from today. Money panel shows Billed Rs. 4000, Collected 0, Receivable Rs. 4000.
5. Press Open invoice. Record a payment of Rs. 1500. Back on the package page Collected shows Rs. 1500 and Receivable Rs. 2500.
6. Sell another package but untick "Issue the invoice now". Status shows "Waiting for invoice". Open its invoice and press Issue invoice: the package becomes Active.

## Sessions
7. Calendar: book an assessment for patient one today, check them in. (Therapy sessions are covered by the package; the assessment is billed normally.) For a covered session, open the appointment in the Calendar and press "Mark visit completed". On the package page "Sessions used" goes from 0 to 1, a row appears under Sessions, and the visit is NOT in Billing, Patient billing as something to bill.
8. On a session row press Reverse, enter a reason. As Reception you are asked for approver details; admin credentials work. The session returns (used goes down by one) and the visit now appears in Patient billing as billable.
9. Open the patient record: the Package card shows sessions left and expiry. Open the booking drawer for that patient: a line shows "Package: N sessions left, next expiry ...".

## Expiry, renewal, refund
10. For a package whose end date has passed (ask your developer to move the clock, or use an old test package) the status shows Expired and it no longer covers visits.
11. On an Active or Expired package press Renew. A new package appears marked "Renewal of ..." waiting for its invoice. Pressing Renew again is refused.
12. On a paid package with unused sessions press Refund unused sessions, enter a reason. See a credit note on its invoice for the unused sessions at the package rate (price divided by sessions times unused). If money had been paid above what remains owed, a refund request appears in Billing, Refunds. Approve and pay it out: the invoice balance is 0 and the package shows Refunded.

## Receivables and ageing
13. Billing, Receivables tab. See Total outstanding and four boxes: 0 to 30, 31 to 60, 61 to 90, Over 90 days, each with a count and amount. The list shows each unpaid invoice with due date, days overdue and balance.
14. Filter by ageing, by Patients only, by Corporate only, by department, and search a patient name. The list and boxes narrow. Press Download CSV: the file lists the same invoices and ends with the same total.
15. Press Follow-up on an invoice. Log: Phone call, result "Promised to pay", promised date (a future date), promised amount, and what happened. Save. The history shows the entry and the list shows "Promised to pay" under Last follow-up.
16. Try a promised amount above the balance, or a promise without a date: a clear message appears.
17. At the bottom, "Follow-ups overdue", "Promised to pay today" and "Broken promises" lists show invoices as their dates pass.

## Corporate accounts
18. Billing, Corporate tab, Add corporate account: name "Acme Ltd", credit period 15 days. See it in the list with zero balances.
19. Open it. Add contracted rate: Therapy session Rs. 700 from today. See the standard price Rs. 800 next to it.
20. Link a patient: press Link a patient and pick patient two.
21. Patient billing for patient two: the visit shows price Rs. 700 ("Contracted rate"). Create and issue the invoice. Open it: it says billed to Acme Ltd and the due date is 15 days after the issue date. Do the same for a second visit.
22. Patient two's own account (Patient account screen) shows Dues Rs. 0: corporate invoices are not the patient's dues. The corporate account shows Outstanding Rs. 1400.
23. Try to record a patient payment on the corporate invoice: refused with a message to use the corporate account.
24. On the account press Record payment, enter Rs. 1000 and the mode, give amounts for the invoices. Outstanding falls to Rs. 400. Reverse that payment (Reception needs an approver) and the outstanding returns to Rs. 1400.
25. Press Consolidate invoices, pick this month. A consolidated invoice appears listing both invoices. Press Issue, then Record payment of Rs. 1000: it is applied to the oldest invoice first. Balance shows Rs. 400.
26. Print or save as PDF shows the letterhead, the invoices and totals. Download CSV has the same rows.
27. Press Print statement on the account: opening balance, rows, closing balance Rs. 400 (the same as Outstanding).

## Same number everywhere
28. For one patient and for the corporate account compare: the invoice balance, the Receivables list, the account or corporate Outstanding, the statement closing balance, and (for a patient) Dues on the patient record. They match.

## Console
29. Press F12, Console tab, while doing the above: no red errors. The terminal running the app shows no "Traceback" and no lines ending in 500.
