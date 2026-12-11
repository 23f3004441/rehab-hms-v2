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
