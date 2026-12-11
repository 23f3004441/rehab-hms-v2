# KPI definitions

Every KPI states its numerator, denominator, exclusions, status rules, date basis and source, so that the dashboard and the detail report use one calculation. Reports read these definitions; they never recompute money from screens.

## Receivables ageing (B-3)

- **Definition**: the amount still owed on issued invoices, grouped by how many days it is past the invoice due date.
- **Numerator (per bucket)**: sum of `v_invoice_balance.balance_paise` for invoices in the bucket.
- **Denominator**: none for amounts. The share of a bucket is its amount divided by total outstanding.
- **Buckets**: days past due = max(0, report date minus `invoice.due_date`). 0 to 30 (includes invoices not yet due), 31 to 60, 61 to 90, over 90.
- **Included**: invoices with status `issued` and a balance above zero, for patients and for corporate accounts. When the invoice has no due date the issue date is used.
- **Excluded**: draft and void invoices, invoices with a zero or negative balance (fully paid, credited or waived; an overpaid invoice is a refund matter, not a receivable).
- **Net of**: credit notes, waivers, valid payments, applied advance and refunds posted against the invoice (all inside `balance_paise`).
- **Date basis**: the report date in branch time and the invoice due date. Invoice issue date is the fallback.
- **Source**: `v_invoice_balance` joined to `invoice`, `patient`, `corporate_account`. Service: `receivable_service.receivables`.
- **Patient view versus corporate view**: invoices billed to a corporate account (`invoice.corporate_account_id` set) are corporate receivables and are not part of `v_patient_balance.dues_paise`; `v_corporate_balance.outstanding_paise` equals the corporate receivable.

## Package utilisation (B-3)

- **Definition**: how much of the sold session capacity has been delivered.
- **Numerator**: sessions used = sum of `package_session_use.qty` with status `used` (reversed uses do not count).
- **Denominator**: sessions purchased = sum of `package_purchase.sessions_total`.
- **Result**: numerator divided by denominator times 100.
- **Included**: purchases with stored status `active`, `completed`, `expired` or `refunded` whose `valid_from` falls in the period.
- **Excluded**: purchases `pending_payment` (never started) and `cancelled`.
- **Refunded packages**: the unused sessions stay in the denominator so utilisation is not flattered by refunds; reports may also show refunded purchases separately.
- **Date basis**: the purchase activation date (`valid_from`) for the cohort; use date (`used_on`) for sessions in a period.
- **Source**: `v_package_balance` (`sessions_total`, `sessions_used`). Service: `package_service` (never recomputed on screens).
- **Related measures**: expiry exposure is the value of unused sessions on active packages ending within the horizon (`price_paise - consumed_value_paise`); renewal rate is renewed purchases (`renewed_from_id` set) divided by purchases that ended in the period.

## Collection efficiency (B-3)

- **Definition**: how much of what fell due in a period was collected.
- **Numerator**: collections allocated to invoices in the period = sum of `payment_allocation.amount_paise` plus `credit_application.amount_paise` for valid payments dated in the period, less refunds posted against invoices in the period (`refund.invoice_id` set).
- **Denominator**: amount due in the period = sum of net invoice amounts (`total_paise - credit_paise - waived_paise`) for issued invoices whose due date falls in the period, plus the opening receivable at the start of the period.
- **Result**: numerator divided by denominator times 100, shown to one decimal place; blank when the denominator is zero.
- **Excluded**: unallocated advances (not yet applied to an invoice), reversed payments (their allocations are released by the views), draft and void invoices, waived amounts (a waiver lowers the denominator, it is not a collection).
- **Date basis**: payment `business_date` for the numerator; invoice `due_date` for the denominator. Not the invoice date.
- **Segments**: patient billed and corporate billed are reported separately because credit periods differ.
- **Source**: `v_invoice_balance`, `payment`, `payment_allocation`, `credit_application`, `refund`. Service: reports module (M-2) over the same views.

## Billing dashboard (B-4)

All dashboard figures are read by `dashboard_service` from the views and base tables. The screen does not add anything up. The period (today, this week from Monday, this month, last month, custom up to one year) changes the period figures. Point-in-time figures are always as of today.

- **Collections (period)**: sum of `payment.amount_paise` where `status = 'valid'` and `business_date` is in the period. Includes advance deposits and corporate payments, excludes reversed payments.
- **Collected today**: the same measure for today, whatever period is chosen.
- **Outstanding dues (point in time)**: sum of `v_invoice_balance.balance_paise` for issued invoices with a balance above zero, patients and corporate accounts together. It equals the receivables total and `/api/billing/summary`.
- **Advance held (point in time)**: sum of `v_patient_balance.advance_held_paise`.
- **Refunds (period)**: sum of `refund.amount_paise` whose `refunded_at` falls on a branch-local date in the period.
- **Waivers (period)**: sum of `invoice_waiver.amount_paise` whose `waived_at` falls in the period.
- **Expenses (period)**: sum of `v_expense_balance.total_paise` for approved expenses whose `expense_date` is in the period. Draft and cancelled expenses are excluded.
- **Payables outstanding (point in time)**: sum of `v_expense_balance.outstanding_paise` for approved expenses.
- **Net cash (period)**: collections minus refunds minus expense payments (`expense_payment.amount_paise`, valid, `business_date` in the period), all payment modes.
- **Top services**: sum of `invoice_line.line_total_paise` by line description for issued invoices issued in the period, five highest.
- **Ageing chart**: the receivables buckets, as of today. **Receivables vs payables**: outstanding dues against payables outstanding.

## Payables ageing (B-4)

- **Population**: approved expenses with `v_expense_balance.outstanding_paise > 0`. Draft and cancelled expenses are excluded.
- **Days past due**: today minus the due date, or minus the expense date when there is no due date.
- **Buckets**: not due (0 or fewer days past due), 0 to 30, 31 to 60, 61 to 90, over 90 days past due. Bucket totals are the sum of the view outstanding amounts.
- **Payment state** (not stored): approved with nothing paid, partly paid, paid. Derived from `v_expense_balance`.

## Daily cash close (B-4)

- **Expected by mode**: for each payment mode, valid payments on the business date. For cash only, expected also subtracts cash refunds paid out and cash expense payments that day. Refunds and expense payments made by UPI, card, cheque or bank come out of the bank, so they are listed but do not reduce that mode's expected amount.
- **Expected cash in hand**: opening cash (default: cash counted at the last closed day) plus cash collected, minus cash refunds, minus cash expense payments.
- **Difference**: counted minus expected, per mode. The total difference is the sum over modes. `day_close.variance_paise` holds the cash difference; per-mode detail is in `snapshot_json`.
