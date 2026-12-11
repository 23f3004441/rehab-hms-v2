# Test checklist for B-2 (payments, receipts, refunds, waivers, registration fee, statement)

Follow this by eye. Each line is: what to click, then what you should see. Use a fresh database (steps 1 to 4 of `TEST_CHECKLIST_B1.md`), start the app and sign in as admin. Have these ready from B-1: a Consultation service at Rs. 1000, a patient with an arrived assessment, and an issued invoice for Rs. 1000.

Setup for fees: Billing, Services and rates, Add service "Registration fee", type "Registration fee", Rs. 200.
Make three users: a Reception user, a Finance Manager user and admin (Admin area, Staff).

## Payments
1. Billing, Invoices, open the issued invoice, press Record payment. See the form listing the invoice with its balance.
2. Type 400, mode Cash, press Record payment. See "Payment recorded. Receipt RC-...". The invoice shows Paid 400 and Balance 600, status Partially paid, and a Payments table with one row.
3. Record 600 by UPI with no reference. See a message asking for the reference. Add a reference and record. Invoice becomes Paid and balance is 0.
4. Try to record more than the balance on a new invoice. See a clear message that a payment cannot be above the balance and nothing is saved.
5. Billing, Payments tab. See both receipts. Try the filters (status, mode, type, dates, search). The list narrows each time.

## Advance
6. Billing, Payments, Record payment, choose a patient, type "Advance", 500 Cash. Receipt created. The patient account shows Advance held 500.
7. Open an invoice with a balance, press Apply advance, apply 300. Invoice balance falls by 300 and Advance held shows 200.

## Receipts
8. Payments tab, press Receipt on a row. See the receipt with number, patient, mode, amount and the invoice it was applied to. Press Print receipt. The browser print dialog opens. Come back and open the receipt again: it now says "Duplicate copy".

## Reversal
9. Sign in as Reception. Payments tab, press Reverse on a payment, enter a reason. See a box asking for an approver. Enter a wrong password: refused. Enter admin's username and password: payment shows Reversed, the invoice owes the money again, and its receipt shows CANCELLED.
10. Sign in as admin. Reverse another payment with a reason. It works without asking for approver details.
11. Enter a wrong approver password 5 times. On the next try (even with the right password) you are told to wait about 10 minutes.

## Refunds
12. Refunds tab, Request refund, choose the patient with the advance, pick the advance, 100, Cash, a reason. A row appears as "Waiting for approval".
13. As admin press Approve, then Pay out (Cash). Status becomes "Paid out" and the account shows Advance held reduced by 100. Press Receipt and see the refund receipt.
14. Try to request more than the refundable amount: you are told the limit.

## Waivers
15. Invoice with a balance, press Waive amount, 100, reason "Management concession". As Reception you are asked for an approver; with admin credentials it works. The invoice shows a Waived line and the balance is reduced. The waiver is listed separately from discounts and credit notes.

## Registration fee
16. Open a new patient's record. See the Registration fee card with status Not charged, and a Billing card. Press Bill to account: status becomes Due and a "Registration fee due" chip shows by the patient name.
17. For another new patient press Collect now, choose Cash. Status becomes Paid and a receipt exists. Pressing Collect again is not offered.
18. For a third patient press Waive, give a reason, approver details when asked. Status becomes Waived.
19. Admin, Settings: turn on "Unpaid registration fee blocks booking". Try to book an appointment for a patient with a Due fee: you are told to collect or waive first. Turn the setting off and booking works.
20. Calendar, Book appointment, choose a patient with a Due fee: the drawer shows "Registration fee due for this patient".

## Manual line
21. Create a draft invoice (Patient billing). As a Finance Manager open the draft, press Add manual line (description, quantity, rate, reason). The line and totals appear. As Reception the button is not shown. On an issued invoice the button is not shown.

## Account and statement
22. Billing, Patients account (button "Account and statement" on Patient billing, or "Patient account" on an invoice). See totals, net balance, invoices, payments, credit notes, waivers, refunds.
23. In Statement choose dates and press Show statement. See Opening balance, rows with debit, credit and running balance, and Closing balance. The closing balance equals Dues minus Advance held.
24. Press Print statement: same numbers on a printable page. Press Download CSV: a file opens in Excel with the same rows.

## Same number everywhere
25. For one patient compare: invoice balance, Invoices list balance, account Dues, statement Closing balance plus advance. They match after each of: a payment, an advance applied, a refund, a waiver and a reversal.

## Closed day
26. After a day close exists for today (Finance team), recording a payment shows "The business day ... is already closed" and nothing is saved.

## Console
27. Press F12, Console tab, while doing the above: no red errors. The terminal running the app shows no "Traceback" and no lines ending in 500.

## Registration fee prompt after saving a patient
28. Admin, Billing, Services: make sure a Registration fee service has a price. As Reception, Register patient and save. A "Registration fee" window opens with the patient name and code, the fee amount and the status "Not charged". Press Skip for now: the patient record opens and its fee card still works.
29. Register another patient. Press Collect now, choose a payment mode (a non-cash mode asks for a reference), press Collect fee. You see the receipt number with Print receipt and Continue. Press Continue: the record shows the fee as Paid. Press Collect fee twice quickly on another patient: only one receipt exists.
30. Register a patient and press Bill to account: the record opens with the Registration fee "Due" chip. Register another, press Waive, choose a reason; as a user without the approval key you are asked for an approver username and password.
31. Press Escape in the window: same as Skip for now. Remove the Registration fee price (or deactivate the service) and register a patient: the window says an administrator must set the fee, with one Continue button. Sign in as a user without billing access: no window, the patient is saved as before.
