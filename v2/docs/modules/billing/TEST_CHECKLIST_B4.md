# Test checklist for B-4 (expenses, payables, day close, dashboard, exports), by eye

Use the demo database (see v2/docs/DEMO_DATA_README.md) and sign in as admin unless a step says otherwise. All screens are tabs inside Billing.

1. Billing, Expenses, press Categories. Add a category "Demo courier" of type Other. Expected: it appears in the list as Active. Press Deactivate: it shows Inactive and is missing from the category choice when adding an expense.
2. Press Add expense. Fill date, category, vendor, a description and an amount of 12000, then Save as draft. Expected: a new row with status Draft and the amount in rupees.
3. On that row press Approve. Expected: status Approved and Approved by shows your name. Sign in as the finance user and enter an expense: Approve works there too because Finance Manager holds the approval key.
4. Press Pay on the approved expense, pay 5000 in cash. Expected: status Partly paid, Paid 5,000.00 and Owed 7,000.00. Pay 8000: you are told this is more than what is still owed and nothing is saved.
5. Open Billing, Payables. Expected: five ageing cards (Not due, 0 to 30, 31 to 60, 61 to 90, Over 90 days past due) and a total payable that equals the sum of the cards. Filter by one category: the cards and rows change together.
6. Add an expense, then press Cancel on it and give a reason of at least ten characters. Expected: status Cancelled, and the payable total drops by its amount.
7. Billing, Day close. Pick today and press Show this day. Expected: Collected, Refunds paid, Expenses paid and Expected cash in hand cards, a table by payment mode and any open items (draft invoices, pending refunds) shown as notes, not as blockers.
8. Type counted amounts that equal the expected ones except cash, which you make 50 less, then press Check differences. Expected: the cash row shows a difference of minus 50.00 in red and a Reason box appears.
9. Press Close this day without a reason. Expected: a plain message asks for a reason. Add a reason and close. Expected: "The day is closed", the day appears in the history with the difference.
10. Go to Payments, Record payment for today. Expected: refused with "The business day ... is already closed". Try paying an approved expense: the same message appears.
11. In Day close history press Reopen, give a reason and an approver (admin username and password if you are the finance user). Expected: the day is open again, payments work, and the history shows Reopened. Close it again.
12. Press Report on a closed day. Expected: a printable page with the same table, difference, reason and the Closed and Reopened history. Print or save as PDF.
13. Billing, Dashboard. Expected: nine cards (Collected today, Collections, Outstanding dues, Advance held, Refunds, Waivers, Expenses, Payables outstanding, Net cash) and five charts. Press This week, Last month, then Custom dates with a start and end date: cards and charts change together; Outstanding, Advance held and Payables stay as of today.
14. On the dashboard press Open list under Payables outstanding. Expected: you land on the Payables tab, whose total equals the card.
15. On Expenses press Download Excel and open the file in Excel. Expected: the first rows show the centre name, report name, period and generated time, then the column headings, and amounts show two decimals. Open the CSV in Excel too: accents and rupee amounts look right with no strange characters.
16. Sign in as a front desk user (frontdesk1). Expected: no Dashboard, Expenses, Payables or Day close tabs inside Billing.
