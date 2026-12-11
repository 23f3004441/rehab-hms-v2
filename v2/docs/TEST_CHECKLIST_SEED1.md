# Test checklist for SEED-1 (demo data), by eye

Start the app on the demo database first (see DEMO_DATA_README.md). Sign in as admin unless a step says otherwise. Use the medium or large data for the ageing steps.

1. Open the home page, sign in as admin. You land on the app with no error banner. Expected: the menu shows Patients, Calendar and Billing.
2. Patients, Patient directory. Expected: a list of patients with codes and fake phone numbers starting 9000. Open one: the record loads with a Registration fee card.
3. Open three different patient records. Expected: the fee status shows a mix of Paid, Due, Waived and Not charged.
4. Calendar, Week view. Expected: visits in the last weeks and the next 7 days, with booked, arrived, completed, cancelled and no show states and no overlaps for one doctor.
5. Calendar, Today. Expected: today's queue shows booked and arrived patients, and nothing is shown as completed before its time.
6. Billing, Invoices. Expected: invoices in draft or issued state with balances. Open one with a discount: the discount reason and approver are shown. The invoice list balance equals the balance on the invoice page.
7. Billing, Patients account for a patient with a part payment. Expected: Billed, Paid and Dues add up, and the statement closing balance matches Dues minus any advance.
8. Billing, Packages. Expected: several packages sold. One has only 1 session left. Open it: sessions used match the completed visits listed, and a completed package visit is not on the Billable items list.
9. Billing, Receivables. Expected: balances spread over 0 to 30, 31 to 60 and 61 to 90 days (medium and large). Worklists show promises due today and some overdue.
10. Billing, Corporate accounts. Expected: two accounts. Open one: contracted rates, linked patients, invoices and a consolidated invoice. Corporate bills do not appear in any patient's dues.
11. Billing, Refunds. Expected: one processed refund, one approved, and two waiting for a decision. Open the waiting one: it shows the amount and reason.
12. Open an invoice that has a waiver. Expected: a waived amount line with a reason, and the balance already reduced. Then register a new patient: the Registration fee window opens with the fee amount from the price list.
