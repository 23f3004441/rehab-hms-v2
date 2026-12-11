# HosPAI Rehab v2 Canonical Data Model

- **Schema version**: Alembic head `0013_finance_mis_schema` (sections 3A to 3I below describe the schema as of `0010`; section 3J lists every DB-2A addition made by `0011` to `0013`)
- **Totals**: 116 tables across 9 domains plus DB-2A finance and MIS (section 3J), 10 SQL views, 2 append-only triggers on `audit_log`.
- **Conventions**: Integer `id` PKs (except `staff_branch` composite PK and `code_counter` prefix PK); human codes via `code_counter` (`next_code`); integer `_paise` money; UTC timezone-aware timestamps; `ON DELETE RESTRICT` everywhere; no hard deletes on clinical/financial/audit data; PostgreSQL-compatible partial unique indexes (`sqlite_where` + `postgresql_where`).

## Section 4: Rule Enforcement Matrix

### Database-Enforced Rules (19 Core DB Rules + Identity Gate + DB-2A rules 21 to 44)

| # | Rule | Enforcement Mechanism | Table(s) / Target | Pytest Test Name |
|---|---|---|---|---|
| 1 | Foreign keys on (`ON DELETE RESTRICT`, WAL, busy timeout) | Engine connect hook (`PRAGMA foreign_keys=ON`) + FK `ondelete="RESTRICT"` | All referencing tables | `test_rule_foreign_keys_on_and_sqlite_pragmas` |
| 2 | Unique patient ID per ID type | Partial unique index `uq_patient_id_type_norm` (`WHERE id_number_norm IS NOT NULL`) | `patient` | `test_rule_unique_patient_id_per_id_type` |
| 3 | Unique `dedupe_key` | Partial unique index `uq_patient_dedupe_key` (`WHERE dedupe_key IS NOT NULL`) | `patient` | `test_rule_unique_dedupe_key` |
| 4 | Aadhaar 12 digits | `CHECK` constraint `ck_patient_aadhaar_12_digits` (`length = 12` & ASCII digits 1..12) | `patient` | `test_rule_aadhaar_12_digits` |
| 5 | `audit_log` append only | Triggers `tr_audit_log_no_update` and `tr_audit_log_no_delete` (SQLite & PG) | `audit_log` | `test_rule_audit_log_append_only` |
| 6 | One occupant per bed | Partial unique index `uq_bed_assignment_open_bed` (`WHERE to_at IS NULL`) | `bed_assignment` | `test_rule_one_occupant_per_bed` |
| 7 | One open bed per admission | Partial unique index `uq_bed_assignment_open_admission` (`WHERE to_at IS NULL`) | `bed_assignment` | `test_rule_one_open_bed_per_admission` |
| 8 | One current care plan version | Partial unique index `uq_care_plan_version_current` (`WHERE is_current`) | `care_plan_version` | `test_rule_one_current_care_plan_version` |
| 9 | One signed assessment per appointment | Partial unique index `uq_assessment_signed_per_appointment` (`WHERE status = 'signed'`) | `assessment` | `test_rule_one_signed_assessment_per_appointment` |
| 10 | One session per appointment | Unique constraint `uq_session_appointment_id` | `session` | `test_rule_one_session_per_appointment` |
| 11 | No double charge per source | Partial unique index `uq_invoice_line_source_once` (`WHERE source_id IS NOT NULL`) | `invoice_line` | `test_rule_no_double_charge_per_source` |
| 12 | Money never negative | `CHECK (_paise >= 0)` on all non-signed money columns (`variance_paise` exempt) | Monetary tables | `test_rule_money_never_negative` |
| 13 | Payment, allocation, refund and credit amounts above zero | `CHECK (amount_paise > 0)` | `payment`, `payment_allocation`, `refund`, `credit_application` | `test_rule_payment_allocation_refund_credit_above_zero` |
| 14 | Unique `episode_no` per patient | Unique constraint `uq_episode_patient_id_episode_no` | `episode` | `test_rule_unique_episode_no_per_patient` |
| 15 | Unique branch and `business_date` for day close | Unique constraint `uq_day_close_branch_date` | `day_close` | `test_rule_unique_branch_business_date_day_close` |
| 16 | Refund has an approver | `NOT NULL` FK `approved_by_staff_id -> staff.id` | `refund` | `test_rule_refund_has_approver` |
| 17 | Waiver has a reason and an approver | `NOT NULL` `reason` + `CHECK (length(trim(reason)) > 0)` + `NOT NULL` FK `approved_by_staff_id` | `dues_waiver` | `test_rule_waiver_has_reason_and_approver` |
| 18 | Unique `qr_token` | Unique constraint `uq_patient_qr_token` + `CHECK (length(qr_token) >= 32)` | `patient` | `test_rule_unique_qr_token` |
| 19 | One active service price per branch, kind and ward type | Partial unique indexes `uq_service_item_active_no_ward` & `uq_service_item_active_with_ward` + bed-day CHECK | `service_item` | `test_rule_one_active_service_price_per_branch_kind_ward` |
| 20 | Patient identity or child guardian dedupe required | `CHECK (id_number_norm IS NOT NULL OR (no_id_basis IS NOT NULL AND dedupe_key IS NOT NULL))` | `patient` | `test_rule_patient_identity_required` |
| 21 | One department name per branch | Unique constraint `uq_department_branch_id_name` | `department` | `test_s1_department_unique_name_per_branch` |
| 22 | Service session length above zero when set | `CHECK (session_minutes IS NULL OR session_minutes > 0)` | `service_item` | `test_s2_service_item_session_minutes_positive` |
| 23 | Rate end date not before start date; price not negative | `CHECK (effective_to IS NULL OR effective_to >= effective_from)` + `CHECK (price_paise >= 0)` | `service_rate`, `corporate_rate` | `test_s2_service_rate_effective_dates`, `test_s8_corporate_account_and_rate_rules` |
| 24 | One rate per service, scope and start date | Unique constraint `uq_service_rate_scope_effective` (`service_item_id, branch_id, department_id, therapist_staff_id, effective_from`; SQLite and PostgreSQL treat NULL scope columns as distinct, so the service layer must also refuse duplicate open-scope rows) | `service_rate` | `test_s2_service_rate_unique_scope_and_start` |
| 25 | A discount needs a reason | `CHECK (discount_paise = 0 OR (discount_reason_value IS NOT NULL AND length(trim(discount_reason_value)) > 0))` | `invoice_line` | `test_s3_discount_reason_required_when_discount_given` |
| 26 | A line discount stays within the line value | `CHECK (discount_paise >= 0 AND discount_paise <= qty * unit_price_paise)` | `invoice_line` | `test_s3_discount_cannot_exceed_line_value` |
| 27 | Discount type is percent or fixed; old rows stay valid | `CHECK` enum on `discount_type` + `discount_paise` default 0 | `invoice_line` | `test_s3_discount_type_enum_and_existing_defaults` |
| 28 | A credit note has an approver | `NOT NULL` FK `approved_by_staff_id -> staff.id` | `credit_note` | `test_s4_credit_note_requires_approver` |
| 29 | Credit note amount above zero, valid kind and status, reason 10 to 500 characters | `CHECK (amount_paise > 0)`, enum checks, `CHECK (length(trim(reason)) BETWEEN 10 AND 500)` | `credit_note` | `test_s4_credit_note_amount_kind_status_and_reason_length` |
| 30 | A payment belongs to a patient or a corporate account | `CHECK (patient_id IS NOT NULL OR corporate_account_id IS NOT NULL)` | `payment` | `test_s5_payment_needs_patient_or_corporate_account` |
| 31 | A membership package has a period | `CHECK (kind != 'membership' OR period IS NOT NULL)` + kind and period enum checks | `package` | `test_s6_membership_requires_period` |
| 32 | Package purchase has sessions above zero and a valid date range | `CHECK (sessions_total > 0)`, `CHECK (valid_to >= valid_from)`, status enum | `package_purchase` | `test_s6_package_purchase_rules` |
| 33 | A session is covered by a package once | Unique constraint `uq_package_session_use_appointment_id` + `CHECK (qty > 0)` + status enum | `package_session_use` | `test_s6_package_session_use_unique_per_appointment` |
| 34 | Receivable follow-up channel and status are from the allowed lists | Enum `CHECK`s | `receivable_followup` | `test_s7_receivable_followup_enums` |
| 35 | Corporate credit period not negative; status is active or inactive | `CHECK (credit_period_days >= 0)` + status enum | `corporate_account` | `test_s8_corporate_account_and_rate_rules` |
| 36 | An invoice is in at most one consolidated invoice; period ends after it starts | Unique constraint `uq_consolidated_invoice_item_invoice_id` + `CHECK (period_to >= period_from)` | `consolidated_invoice_item`, `consolidated_invoice` | `test_s8_one_consolidated_item_per_invoice` |
| 37 | Expense category name unique per branch; kind from the allowed list | Unique constraint `uq_expense_category_branch_id_name` + enum `CHECK` | `expense_category` | `test_s9_expense_category_rules` |
| 38 | Expense amount and tax not negative; status and payee type from the allowed lists | `CHECK (amount_paise >= 0)`, `CHECK (tax_paise >= 0)`, enum checks | `expense` | `test_s9_expense_amount_tax_status_and_payee` |
| 39 | Expense payment above zero; status valid or reversed | `CHECK (amount_paise > 0)` + status enum | `expense_payment` | `test_s9_expense_payment_amount_positive_and_status` |
| 40 | Opening cash not negative | `CHECK (opening_cash_paise >= 0)` | `day_close` | `test_s10_day_close_opening_cash_and_approval` |
| 41 | Feedback rating is 1 to 5 | `CHECK (rating BETWEEN 1 AND 5)` | `patient_feedback` | `test_s11_feedback_rating_range` |
| 42 | Complaint status from the allowed list | Enum `CHECK` | `complaint` | `test_s11_complaint_status_and_optional_patient` |
| 43 | Enquiry status stays within the allowed list (existing `follow_up` kept) | Enum `CHECK` | `enquiry` | `test_s12_enquiry_campaign_date_notes_and_status` |
| 44 | Treatment end not before start; reschedule count not negative | `CHECK (ended_at IS NULL OR started_at IS NULL OR ended_at >= started_at)` + `CHECK (reschedule_count >= 0)` | `appointment` | `test_s13_appointment_timing_and_reschedule_count_rules` |

### Service-Layer Rules (Documented Now, Built & Tested in Service Layer Later)

| # | Rule | Planned Enforcement Layer | Test Status |
|---|---|---|---|
| S1 | Payment cannot exceed what is due unless `kind = 'advance_deposit'` | Billing service (`payment` creation vs `v_patient_balance`) | Deferred to service phase |
| S2 | Allocation cannot exceed invoice balance | Billing service (`payment_allocation` creation vs `v_invoice_balance`) | Deferred to service phase |
| S3 | Payments blocked on a closed business date | Billing service (check `day_close.status = 'closed'` for `(branch_id, business_date)`) | Deferred to service phase |
| S4 | Care plan activation needs consent not revoked and quotation accepted | Care plan service (`care_plan` transition to `active`) | Deferred to service phase |
| S5 | Discharge needs zero dues or a waiver | Discharge service (`v_patient_balance.dues_paise = 0` or `dues_waiver`) | Deferred to service phase |
| S6 | Discounts above the limit need an approver | Care plan pricing service (`discount_approved_by_staff_id` + `approve.discount`) | Deferred to service phase |
| S7 | Signed records are changed only through amendments | Assessment/Session services (`assessment_amendment`, `session_amendment`) | Deferred to service phase |
| S8 | Stock cannot go negative | Pharmacy/Inventory service inside transaction using `v_stock_on_hand` | Deferred to service phase |
| S9 | Appointment overlap per staff and per patient | Scheduling service interval overlap query inside transaction | Deferred to service phase |
| S10 | The last active admin cannot be deactivated | Admin/Staff service (count active `Admin` staff before deactivation) | Deferred to service phase |
| S11 | Child without ID needs a guardian and must be under 18 at registration | Patient registration service (age check + `patient_guardian` insert) | Deferred to service phase |
| S12 | Episode reopen follows `episode_window_days` | Episode service (compare days since close vs `setting.episode_window_days`) | Deferred to service phase |
| S13 | Rate resolution: on the service date the most specific effective `service_rate` wins in the order therapist, department, branch, then `service_item.price_paise` (standard price); a `corporate_rate` overrides when the invoice is billed to a corporate account | Billing service (to be built) | Deferred to service phase |
| S14 | Posted financial rows (`invoice`, `invoice_line`, `credit_note`, `payment`, `payment_allocation`, `credit_application`, `refund`, `expense`, `expense_payment`, `day_close`) are never deleted; corrections are voids, credit notes or reversals | Billing service and absence of delete endpoints | Deferred to service phase |
| S15 | A session covered by a package (`package_session_use.status = 'used'`) never also produces a `session` invoice line | Billing service (package consumption) | Deferred to service phase |
| S16 | Expected cash = opening cash + cash collected - cash refunds - cash expenses; variance = counted - expected | Day close service (`day_close.snapshot_json` records the inputs) | Deferred to service phase |
| S17 | Discounts need an approver unless within `discount_approval_threshold_percent`; refunds follow `refund_requires_approval` | Billing service (settings plus `approve.discount`, `approve.refund`) | Deferred to service phase |
| S18 | Ageing buckets for receivables and payables are computed in Python with dialect-safe date arithmetic, never in a view | Reports service | Deferred to service phase |
| S19 | Satisfaction (`patient_feedback`, `complaint`) and clinical outcomes (`outcome_measure`, `progress_review`) are separate measures and never merged | Reports service | Deferred to service phase |
| S20 | `appointment.reschedule_count` increments by one in the single reschedule path (`calendar_service.reschedule_appointment`) inside the reschedule transaction | Calendar service | Built and tested: `test_s13_reschedule_increments_count_via_service` |

## Section 6: Canonical SQL Views

| View | Columns | Source Formula | Verification Test |
|---|---|---|---|
| `v_invoice_balance` | `invoice_id`, `total_paise`, `paid_paise`, `balance_paise`, `credit_paise` | Sum of `invoice_line.line_total_paise`; `paid_paise` = valid `payment_allocation` + valid `credit_application` (reversed payments excluded); `credit_paise` = issued `credit_note` (void notes excluded); `balance_paise = total - credit - paid` | `test_views_invoice_patient_and_payment_balances`, `test_s16_invoice_balance_with_credit_note_and_reversed_payment` |
| `v_patient_balance` | `patient_id`, `dues_paise`, `advance_held_paise` | Sum of `v_invoice_balance.balance_paise` for `issued` invoices (so credit notes reduce dues); valid `advance_deposit` minus credit apps minus refunds | `test_views_invoice_patient_and_payment_balances`, `test_s16_patient_balance_consistent_with_invoice_balance` |
| `v_payment_unallocated` | `payment_id`, `unallocated_paise` | Valid `payment.amount_paise` minus allocations, credit applications, and refunds referencing payment (`0` if reversed) | `test_views_invoice_patient_and_payment_balances` |
| `v_stock_on_hand` | `item_id`, `batch_id`, `qty_on_hand` | `SUM(stock_movement.qty_delta)` grouped by `(item_id, batch_id)` over `stock_batch` | `test_view_stock_on_hand` |
| `v_bed_state` | `bed_id`, `is_occupied`, `admission_id`, `patient_id` | Open `bed_assignment` (`to_at IS NULL`) joined to `admission` | `test_view_bed_state` |
| `v_plan_progress` | `care_plan_id`, `sessions_total`, `sessions_done`, `sessions_remaining` | Current `care_plan_version.sessions_total` minus count of `signed` `session` rows | `test_views_plan_progress_and_goal_summary` |
| `v_goal_summary` | `episode_id`, `goals_total`, `goals_met` | Total `goal` count and count with `status = 'met'` per episode | `test_views_plan_progress_and_goal_summary` |
| `v_package_balance` | `purchase_id`, `sessions_total`, `sessions_used`, `sessions_remaining` | `package_purchase.sessions_total` minus sum of `package_session_use.qty` with `status = 'used'` (floored at 0) | `test_s16_package_balance` |
| `v_expense_balance` | `expense_id`, `total_paise`, `paid_paise`, `outstanding_paise` | `total = amount_paise + tax_paise`; `paid` = `expense_payment` with `status = 'valid'` (reversed excluded) | `test_s16_expense_balance_excludes_reversed_payments` |
| `v_corporate_balance` | `corporate_account_id`, `billed_paise`, `paid_paise`, `outstanding_paise` | Over `issued` invoices with that `corporate_account_id`: billed = total minus credit, paid and outstanding from `v_invoice_balance` | `test_s16_corporate_balance` |

The existing views `v_invoice_balance`, `v_patient_balance` and `v_payment_unallocated` were dropped and recreated by `0013` (SQLite table rebuilds need dependent views dropped); existing column names are unchanged, `credit_paise` is the only added column. `v_payment_unallocated` is recreated byte for byte as in `0010`.

## 3A. Foundation (17 tables)

```mermaid
erDiagram
    audit_log {
        INTEGER id PK
        DATETIME at
        INTEGER staff_id FK
        INTEGER user_account_id FK
        INTEGER branch_id FK
        TEXT action
        TEXT entity_type
        INTEGER entity_id
        INTEGER patient_id FK
        INTEGER episode_id FK
        JSON before_json
        JSON after_json
        TEXT reason
        TEXT ip
    }
    auth_session {
        INTEGER id PK
        INTEGER user_account_id FK
        TEXT token_hash
        DATETIME issued_at
        DATETIME expires_at
        DATETIME revoked_at
        INTEGER revoked_by_staff_id FK
        TEXT ip
        TEXT user_agent
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    autocorrect_entry {
        INTEGER id PK
        INTEGER branch_id FK
        TEXT typed
        TEXT replacement
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    branch {
        INTEGER id PK
        TEXT code
        TEXT name
        TEXT address
        TEXT phone
        TEXT email
        TEXT timezone
        BOOLEAN is_active
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    code_counter {
        TEXT prefix PK
        INTEGER next_value
    }
    document {
        INTEGER id PK
        INTEGER patient_id FK
        INTEGER episode_id FK
        TEXT kind
        TEXT filename
        TEXT mime
        INTEGER size_bytes
        TEXT storage_key
        TEXT sha256
        INTEGER uploaded_by_staff_id FK
        DATETIME uploaded_at
        BOOLEAN is_active
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    holiday {
        INTEGER id PK
        INTEGER branch_id FK
        DATE holiday_date
        TEXT name
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    notification {
        INTEGER id PK
        INTEGER staff_id FK
        TEXT kind
        TEXT title
        TEXT body
        TEXT entity_type
        INTEGER entity_id
        DATETIME created_at
        DATETIME read_at
    }
    permission {
        INTEGER id PK
        TEXT key
        TEXT area
        TEXT label
        TEXT kind
        TEXT max_level
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    ref_item {
        INTEGER id PK
        TEXT list_key
        TEXT value
        TEXT label
        INTEGER sort_order
        BOOLEAN is_active
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    role {
        INTEGER id PK
        TEXT name
        TEXT description
        BOOLEAN is_system
        BOOLEAN is_active
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    role_permission {
        INTEGER id PK
        INTEGER role_id FK
        INTEGER permission_id FK
        TEXT level
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    setting {
        INTEGER id PK
        INTEGER branch_id FK
        TEXT key
        JSON value_json
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    staff {
        INTEGER id PK
        TEXT code
        TEXT full_name
        TEXT phone
        TEXT email
        TEXT designation
        TEXT registration_no
        DATE joined_on
        TEXT status
        DATETIME deactivated_at
        TEXT deactivated_reason
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    staff_branch {
        INTEGER staff_id PK
        INTEGER branch_id PK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    staff_role {
        INTEGER id PK
        INTEGER staff_id FK
        INTEGER role_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    user_account {
        INTEGER id PK
        INTEGER staff_id FK
        TEXT username
        TEXT password_hash
        BOOLEAN is_active
        BOOLEAN must_change_password
        DATETIME last_login_at
        INTEGER failed_attempts
        DATETIME locked_until
        DATETIME password_changed_at
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    branch ||--o{ audit_log : references
    branch ||--o{ autocorrect_entry : references
    branch ||--o{ holiday : references
    branch ||--o{ setting : references
    branch ||--o{ staff_branch : references
    permission ||--o{ role_permission : references
    role ||--o{ role_permission : references
    role ||--o{ staff_role : references
    staff ||--o{ audit_log : references
    staff ||--o{ auth_session : references
    staff ||--o{ autocorrect_entry : references
    staff ||--o{ branch : references
    staff ||--o{ document : references
    staff ||--o{ holiday : references
    staff ||--o{ notification : references
    staff ||--o{ permission : references
    staff ||--o{ ref_item : references
    staff ||--o{ role : references
    staff ||--o{ role_permission : references
    staff ||--o{ setting : references
    staff ||--o{ staff_branch : references
    staff ||--o{ staff_role : references
    staff ||--o{ user_account : references
    user_account ||--o{ audit_log : references
    user_account ||--o{ auth_session : references
```

### `audit_log`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `at` | `DATETIME` | NO | server_default | - |
| `staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `user_account_id` | `INTEGER` | YES | - | FK `user_account.id` ON DELETE RESTRICT |
| `branch_id` | `INTEGER` | YES | - | FK `branch.id` ON DELETE RESTRICT |
| `action` | `TEXT` | NO | - | - |
| `entity_type` | `TEXT` | NO | - | - |
| `entity_id` | `INTEGER` | YES | - | - |
| `patient_id` | `INTEGER` | YES | - | FK `patient.id` ON DELETE RESTRICT |
| `episode_id` | `INTEGER` | YES | - | FK `episode.id` ON DELETE RESTRICT |
| `before_json` | `JSON` | YES | - | - |
| `after_json` | `JSON` | YES | - | - |
| `reason` | `TEXT` | YES | - | - |
| `ip` | `TEXT` | YES | - | - |

- **INDEX** `ix_audit_log_at`: `(audit_log.at)`
- **INDEX** `ix_audit_log_user_account_id`: `(audit_log.user_account_id)`
- **INDEX** `ix_audit_log_episode_id`: `(audit_log.episode_id)`
- **INDEX** `ix_audit_log_branch_id`: `(audit_log.branch_id)`
- **INDEX** `ix_audit_log_entity`: `(audit_log.entity_type, audit_log.entity_id)`
- **INDEX** `ix_audit_log_staff_id`: `(audit_log.staff_id)`
- **INDEX** `ix_audit_log_patient_id`: `(audit_log.patient_id)`

### `auth_session`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `user_account_id` | `INTEGER` | NO | - | FK `user_account.id` ON DELETE RESTRICT |
| `token_hash` | `TEXT` | NO | - | - |
| `issued_at` | `DATETIME` | NO | - | - |
| `expires_at` | `DATETIME` | NO | - | - |
| `revoked_at` | `DATETIME` | YES | - | - |
| `revoked_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `ip` | `TEXT` | YES | - | - |
| `user_agent` | `TEXT` | YES | - | - |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_auth_session_expires_after_issued`: `expires_at > issued_at`
- **UNIQUE** `uq_auth_session_token_hash`: `(token_hash)`
- **INDEX** `ix_auth_session_revoked_by_staff_id`: `(auth_session.revoked_by_staff_id)`
- **INDEX** `ix_auth_session_created_by_staff_id`: `(auth_session.created_by_staff_id)`
- **INDEX** `ix_auth_session_user_account_id`: `(auth_session.user_account_id)`

### `autocorrect_entry`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `branch_id` | `INTEGER` | NO | - | FK `branch.id` ON DELETE RESTRICT |
| `typed` | `TEXT` | NO | - | - |
| `replacement` | `TEXT` | NO | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **UNIQUE** `uq_autocorrect_entry_branch_id_typed`: `(branch_id, typed)`
- **INDEX** `ix_autocorrect_entry_updated_by_staff_id`: `(autocorrect_entry.updated_by_staff_id)`
- **INDEX** `ix_autocorrect_entry_created_by_staff_id`: `(autocorrect_entry.created_by_staff_id)`
- **INDEX** `ix_autocorrect_entry_branch_id`: `(autocorrect_entry.branch_id)`

### `branch`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `code` | `TEXT` | NO | - | - |
| `name` | `TEXT` | NO | - | - |
| `address` | `TEXT` | YES | - | - |
| `phone` | `TEXT` | YES | - | - |
| `email` | `TEXT` | YES | - | - |
| `timezone` | `TEXT` | NO | python_default | - |
| `is_active` | `BOOLEAN` | NO | python_default | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **UNIQUE** `uq_branch_code`: `(code)`
- **INDEX** `ix_branch_updated_by_staff_id`: `(branch.updated_by_staff_id)`
- **INDEX** `ix_branch_created_by_staff_id`: `(branch.created_by_staff_id)`

### `code_counter`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `prefix` | `TEXT` | NO | - | PK |
| `next_value` | `INTEGER` | NO | python_default | - |

- **CHECK** `ck_code_counter_next_value_positive`: `next_value >= 1`

### `document`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `patient_id` | `INTEGER` | YES | - | FK `patient.id` ON DELETE RESTRICT |
| `episode_id` | `INTEGER` | YES | - | FK `episode.id` ON DELETE RESTRICT |
| `kind` | `TEXT` | NO | - | - |
| `filename` | `TEXT` | NO | - | - |
| `mime` | `TEXT` | NO | - | - |
| `size_bytes` | `INTEGER` | NO | - | - |
| `storage_key` | `TEXT` | NO | - | - |
| `sha256` | `TEXT` | NO | - | - |
| `uploaded_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `uploaded_at` | `DATETIME` | NO | server_default | - |
| `is_active` | `BOOLEAN` | NO | python_default | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_document_kind_enum`: `kind IN ('consent', 'report', 'referral', 'photo', 'logo', 'exercise_media', 'other')`
- **CHECK** `ck_document_size_bytes_non_negative`: `size_bytes >= 0`
- **INDEX** `ix_document_patient_id`: `(document.patient_id)`
- **INDEX** `ix_document_updated_by_staff_id`: `(document.updated_by_staff_id)`
- **INDEX** `ix_document_episode_id`: `(document.episode_id)`
- **INDEX** `ix_document_created_by_staff_id`: `(document.created_by_staff_id)`
- **INDEX** `ix_document_uploaded_by_staff_id`: `(document.uploaded_by_staff_id)`

### `holiday`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `branch_id` | `INTEGER` | NO | - | FK `branch.id` ON DELETE RESTRICT |
| `holiday_date` | `DATE` | NO | - | - |
| `name` | `TEXT` | NO | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **UNIQUE** `uq_holiday_branch_id_holiday_date`: `(branch_id, holiday_date)`
- **INDEX** `ix_holiday_created_by_staff_id`: `(holiday.created_by_staff_id)`
- **INDEX** `ix_holiday_branch_id`: `(holiday.branch_id)`
- **INDEX** `ix_holiday_updated_by_staff_id`: `(holiday.updated_by_staff_id)`

### `notification`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `kind` | `TEXT` | NO | - | - |
| `title` | `TEXT` | NO | - | - |
| `body` | `TEXT` | YES | - | - |
| `entity_type` | `TEXT` | YES | - | - |
| `entity_id` | `INTEGER` | YES | - | - |
| `created_at` | `DATETIME` | NO | server_default | - |
| `read_at` | `DATETIME` | YES | - | - |

- **INDEX** `ix_notification_staff_read`: `(notification.staff_id, notification.read_at)`
- **INDEX** `ix_notification_staff_id`: `(notification.staff_id)`

### `permission`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `key` | `TEXT` | NO | - | - |
| `area` | `TEXT` | NO | - | - |
| `label` | `TEXT` | NO | - | - |
| `kind` | `TEXT` | NO | - | - |
| `max_level` | `TEXT` | NO | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_permission_max_level_enum`: `max_level IN ('view', 'edit', 'yes')`
- **CHECK** `ck_permission_kind_enum`: `kind IN ('access', 'approval', 'scope')`
- **UNIQUE** `uq_permission_key`: `(key)`
- **INDEX** `ix_permission_updated_by_staff_id`: `(permission.updated_by_staff_id)`
- **INDEX** `ix_permission_created_by_staff_id`: `(permission.created_by_staff_id)`

### `ref_item`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `list_key` | `TEXT` | NO | - | - |
| `value` | `TEXT` | NO | - | - |
| `label` | `TEXT` | NO | - | - |
| `sort_order` | `INTEGER` | NO | python_default | - |
| `is_active` | `BOOLEAN` | NO | python_default | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **UNIQUE** `uq_ref_item_list_key_value`: `(list_key, value)`
- **CHECK** `ck_ref_item_list_key_enum`: `list_key IN ('referral_source', 'payment_method', 'insurance_provider', 'id_type', 'guardian_relationship', 'ward_type', 'leave_type')`
- **INDEX** `ix_ref_item_created_by_staff_id`: `(ref_item.created_by_staff_id)`
- **INDEX** `ix_ref_item_updated_by_staff_id`: `(ref_item.updated_by_staff_id)`

### `role`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `name` | `TEXT` | NO | - | - |
| `description` | `TEXT` | YES | - | - |
| `is_system` | `BOOLEAN` | NO | python_default | - |
| `is_active` | `BOOLEAN` | NO | python_default | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **UNIQUE** `uq_role_name`: `(name)`
- **INDEX** `ix_role_updated_by_staff_id`: `(role.updated_by_staff_id)`
- **INDEX** `ix_role_created_by_staff_id`: `(role.created_by_staff_id)`

### `role_permission`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `role_id` | `INTEGER` | NO | - | FK `role.id` ON DELETE RESTRICT |
| `permission_id` | `INTEGER` | NO | - | FK `permission.id` ON DELETE RESTRICT |
| `level` | `TEXT` | NO | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **UNIQUE** `uq_role_permission_role_id_permission_id`: `(role_id, permission_id)`
- **CHECK** `ck_role_permission_level_enum`: `level IN ('view', 'edit', 'yes')`
- **INDEX** `ix_role_permission_updated_by_staff_id`: `(role_permission.updated_by_staff_id)`
- **INDEX** `ix_role_permission_role_id`: `(role_permission.role_id)`
- **INDEX** `ix_role_permission_created_by_staff_id`: `(role_permission.created_by_staff_id)`
- **INDEX** `ix_role_permission_permission_id`: `(role_permission.permission_id)`

### `setting`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `branch_id` | `INTEGER` | NO | - | FK `branch.id` ON DELETE RESTRICT |
| `key` | `TEXT` | NO | - | - |
| `value_json` | `JSON` | YES | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **UNIQUE** `uq_setting_branch_id_key`: `(branch_id, key)`
- **INDEX** `ix_setting_updated_by_staff_id`: `(setting.updated_by_staff_id)`
- **INDEX** `ix_setting_created_by_staff_id`: `(setting.created_by_staff_id)`
- **INDEX** `ix_setting_branch_id`: `(setting.branch_id)`

### `staff`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `code` | `TEXT` | NO | - | - |
| `full_name` | `TEXT` | NO | - | - |
| `phone` | `TEXT` | YES | - | - |
| `email` | `TEXT` | YES | - | - |
| `designation` | `TEXT` | YES | - | - |
| `registration_no` | `TEXT` | YES | - | - |
| `joined_on` | `DATE` | YES | - | - |
| `status` | `TEXT` | NO | python_default | - |
| `deactivated_at` | `DATETIME` | YES | - | - |
| `deactivated_reason` | `TEXT` | YES | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_staff_status_enum`: `status IN ('active', 'inactive')`
- **UNIQUE** `uq_staff_code`: `(code)`
- **INDEX** `ix_staff_status`: `(staff.status)`
- **INDEX** `ix_staff_updated_by_staff_id`: `(staff.updated_by_staff_id)`
- **INDEX** `ix_staff_created_by_staff_id`: `(staff.created_by_staff_id)`
- **INDEX** `ix_staff_lower_full_name`: `(lower(staff.full_name))`
- **INDEX** `ix_staff_phone`: `(staff.phone)`

### `staff_branch`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `staff_id` | `INTEGER` | NO | - | PK; FK `staff.id` ON DELETE RESTRICT |
| `branch_id` | `INTEGER` | NO | - | PK; FK `branch.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **INDEX** `ix_staff_branch_branch_id`: `(staff_branch.branch_id)`
- **INDEX** `ix_staff_branch_created_by_staff_id`: `(staff_branch.created_by_staff_id)`
- **INDEX** `ix_staff_branch_staff_id`: `(staff_branch.staff_id)`

### `staff_role`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `role_id` | `INTEGER` | NO | - | FK `role.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **UNIQUE** `uq_staff_role_staff_id_role_id`: `(staff_id, role_id)`
- **INDEX** `ix_staff_role_created_by_staff_id`: `(staff_role.created_by_staff_id)`
- **INDEX** `ix_staff_role_staff_id`: `(staff_role.staff_id)`
- **INDEX** `ix_staff_role_role_id`: `(staff_role.role_id)`

### `user_account`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `username` | `TEXT` | NO | - | - |
| `password_hash` | `TEXT` | NO | - | - |
| `is_active` | `BOOLEAN` | NO | python_default | - |
| `must_change_password` | `BOOLEAN` | NO | python_default | - |
| `last_login_at` | `DATETIME` | YES | - | - |
| `failed_attempts` | `INTEGER` | NO | python_default | - |
| `locked_until` | `DATETIME` | YES | - | - |
| `password_changed_at` | `DATETIME` | YES | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_user_account_failed_attempts_non_negative`: `failed_attempts >= 0`
- **UNIQUE** `uq_user_account_staff_id`: `(staff_id)`
- **INDEX** `ix_user_account_created_by_staff_id`: `(user_account.created_by_staff_id)`
- **UNIQUE INDEX** `uq_user_account_username_lower`: `(lower(user_account.username))`
- **INDEX** `ix_user_account_updated_by_staff_id`: `(user_account.updated_by_staff_id)`

## 3B. Catalogues (11 tables)

```mermaid
erDiagram
    diagnosis {
        INTEGER id PK
        TEXT name
        TEXT body_region
        BOOLEAN is_active
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    diagnosis_measure {
        INTEGER id PK
        INTEGER diagnosis_id FK
        INTEGER measure_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    exercise {
        INTEGER id PK
        TEXT code
        INTEGER branch_id FK
        TEXT name
        TEXT body_region
        TEXT instructions
        INTEGER media_document_id FK
        BOOLEAN is_active
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    inventory_item {
        INTEGER id PK
        TEXT code
        INTEGER branch_id FK
        TEXT name
        TEXT kind
        TEXT unit
        INTEGER reorder_level
        INTEGER mrp_paise
        BOOLEAN tax_enabled
        INTEGER tax_basis_points
        BOOLEAN requires_prescription
        BOOLEAN is_active
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    lab_test {
        INTEGER id PK
        TEXT code
        INTEGER branch_id FK
        TEXT name
        TEXT group_name
        INTEGER price_paise
        BOOLEAN tax_enabled
        INTEGER tax_basis_points
        BOOLEAN is_active
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    lab_test_parameter {
        INTEGER id PK
        INTEGER test_id FK
        TEXT name
        TEXT unit
        NUMERIC ref_low
        NUMERIC ref_high
        TEXT ref_text
        INTEGER sort_order
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    outcome_measure {
        INTEGER id PK
        TEXT code
        TEXT name
        NUMERIC scale_min
        NUMERIC scale_max
        TEXT direction
        TEXT unit
        BOOLEAN is_active
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    package {
        INTEGER id PK
        TEXT code
        INTEGER branch_id FK
        TEXT name
        INTEGER sessions_count
        INTEGER price_paise
        INTEGER valid_days
        BOOLEAN tax_enabled
        INTEGER tax_basis_points
        BOOLEAN is_active
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    service_item {
        INTEGER id PK
        TEXT code
        INTEGER branch_id FK
        TEXT name
        TEXT kind
        TEXT pricing
        INTEGER price_paise
        TEXT ward_type_value
        BOOLEAN tax_enabled
        INTEGER tax_basis_points
        BOOLEAN is_active
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    supplier {
        INTEGER id PK
        INTEGER branch_id FK
        TEXT name
        TEXT phone
        TEXT email
        TEXT address
        BOOLEAN is_active
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    vital_range {
        INTEGER id PK
        TEXT vital_key
        NUMERIC low
        NUMERIC high
        INTEGER age_min_years
        INTEGER age_max_years
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    diagnosis ||--o{ diagnosis_measure : references
    lab_test ||--o{ lab_test_parameter : references
    outcome_measure ||--o{ diagnosis_measure : references
```

### `diagnosis`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `name` | `TEXT` | NO | - | - |
| `body_region` | `TEXT` | YES | - | - |
| `is_active` | `BOOLEAN` | NO | python_default | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **INDEX** `ix_diagnosis_updated_by_staff_id`: `(diagnosis.updated_by_staff_id)`
- **INDEX** `ix_diagnosis_created_by_staff_id`: `(diagnosis.created_by_staff_id)`

### `diagnosis_measure`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `diagnosis_id` | `INTEGER` | NO | - | FK `diagnosis.id` ON DELETE RESTRICT |
| `measure_id` | `INTEGER` | NO | - | FK `outcome_measure.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **UNIQUE** `uq_diagnosis_measure_pair`: `(diagnosis_id, measure_id)`
- **INDEX** `ix_diagnosis_measure_measure_id`: `(diagnosis_measure.measure_id)`
- **INDEX** `ix_diagnosis_measure_created_by_staff_id`: `(diagnosis_measure.created_by_staff_id)`
- **INDEX** `ix_diagnosis_measure_diagnosis_id`: `(diagnosis_measure.diagnosis_id)`

### `exercise`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `code` | `TEXT` | NO | - | - |
| `branch_id` | `INTEGER` | NO | - | FK `branch.id` ON DELETE RESTRICT |
| `name` | `TEXT` | NO | - | - |
| `body_region` | `TEXT` | YES | - | - |
| `instructions` | `TEXT` | YES | - | - |
| `media_document_id` | `INTEGER` | YES | - | FK `document.id` ON DELETE RESTRICT |
| `is_active` | `BOOLEAN` | NO | python_default | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **UNIQUE** `uq_exercise_code`: `(code)`
- **INDEX** `ix_exercise_updated_by_staff_id`: `(exercise.updated_by_staff_id)`
- **INDEX** `ix_exercise_branch_id`: `(exercise.branch_id)`
- **INDEX** `ix_exercise_created_by_staff_id`: `(exercise.created_by_staff_id)`
- **INDEX** `ix_exercise_media_document_id`: `(exercise.media_document_id)`

### `inventory_item`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `code` | `TEXT` | NO | - | - |
| `branch_id` | `INTEGER` | NO | - | FK `branch.id` ON DELETE RESTRICT |
| `name` | `TEXT` | NO | - | - |
| `kind` | `TEXT` | NO | - | - |
| `unit` | `TEXT` | NO | - | - |
| `reorder_level` | `INTEGER` | NO | python_default | - |
| `mrp_paise` | `INTEGER` | NO | python_default | - |
| `tax_enabled` | `BOOLEAN` | NO | python_default | - |
| `tax_basis_points` | `INTEGER` | NO | python_default | - |
| `requires_prescription` | `BOOLEAN` | NO | python_default | - |
| `is_active` | `BOOLEAN` | NO | python_default | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_inventory_item_mrp_paise_non_negative`: `mrp_paise >= 0`
- **CHECK** `ck_inventory_item_reorder_level_non_negative`: `reorder_level >= 0`
- **UNIQUE** `uq_inventory_item_code`: `(code)`
- **CHECK** `ck_inventory_item_tax_basis_points_non_negative`: `tax_basis_points >= 0`
- **CHECK** `ck_inventory_item_kind_enum`: `kind IN ('medicine', 'supply', 'equipment')`
- **INDEX** `ix_inventory_item_created_by_staff_id`: `(inventory_item.created_by_staff_id)`
- **INDEX** `ix_inventory_item_branch_id`: `(inventory_item.branch_id)`
- **INDEX** `ix_inventory_item_updated_by_staff_id`: `(inventory_item.updated_by_staff_id)`

### `lab_test`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `code` | `TEXT` | NO | - | - |
| `branch_id` | `INTEGER` | NO | - | FK `branch.id` ON DELETE RESTRICT |
| `name` | `TEXT` | NO | - | - |
| `group_name` | `TEXT` | YES | - | - |
| `price_paise` | `INTEGER` | NO | - | - |
| `tax_enabled` | `BOOLEAN` | NO | python_default | - |
| `tax_basis_points` | `INTEGER` | NO | python_default | - |
| `is_active` | `BOOLEAN` | NO | python_default | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **UNIQUE** `uq_lab_test_code`: `(code)`
- **CHECK** `ck_lab_test_price_paise_non_negative`: `price_paise >= 0`
- **CHECK** `ck_lab_test_tax_basis_points_non_negative`: `tax_basis_points >= 0`
- **INDEX** `ix_lab_test_created_by_staff_id`: `(lab_test.created_by_staff_id)`
- **INDEX** `ix_lab_test_branch_id`: `(lab_test.branch_id)`
- **INDEX** `ix_lab_test_updated_by_staff_id`: `(lab_test.updated_by_staff_id)`

### `lab_test_parameter`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `test_id` | `INTEGER` | NO | - | FK `lab_test.id` ON DELETE RESTRICT |
| `name` | `TEXT` | NO | - | - |
| `unit` | `TEXT` | YES | - | - |
| `ref_low` | `NUMERIC(10, 2)` | YES | - | - |
| `ref_high` | `NUMERIC(10, 2)` | YES | - | - |
| `ref_text` | `TEXT` | YES | - | - |
| `sort_order` | `INTEGER` | NO | python_default | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **INDEX** `ix_lab_test_parameter_test_id`: `(lab_test_parameter.test_id)`
- **INDEX** `ix_lab_test_parameter_updated_by_staff_id`: `(lab_test_parameter.updated_by_staff_id)`
- **INDEX** `ix_lab_test_parameter_created_by_staff_id`: `(lab_test_parameter.created_by_staff_id)`

### `outcome_measure`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `code` | `TEXT` | NO | - | - |
| `name` | `TEXT` | NO | - | - |
| `scale_min` | `NUMERIC(10, 2)` | YES | - | - |
| `scale_max` | `NUMERIC(10, 2)` | YES | - | - |
| `direction` | `TEXT` | NO | - | - |
| `unit` | `TEXT` | YES | - | - |
| `is_active` | `BOOLEAN` | NO | python_default | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_outcome_measure_direction_enum`: `direction IN ('higher_better', 'lower_better')`
- **UNIQUE** `uq_outcome_measure_code`: `(code)`
- **CHECK** `ck_outcome_measure_scale_bounds_valid`: `scale_min IS NULL OR scale_max IS NULL OR scale_max >= scale_min`
- **INDEX** `ix_outcome_measure_created_by_staff_id`: `(outcome_measure.created_by_staff_id)`
- **INDEX** `ix_outcome_measure_updated_by_staff_id`: `(outcome_measure.updated_by_staff_id)`

### `package`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `code` | `TEXT` | NO | - | - |
| `branch_id` | `INTEGER` | NO | - | FK `branch.id` ON DELETE RESTRICT |
| `name` | `TEXT` | NO | - | - |
| `sessions_count` | `INTEGER` | NO | - | - |
| `price_paise` | `INTEGER` | NO | - | - |
| `valid_days` | `INTEGER` | NO | - | - |
| `tax_enabled` | `BOOLEAN` | NO | python_default | - |
| `tax_basis_points` | `INTEGER` | NO | python_default | - |
| `is_active` | `BOOLEAN` | NO | python_default | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **UNIQUE** `uq_package_code`: `(code)`
- **CHECK** `ck_package_tax_basis_points_non_negative`: `tax_basis_points >= 0`
- **CHECK** `ck_package_sessions_count_positive`: `sessions_count >= 1`
- **CHECK** `ck_package_price_paise_non_negative`: `price_paise >= 0`
- **CHECK** `ck_package_valid_days_positive`: `valid_days >= 1`
- **INDEX** `ix_package_updated_by_staff_id`: `(package.updated_by_staff_id)`
- **INDEX** `ix_package_created_by_staff_id`: `(package.created_by_staff_id)`
- **INDEX** `ix_package_branch_id`: `(package.branch_id)`

### `service_item`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `code` | `TEXT` | NO | - | - |
| `branch_id` | `INTEGER` | NO | - | FK `branch.id` ON DELETE RESTRICT |
| `name` | `TEXT` | NO | - | - |
| `kind` | `TEXT` | NO | - | - |
| `pricing` | `TEXT` | NO | - | - |
| `price_paise` | `INTEGER` | NO | - | - |
| `ward_type_value` | `TEXT` | YES | - | - |
| `tax_enabled` | `BOOLEAN` | NO | python_default | - |
| `tax_basis_points` | `INTEGER` | NO | python_default | - |
| `is_active` | `BOOLEAN` | NO | python_default | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_service_item_tax_basis_points_non_negative`: `tax_basis_points >= 0`
- **UNIQUE** `uq_service_item_code`: `(code)`
- **CHECK** `ck_service_item_pricing_enum`: `pricing IN ('one_time', 'per_visit', 'per_session', 'per_km', 'flat', 'per_day')`
- **CHECK** `ck_service_item_kind_enum`: `kind IN ('registration', 'consultation', 'follow_up', 'session', 'home_visit_travel', 'bed_day', 'other')`
- **CHECK** `ck_service_item_bed_day_requires_ward_type`: `kind != 'bed_day' OR ward_type_value IS NOT NULL`
- **CHECK** `ck_service_item_price_paise_non_negative`: `price_paise >= 0`
- **INDEX** `ix_service_item_branch_id`: `(service_item.branch_id)`
- **UNIQUE INDEX** `uq_service_item_active_no_ward`: `(service_item.branch_id, service_item.kind)` WHERE `is_active = 1 AND ward_type_value IS NULL`
- **UNIQUE INDEX** `uq_service_item_active_with_ward`: `(service_item.branch_id, service_item.kind, service_item.ward_type_value)` WHERE `is_active = 1 AND ward_type_value IS NOT NULL`
- **INDEX** `ix_service_item_updated_by_staff_id`: `(service_item.updated_by_staff_id)`
- **INDEX** `ix_service_item_created_by_staff_id`: `(service_item.created_by_staff_id)`

### `supplier`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `branch_id` | `INTEGER` | NO | - | FK `branch.id` ON DELETE RESTRICT |
| `name` | `TEXT` | NO | - | - |
| `phone` | `TEXT` | YES | - | - |
| `email` | `TEXT` | YES | - | - |
| `address` | `TEXT` | YES | - | - |
| `is_active` | `BOOLEAN` | NO | python_default | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **INDEX** `ix_supplier_branch_id`: `(supplier.branch_id)`
- **INDEX** `ix_supplier_updated_by_staff_id`: `(supplier.updated_by_staff_id)`
- **INDEX** `ix_supplier_created_by_staff_id`: `(supplier.created_by_staff_id)`

### `vital_range`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `vital_key` | `TEXT` | NO | - | - |
| `low` | `NUMERIC(10, 2)` | NO | - | - |
| `high` | `NUMERIC(10, 2)` | NO | - | - |
| `age_min_years` | `INTEGER` | NO | python_default | - |
| `age_max_years` | `INTEGER` | NO | python_default | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_vital_range_range_high_gte_low`: `high >= low`
- **CHECK** `ck_vital_range_vital_key_enum`: `vital_key IN ('bp_sys', 'bp_dia', 'pulse', 'spo2', 'temp_c', 'resp_rate')`
- **CHECK** `ck_vital_range_age_bounds_valid`: `age_min_years >= 0 AND age_max_years >= age_min_years`
- **INDEX** `ix_vital_range_updated_by_staff_id`: `(vital_range.updated_by_staff_id)`
- **INDEX** `ix_vital_range_created_by_staff_id`: `(vital_range.created_by_staff_id)`

## 3C. Patients & Enquiries (5 tables)

```mermaid
erDiagram
    enquiry {
        INTEGER id PK
        TEXT code
        INTEGER branch_id FK
        TEXT name
        TEXT phone
        TEXT source_value
        TEXT need
        TEXT status
        TEXT lost_reason
        INTEGER converted_patient_id FK
        DATETIME enquired_at
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    enquiry_followup {
        INTEGER id PK
        INTEGER enquiry_id FK
        DATETIME at
        TEXT note
        INTEGER by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    patient {
        INTEGER id PK
        TEXT code
        TEXT full_name
        DATE date_of_birth
        BOOLEAN dob_is_approximate
        TEXT sex
        TEXT phone
        TEXT address_line
        TEXT city
        TEXT state
        TEXT pincode
        INTEGER home_branch_id FK
        TEXT id_type_value
        TEXT id_number
        TEXT id_number_norm
        TEXT no_id_basis
        TEXT dedupe_key
        TEXT referral_source_value
        TEXT referred_by
        TEXT qr_token
        TEXT status
        TEXT deactivated_reason
        DATETIME registered_at
        INTEGER registered_by_staff_id FK
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    patient_allergy {
        INTEGER id PK
        INTEGER patient_id FK
        TEXT substance
        TEXT reaction
        TEXT severity
        INTEGER recorded_by_staff_id FK
        BOOLEAN is_active
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    patient_guardian {
        INTEGER id PK
        INTEGER patient_id FK
        TEXT name
        TEXT phone
        TEXT relationship_value
        BOOLEAN is_primary
        BOOLEAN is_active
        DATETIME deactivated_at
        INTEGER deactivated_by_staff_id FK
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    enquiry ||--o{ enquiry_followup : references
    patient ||--o{ enquiry : references
    patient ||--o{ patient_allergy : references
    patient ||--o{ patient_guardian : references
```

### `enquiry`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `code` | `TEXT` | NO | - | - |
| `branch_id` | `INTEGER` | NO | - | FK `branch.id` ON DELETE RESTRICT |
| `name` | `TEXT` | NO | - | - |
| `phone` | `TEXT` | NO | - | - |
| `source_value` | `TEXT` | YES | - | - |
| `need` | `TEXT` | YES | - | - |
| `status` | `TEXT` | NO | python_default | - |
| `lost_reason` | `TEXT` | YES | - | - |
| `converted_patient_id` | `INTEGER` | YES | - | FK `patient.id` ON DELETE RESTRICT |
| `enquired_at` | `DATETIME` | NO | server_default | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **UNIQUE** `uq_enquiry_code`: `(code)`
- **CHECK** `ck_enquiry_status_enum`: `status IN ('open', 'follow_up', 'converted', 'lost')`
- **INDEX** `ix_enquiry_branch_id`: `(enquiry.branch_id)`
- **INDEX** `ix_enquiry_updated_by_staff_id`: `(enquiry.updated_by_staff_id)`
- **INDEX** `ix_enquiry_phone`: `(enquiry.phone)`
- **INDEX** `ix_enquiry_created_by_staff_id`: `(enquiry.created_by_staff_id)`
- **INDEX** `ix_enquiry_converted_patient_id`: `(enquiry.converted_patient_id)`

### `enquiry_followup`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `enquiry_id` | `INTEGER` | NO | - | FK `enquiry.id` ON DELETE RESTRICT |
| `at` | `DATETIME` | NO | server_default | - |
| `note` | `TEXT` | NO | - | - |
| `by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **INDEX** `ix_enquiry_followup_created_by_staff_id`: `(enquiry_followup.created_by_staff_id)`
- **INDEX** `ix_enquiry_followup_enquiry_id`: `(enquiry_followup.enquiry_id)`
- **INDEX** `ix_enquiry_followup_by_staff_id`: `(enquiry_followup.by_staff_id)`

### `patient`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `code` | `TEXT` | NO | - | - |
| `full_name` | `TEXT` | NO | - | - |
| `date_of_birth` | `DATE` | NO | - | - |
| `dob_is_approximate` | `BOOLEAN` | NO | false | - |
| `sex` | `TEXT` | NO | - | - |
| `phone` | `TEXT` | NO | - | - |
| `address_line` | `TEXT` | YES | - | - |
| `city` | `TEXT` | YES | - | - |
| `state` | `TEXT` | YES | - | - |
| `pincode` | `TEXT` | YES | - | - |
| `home_branch_id` | `INTEGER` | NO | - | FK `branch.id` ON DELETE RESTRICT |
| `id_type_value` | `TEXT` | YES | - | - |
| `id_number` | `TEXT` | YES | - | - |
| `id_number_norm` | `TEXT` | YES | - | - |
| `no_id_basis` | `TEXT` | YES | - | - |
| `dedupe_key` | `TEXT` | YES | - | - |
| `referral_source_value` | `TEXT` | YES | - | - |
| `referred_by` | `TEXT` | YES | - | - |
| `qr_token` | `TEXT` | NO | - | - |
| `status` | `TEXT` | NO | python_default | - |
| `deactivated_reason` | `TEXT` | YES | - | - |
| `registered_at` | `DATETIME` | NO | server_default | - |
| `registered_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_patient_aadhaar_12_digits`: `(id_type_value IS NULL OR lower(id_type_value) != 'aadhaar' OR (id_number_norm IS NOT NULL AND length(id_number_norm) = 12 AND substr(id_number_norm, 1, 1) BETWEEN '0' AND '9' AND substr(id_number_norm, 2, 1) BETWEEN '0' AND '9' AND substr(id_number_norm, 3, 1) BETWEEN '0' AND '9' AND substr(id_number_norm, 4, 1) BETWEEN '0' AND '9' AND substr(id_number_norm, 5, 1) BETWEEN '0' AND '9' AND substr(id_number_norm, 6, 1) BETWEEN '0' AND '9' AND substr(id_number_norm, 7, 1) BETWEEN '0' AND '9' AND substr(id_number_norm, 8, 1) BETWEEN '0' AND '9' AND substr(id_number_norm, 9, 1) BETWEEN '0' AND '9' AND substr(id_number_norm, 10, 1) BETWEEN '0' AND '9' AND substr(id_number_norm, 11, 1) BETWEEN '0' AND '9' AND substr(id_number_norm, 12, 1) BETWEEN '0' AND '9'))`
- **UNIQUE** `uq_patient_code`: `(code)`
- **UNIQUE** `uq_patient_qr_token`: `(qr_token)`
- **CHECK** `ck_patient_status_enum`: `status IN ('active', 'inactive')`
- **CHECK** `ck_patient_qr_token_min_length`: `length(qr_token) >= 32`
- **CHECK** `ck_patient_no_id_basis_enum`: `(no_id_basis IS NULL OR no_id_basis IN ('child_with_guardian'))`
- **CHECK** `ck_patient_identity_or_guardian_dedupe_required`: `id_number_norm IS NOT NULL OR (no_id_basis IS NOT NULL AND dedupe_key IS NOT NULL)`
- **CHECK** `ck_patient_sex_enum`: `sex IN ('male', 'female', 'other')`
- **UNIQUE INDEX** `uq_patient_id_type_norm`: `(patient.id_type_value, patient.id_number_norm)` WHERE `id_number_norm IS NOT NULL`
- **INDEX** `ix_patient_id_number_norm`: `(patient.id_number_norm)`
- **INDEX** `ix_patient_created_by_staff_id`: `(patient.created_by_staff_id)`
- **INDEX** `ix_patient_phone`: `(patient.phone)`
- **INDEX** `ix_patient_registered_by_staff_id`: `(patient.registered_by_staff_id)`
- **INDEX** `ix_patient_lower_full_name`: `(lower(patient.full_name))`
- **UNIQUE INDEX** `uq_patient_dedupe_key`: `(patient.dedupe_key)` WHERE `dedupe_key IS NOT NULL`
- **INDEX** `ix_patient_home_branch_id`: `(patient.home_branch_id)`
- **INDEX** `ix_patient_updated_by_staff_id`: `(patient.updated_by_staff_id)`

### `patient_allergy`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `patient_id` | `INTEGER` | NO | - | FK `patient.id` ON DELETE RESTRICT |
| `substance` | `TEXT` | NO | - | - |
| `reaction` | `TEXT` | YES | - | - |
| `severity` | `TEXT` | NO | - | - |
| `recorded_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `is_active` | `BOOLEAN` | NO | python_default | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_patient_allergy_severity_enum`: `severity IN ('mild', 'moderate', 'severe')`
- **INDEX** `ix_patient_allergy_patient_id`: `(patient_allergy.patient_id)`
- **INDEX** `ix_patient_allergy_created_by_staff_id`: `(patient_allergy.created_by_staff_id)`
- **INDEX** `ix_patient_allergy_recorded_by_staff_id`: `(patient_allergy.recorded_by_staff_id)`
- **INDEX** `ix_patient_allergy_updated_by_staff_id`: `(patient_allergy.updated_by_staff_id)`

### `patient_guardian`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `patient_id` | `INTEGER` | NO | - | FK `patient.id` ON DELETE RESTRICT |
| `name` | `TEXT` | NO | - | - |
| `phone` | `TEXT` | NO | - | - |
| `relationship_value` | `TEXT` | NO | - | - |
| `is_primary` | `BOOLEAN` | NO | python_default | - |
| `is_active` | `BOOLEAN` | NO | true | - |
| `deactivated_at` | `DATETIME` | YES | - | - |
| `deactivated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **INDEX** `ix_patient_guardian_updated_by_staff_id`: `(patient_guardian.updated_by_staff_id)`
- **INDEX** `ix_patient_guardian_created_by_staff_id`: `(patient_guardian.created_by_staff_id)`
- **INDEX** `ix_patient_guardian_patient_id`: `(patient_guardian.patient_id)`
- **INDEX** `ix_patient_guardian_deactivated_by_staff_id`: `(patient_guardian.deactivated_by_staff_id)`

## 3D. Episodes & Clinical (15 tables)

```mermaid
erDiagram
    admission_advice {
        INTEGER id PK
        INTEGER episode_id FK
        INTEGER advised_by_staff_id FK
        DATETIME advised_at
        TEXT ward_type_value
        TEXT reason
        TEXT status
        INTEGER admission_id FK
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    appointment {
        INTEGER id PK
        TEXT code
        INTEGER branch_id FK
        INTEGER patient_id FK
        INTEGER episode_id FK
        TEXT kind
        INTEGER staff_id FK
        DATETIME starts_at
        DATETIME ends_at
        TEXT location
        TEXT status
        TEXT cancel_reason
        DATETIME checked_in_at
        INTEGER checked_in_by_staff_id FK
        INTEGER care_plan_id FK
        INTEGER plan_session_no
        INTEGER followup_id FK
        TEXT series_key
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    assessment {
        INTEGER id PK
        TEXT code
        INTEGER episode_id FK
        INTEGER appointment_id FK
        INTEGER clinician_staff_id FK
        TEXT status
        TEXT complaint
        TEXT history
        TEXT red_flags
        INTEGER diagnosis_id FK
        TEXT diagnosis_text
        DATETIME signed_at
        INTEGER signed_by_staff_id FK
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    assessment_amendment {
        INTEGER id PK
        INTEGER assessment_id FK
        DATETIME at
        INTEGER by_staff_id FK
        TEXT reason
        JSON changes_json
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    assessment_finding {
        INTEGER id PK
        INTEGER assessment_id FK
        TEXT kind
        TEXT body_part
        TEXT side
        TEXT name
        TEXT value
        TEXT notes
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    consent {
        INTEGER id PK
        INTEGER episode_id FK
        TEXT given_by
        TEXT signer_name
        DATETIME signed_at
        INTEGER document_id FK
        INTEGER recorded_by_staff_id FK
        DATETIME revoked_at
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    episode {
        INTEGER id PK
        TEXT code
        INTEGER branch_id FK
        INTEGER patient_id FK
        INTEGER episode_no
        TEXT title
        TEXT status
        DATETIME opened_at
        DATETIME closed_at
        TEXT close_reason
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    episode_clinician {
        INTEGER id PK
        INTEGER episode_id FK
        INTEGER staff_id FK
        TEXT role
        DATETIME from_at
        DATETIME to_at
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    episode_event {
        INTEGER id PK
        INTEGER episode_id FK
        TEXT event
        DATETIME at
        INTEGER by_staff_id FK
        TEXT reason
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    episode_measure {
        INTEGER id PK
        INTEGER episode_id FK
        INTEGER measure_id FK
        NUMERIC baseline_value
        DATETIME baseline_at
        NUMERIC target_value
        TEXT status
        INTEGER sort_order
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    goal {
        INTEGER id PK
        INTEGER episode_id FK
        TEXT text
        TEXT target_text
        INTEGER episode_measure_id FK
        TEXT status
        DATETIME status_at
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    measure_reading {
        INTEGER id PK
        INTEGER episode_measure_id FK
        NUMERIC value
        DATETIME taken_at
        TEXT source
        INTEGER source_id
        INTEGER by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    measure_suggestion_dismissal {
        INTEGER id PK
        INTEGER episode_id FK
        INTEGER measure_id FK
        INTEGER by_staff_id FK
        DATETIME at
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    referral {
        INTEGER id PK
        INTEGER episode_id FK
        TEXT to_name
        TEXT reason
        TEXT status
        INTEGER referred_by_staff_id FK
        DATETIME at
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    vitals {
        INTEGER id PK
        INTEGER patient_id FK
        INTEGER episode_id FK
        INTEGER appointment_id FK
        INTEGER admission_id FK
        DATETIME taken_at
        INTEGER taken_by_staff_id FK
        INTEGER bp_sys
        INTEGER bp_dia
        INTEGER pulse
        INTEGER spo2
        NUMERIC temp_c
        INTEGER resp_rate
        NUMERIC weight_kg
        INTEGER pain_nprs
        TEXT notes
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    appointment ||--o{ assessment : references
    appointment ||--o{ vitals : references
    assessment ||--o{ assessment_amendment : references
    assessment ||--o{ assessment_finding : references
    episode ||--o{ admission_advice : references
    episode ||--o{ appointment : references
    episode ||--o{ assessment : references
    episode ||--o{ consent : references
    episode ||--o{ episode_clinician : references
    episode ||--o{ episode_event : references
    episode ||--o{ episode_measure : references
    episode ||--o{ goal : references
    episode ||--o{ measure_suggestion_dismissal : references
    episode ||--o{ referral : references
    episode ||--o{ vitals : references
    episode_measure ||--o{ goal : references
    episode_measure ||--o{ measure_reading : references
```

### `admission_advice`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `episode_id` | `INTEGER` | NO | - | FK `episode.id` ON DELETE RESTRICT |
| `advised_by_staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `advised_at` | `DATETIME` | NO | server_default | - |
| `ward_type_value` | `TEXT` | NO | - | - |
| `reason` | `TEXT` | YES | - | - |
| `status` | `TEXT` | NO | python_default | - |
| `admission_id` | `INTEGER` | YES | - | FK `admission.id` ON DELETE RESTRICT |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_admission_advice_status_enum`: `status IN ('advised', 'admitted', 'cancelled')`
- **INDEX** `ix_admission_advice_episode_id`: `(admission_advice.episode_id)`
- **INDEX** `ix_admission_advice_updated_by_staff_id`: `(admission_advice.updated_by_staff_id)`
- **INDEX** `ix_admission_advice_advised_by_staff_id`: `(admission_advice.advised_by_staff_id)`
- **INDEX** `ix_admission_advice_created_by_staff_id`: `(admission_advice.created_by_staff_id)`
- **INDEX** `ix_admission_advice_admission_id`: `(admission_advice.admission_id)`

### `appointment`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `code` | `TEXT` | NO | - | - |
| `branch_id` | `INTEGER` | NO | - | FK `branch.id` ON DELETE RESTRICT |
| `patient_id` | `INTEGER` | NO | - | FK `patient.id` ON DELETE RESTRICT |
| `episode_id` | `INTEGER` | YES | - | FK `episode.id` ON DELETE RESTRICT |
| `kind` | `TEXT` | NO | - | - |
| `staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `starts_at` | `DATETIME` | NO | - | - |
| `ends_at` | `DATETIME` | NO | - | - |
| `location` | `TEXT` | NO | - | - |
| `status` | `TEXT` | NO | python_default | - |
| `cancel_reason` | `TEXT` | YES | - | - |
| `checked_in_at` | `DATETIME` | YES | - | - |
| `checked_in_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `care_plan_id` | `INTEGER` | YES | - | FK `care_plan.id` ON DELETE RESTRICT |
| `plan_session_no` | `INTEGER` | YES | - | - |
| `followup_id` | `INTEGER` | YES | - | FK `followup.id` ON DELETE RESTRICT |
| `series_key` | `TEXT` | YES | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_appointment_kind_enum`: `kind IN ('assessment', 'session', 'follow_up', 'home_visit', 'reconsultation')`
- **CHECK** `ck_appointment_status_enum`: `status IN ('booked', 'arrived', 'in_progress', 'completed', 'cancelled', 'no_show')`
- **UNIQUE** `uq_appointment_code`: `(code)`
- **CHECK** `ck_appointment_location_enum`: `location IN ('opd', 'home', 'ipd')`
- **CHECK** `ck_appointment_ends_after_starts`: `ends_at > starts_at`
- **UNIQUE INDEX** `uq_appointment_active_staff_slot`: `(appointment.staff_id, appointment.starts_at)` WHERE `status IN ('booked', 'arrived', 'in_progress')`
- **INDEX** `ix_appointment_patient_id`: `(appointment.patient_id)`
- **INDEX** `ix_appointment_checked_in_by_staff_id`: `(appointment.checked_in_by_staff_id)`
- **INDEX** `ix_appointment_updated_by_staff_id`: `(appointment.updated_by_staff_id)`
- **INDEX** `ix_appointment_staff_starts_at`: `(appointment.staff_id, appointment.starts_at)`
- **INDEX** `ix_appointment_episode_id`: `(appointment.episode_id)`
- **INDEX** `ix_appointment_care_plan_id`: `(appointment.care_plan_id)`
- **INDEX** `ix_appointment_created_by_staff_id`: `(appointment.created_by_staff_id)`
- **INDEX** `ix_appointment_patient_starts_at`: `(appointment.patient_id, appointment.starts_at)`
- **INDEX** `ix_appointment_branch_id`: `(appointment.branch_id)`
- **INDEX** `ix_appointment_staff_id`: `(appointment.staff_id)`
- **INDEX** `ix_appointment_followup_id`: `(appointment.followup_id)`

### `assessment`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `code` | `TEXT` | NO | - | - |
| `episode_id` | `INTEGER` | NO | - | FK `episode.id` ON DELETE RESTRICT |
| `appointment_id` | `INTEGER` | NO | - | FK `appointment.id` ON DELETE RESTRICT |
| `clinician_staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `status` | `TEXT` | NO | python_default | - |
| `complaint` | `TEXT` | YES | - | - |
| `history` | `TEXT` | YES | - | - |
| `red_flags` | `TEXT` | YES | - | - |
| `diagnosis_id` | `INTEGER` | YES | - | FK `diagnosis.id` ON DELETE RESTRICT |
| `diagnosis_text` | `TEXT` | YES | - | - |
| `signed_at` | `DATETIME` | YES | - | - |
| `signed_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **UNIQUE** `uq_assessment_code`: `(code)`
- **CHECK** `ck_assessment_status_enum`: `status IN ('draft', 'signed')`
- **INDEX** `ix_assessment_created_by_staff_id`: `(assessment.created_by_staff_id)`
- **INDEX** `ix_assessment_appointment_id`: `(assessment.appointment_id)`
- **INDEX** `ix_assessment_signed_by_staff_id`: `(assessment.signed_by_staff_id)`
- **UNIQUE INDEX** `uq_assessment_signed_per_appointment`: `(assessment.appointment_id)` WHERE `status = 'signed'`
- **INDEX** `ix_assessment_clinician_staff_id`: `(assessment.clinician_staff_id)`
- **INDEX** `ix_assessment_updated_by_staff_id`: `(assessment.updated_by_staff_id)`
- **INDEX** `ix_assessment_episode_id`: `(assessment.episode_id)`
- **INDEX** `ix_assessment_diagnosis_id`: `(assessment.diagnosis_id)`

### `assessment_amendment`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `assessment_id` | `INTEGER` | NO | - | FK `assessment.id` ON DELETE RESTRICT |
| `at` | `DATETIME` | NO | server_default | - |
| `by_staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `reason` | `TEXT` | NO | - | - |
| `changes_json` | `JSON` | NO | - | - |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **INDEX** `ix_assessment_amendment_created_by_staff_id`: `(assessment_amendment.created_by_staff_id)`
- **INDEX** `ix_assessment_amendment_assessment_id`: `(assessment_amendment.assessment_id)`
- **INDEX** `ix_assessment_amendment_by_staff_id`: `(assessment_amendment.by_staff_id)`

### `assessment_finding`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `assessment_id` | `INTEGER` | NO | - | FK `assessment.id` ON DELETE RESTRICT |
| `kind` | `TEXT` | NO | - | - |
| `body_part` | `TEXT` | YES | - | - |
| `side` | `TEXT` | NO | python_default | - |
| `name` | `TEXT` | NO | - | - |
| `value` | `TEXT` | YES | - | - |
| `notes` | `TEXT` | YES | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_assessment_finding_side_enum`: `side IN ('left', 'right', 'both', 'na')`
- **CHECK** `ck_assessment_finding_kind_enum`: `kind IN ('rom', 'mmt', 'special_test', 'posture', 'other')`
- **INDEX** `ix_assessment_finding_updated_by_staff_id`: `(assessment_finding.updated_by_staff_id)`
- **INDEX** `ix_assessment_finding_assessment_id`: `(assessment_finding.assessment_id)`
- **INDEX** `ix_assessment_finding_created_by_staff_id`: `(assessment_finding.created_by_staff_id)`

### `consent`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `episode_id` | `INTEGER` | NO | - | FK `episode.id` ON DELETE RESTRICT |
| `given_by` | `TEXT` | NO | - | - |
| `signer_name` | `TEXT` | NO | - | - |
| `signed_at` | `DATETIME` | NO | - | - |
| `document_id` | `INTEGER` | YES | - | FK `document.id` ON DELETE RESTRICT |
| `recorded_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `revoked_at` | `DATETIME` | YES | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_consent_given_by_enum`: `given_by IN ('patient', 'guardian')`
- **INDEX** `ix_consent_episode_id`: `(consent.episode_id)`
- **INDEX** `ix_consent_updated_by_staff_id`: `(consent.updated_by_staff_id)`
- **INDEX** `ix_consent_document_id`: `(consent.document_id)`
- **INDEX** `ix_consent_created_by_staff_id`: `(consent.created_by_staff_id)`
- **INDEX** `ix_consent_recorded_by_staff_id`: `(consent.recorded_by_staff_id)`

### `episode`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `code` | `TEXT` | NO | - | - |
| `branch_id` | `INTEGER` | NO | - | FK `branch.id` ON DELETE RESTRICT |
| `patient_id` | `INTEGER` | NO | - | FK `patient.id` ON DELETE RESTRICT |
| `episode_no` | `INTEGER` | NO | - | - |
| `title` | `TEXT` | NO | - | - |
| `status` | `TEXT` | NO | python_default | - |
| `opened_at` | `DATETIME` | NO | server_default | - |
| `closed_at` | `DATETIME` | YES | - | - |
| `close_reason` | `TEXT` | YES | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_episode_status_enum`: `status IN ('open', 'closed')`
- **UNIQUE** `uq_episode_patient_id_episode_no`: `(patient_id, episode_no)`
- **UNIQUE** `uq_episode_code`: `(code)`
- **CHECK** `ck_episode_episode_no_positive`: `episode_no >= 1`
- **INDEX** `ix_episode_updated_by_staff_id`: `(episode.updated_by_staff_id)`
- **INDEX** `ix_episode_created_by_staff_id`: `(episode.created_by_staff_id)`
- **INDEX** `ix_episode_patient_id`: `(episode.patient_id)`
- **INDEX** `ix_episode_branch_id`: `(episode.branch_id)`

### `episode_clinician`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `episode_id` | `INTEGER` | NO | - | FK `episode.id` ON DELETE RESTRICT |
| `staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `role` | `TEXT` | NO | - | - |
| `from_at` | `DATETIME` | NO | server_default | - |
| `to_at` | `DATETIME` | YES | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_episode_clinician_to_at_after_from_at`: `to_at IS NULL OR to_at >= from_at`
- **CHECK** `ck_episode_clinician_role_enum`: `role IN ('assessing_doctor', 'owner_doctor', 'treating_therapist')`
- **INDEX** `ix_episode_clinician_updated_by_staff_id`: `(episode_clinician.updated_by_staff_id)`
- **INDEX** `ix_episode_clinician_episode_id`: `(episode_clinician.episode_id)`
- **INDEX** `ix_episode_clinician_created_by_staff_id`: `(episode_clinician.created_by_staff_id)`
- **INDEX** `ix_episode_clinician_staff_id`: `(episode_clinician.staff_id)`

### `episode_event`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `episode_id` | `INTEGER` | NO | - | FK `episode.id` ON DELETE RESTRICT |
| `event` | `TEXT` | NO | - | - |
| `at` | `DATETIME` | NO | server_default | - |
| `by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `reason` | `TEXT` | YES | - | - |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_episode_event_event_enum`: `event IN ('opened', 'closed', 'reopened')`
- **INDEX** `ix_episode_event_by_staff_id`: `(episode_event.by_staff_id)`
- **INDEX** `ix_episode_event_created_by_staff_id`: `(episode_event.created_by_staff_id)`
- **INDEX** `ix_episode_event_episode_id`: `(episode_event.episode_id)`

### `episode_measure`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `episode_id` | `INTEGER` | NO | - | FK `episode.id` ON DELETE RESTRICT |
| `measure_id` | `INTEGER` | NO | - | FK `outcome_measure.id` ON DELETE RESTRICT |
| `baseline_value` | `NUMERIC(10, 2)` | YES | - | - |
| `baseline_at` | `DATETIME` | YES | - | - |
| `target_value` | `NUMERIC(10, 2)` | YES | - | - |
| `status` | `TEXT` | NO | python_default | - |
| `sort_order` | `INTEGER` | NO | python_default | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_episode_measure_status_enum`: `status IN ('active', 'retired')`
- **INDEX** `ix_episode_measure_episode_id`: `(episode_measure.episode_id)`
- **INDEX** `ix_episode_measure_created_by_staff_id`: `(episode_measure.created_by_staff_id)`
- **INDEX** `ix_episode_measure_measure_id`: `(episode_measure.measure_id)`
- **INDEX** `ix_episode_measure_updated_by_staff_id`: `(episode_measure.updated_by_staff_id)`

### `goal`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `episode_id` | `INTEGER` | NO | - | FK `episode.id` ON DELETE RESTRICT |
| `text` | `TEXT` | NO | - | - |
| `target_text` | `TEXT` | YES | - | - |
| `episode_measure_id` | `INTEGER` | YES | - | FK `episode_measure.id` ON DELETE RESTRICT |
| `status` | `TEXT` | NO | python_default | - |
| `status_at` | `DATETIME` | NO | server_default | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_goal_status_enum`: `status IN ('open', 'met', 'not_met', 'dropped')`
- **INDEX** `ix_goal_updated_by_staff_id`: `(goal.updated_by_staff_id)`
- **INDEX** `ix_goal_episode_id`: `(goal.episode_id)`
- **INDEX** `ix_goal_created_by_staff_id`: `(goal.created_by_staff_id)`
- **INDEX** `ix_goal_episode_measure_id`: `(goal.episode_measure_id)`

### `measure_reading`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `episode_measure_id` | `INTEGER` | NO | - | FK `episode_measure.id` ON DELETE RESTRICT |
| `value` | `NUMERIC(10, 2)` | NO | - | - |
| `taken_at` | `DATETIME` | NO | server_default | - |
| `source` | `TEXT` | NO | - | - |
| `source_id` | `INTEGER` | YES | - | - |
| `by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_measure_reading_source_enum`: `source IN ('assessment', 'session', 'review')`
- **INDEX** `ix_measure_reading_by_staff_id`: `(measure_reading.by_staff_id)`
- **INDEX** `ix_measure_reading_created_by_staff_id`: `(measure_reading.created_by_staff_id)`
- **INDEX** `ix_measure_reading_episode_measure_id`: `(measure_reading.episode_measure_id)`

### `measure_suggestion_dismissal`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `episode_id` | `INTEGER` | NO | - | FK `episode.id` ON DELETE RESTRICT |
| `measure_id` | `INTEGER` | NO | - | FK `outcome_measure.id` ON DELETE RESTRICT |
| `by_staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `at` | `DATETIME` | NO | server_default | - |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **UNIQUE** `uq_measure_suggestion_dismissal_pair`: `(episode_id, measure_id)`
- **INDEX** `ix_measure_suggestion_dismissal_by_staff_id`: `(measure_suggestion_dismissal.by_staff_id)`
- **INDEX** `ix_measure_suggestion_dismissal_episode_id`: `(measure_suggestion_dismissal.episode_id)`
- **INDEX** `ix_measure_suggestion_dismissal_created_by_staff_id`: `(measure_suggestion_dismissal.created_by_staff_id)`
- **INDEX** `ix_measure_suggestion_dismissal_measure_id`: `(measure_suggestion_dismissal.measure_id)`

### `referral`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `episode_id` | `INTEGER` | NO | - | FK `episode.id` ON DELETE RESTRICT |
| `to_name` | `TEXT` | NO | - | - |
| `reason` | `TEXT` | YES | - | - |
| `status` | `TEXT` | NO | python_default | - |
| `referred_by_staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `at` | `DATETIME` | NO | server_default | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_referral_status_enum`: `status IN ('open', 'done', 'cancelled')`
- **INDEX** `ix_referral_updated_by_staff_id`: `(referral.updated_by_staff_id)`
- **INDEX** `ix_referral_episode_id`: `(referral.episode_id)`
- **INDEX** `ix_referral_created_by_staff_id`: `(referral.created_by_staff_id)`
- **INDEX** `ix_referral_referred_by_staff_id`: `(referral.referred_by_staff_id)`

### `vitals`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `patient_id` | `INTEGER` | NO | - | FK `patient.id` ON DELETE RESTRICT |
| `episode_id` | `INTEGER` | YES | - | FK `episode.id` ON DELETE RESTRICT |
| `appointment_id` | `INTEGER` | YES | - | FK `appointment.id` ON DELETE RESTRICT |
| `admission_id` | `INTEGER` | YES | - | FK `admission.id` ON DELETE RESTRICT |
| `taken_at` | `DATETIME` | NO | server_default | - |
| `taken_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `bp_sys` | `INTEGER` | YES | - | - |
| `bp_dia` | `INTEGER` | YES | - | - |
| `pulse` | `INTEGER` | YES | - | - |
| `spo2` | `INTEGER` | YES | - | - |
| `temp_c` | `NUMERIC(5, 2)` | YES | - | - |
| `resp_rate` | `INTEGER` | YES | - | - |
| `weight_kg` | `NUMERIC(6, 2)` | YES | - | - |
| `pain_nprs` | `INTEGER` | YES | - | - |
| `notes` | `TEXT` | YES | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_vitals_bp_sys_plausible`: `bp_sys IS NULL OR (bp_sys BETWEEN 30 AND 300)`
- **CHECK** `ck_vitals_resp_rate_plausible`: `resp_rate IS NULL OR (resp_rate BETWEEN 4 AND 80)`
- **CHECK** `ck_vitals_spo2_plausible`: `spo2 IS NULL OR (spo2 BETWEEN 40 AND 100)`
- **CHECK** `ck_vitals_pulse_plausible`: `pulse IS NULL OR (pulse BETWEEN 20 AND 250)`
- **CHECK** `ck_vitals_bp_dia_plausible`: `bp_dia IS NULL OR (bp_dia BETWEEN 20 AND 200)`
- **CHECK** `ck_vitals_weight_kg_plausible`: `weight_kg IS NULL OR (weight_kg > 0 AND weight_kg <= 400)`
- **CHECK** `ck_vitals_pain_nprs_plausible`: `pain_nprs IS NULL OR (pain_nprs BETWEEN 0 AND 10)`
- **CHECK** `ck_vitals_temp_c_plausible`: `temp_c IS NULL OR (temp_c BETWEEN 30.0 AND 45.0)`
- **INDEX** `ix_vitals_episode_id`: `(vitals.episode_id)`
- **INDEX** `ix_vitals_taken_by_staff_id`: `(vitals.taken_by_staff_id)`
- **INDEX** `ix_vitals_appointment_id`: `(vitals.appointment_id)`
- **INDEX** `ix_vitals_updated_by_staff_id`: `(vitals.updated_by_staff_id)`
- **INDEX** `ix_vitals_patient_id`: `(vitals.patient_id)`
- **INDEX** `ix_vitals_admission_id`: `(vitals.admission_id)`
- **INDEX** `ix_vitals_created_by_staff_id`: `(vitals.created_by_staff_id)`

## 3E. Care Plan, Treatment & Discharge (15 tables)

```mermaid
erDiagram
    care_plan {
        INTEGER id PK
        TEXT code
        INTEGER episode_id FK
        TEXT status
        DATETIME activated_at
        INTEGER activated_by_staff_id FK
        DATETIME closed_at
        TEXT close_reason
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    care_plan_version {
        INTEGER id PK
        INTEGER care_plan_id FK
        INTEGER version_no
        BOOLEAN is_current
        TEXT care_setting
        INTEGER sessions_total
        INTEGER sessions_per_week
        INTEGER expected_duration_weeks
        TEXT goals_note
        INTEGER proposed_by_staff_id FK
        DATETIME proposed_at
        TEXT billing_mode
        INTEGER package_id FK
        INTEGER unit_price_paise
        INTEGER discount_paise
        INTEGER discount_approved_by_staff_id FK
        TEXT change_reason
        INTEGER supersedes_version_id FK
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    discharge {
        INTEGER id PK
        TEXT code
        INTEGER episode_id FK
        TEXT status
        TEXT outcome
        TEXT condition_at_discharge
        TEXT advice
        DATETIME discharged_at
        INTEGER discharged_by_staff_id FK
        INTEGER waiver_id FK
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    discharge_exercise {
        INTEGER id PK
        INTEGER discharge_id FK
        INTEGER exercise_id FK
        TEXT instructions
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    dues_waiver {
        INTEGER id PK
        INTEGER episode_id FK
        INTEGER amount_paise
        TEXT reason
        INTEGER approved_by_staff_id FK
        DATETIME at
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    followup {
        INTEGER id PK
        INTEGER episode_id FK
        INTEGER discharge_id FK
        TEXT check_label
        DATE due_on
        TEXT status
        INTEGER appointment_id FK
        TEXT outcome_notes
        DATETIME done_at
        INTEGER done_by_staff_id FK
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    followup_reminder {
        INTEGER id PK
        INTEGER followup_id FK
        DATETIME at
        INTEGER by_staff_id FK
        TEXT channel
        TEXT note
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    progress_review {
        INTEGER id PK
        INTEGER episode_id FK
        INTEGER care_plan_id FK
        DATETIME reviewed_at
        INTEGER reviewed_by_staff_id FK
        TEXT decision
        TEXT notes
        TEXT status
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    progress_review_goal {
        INTEGER id PK
        INTEGER review_id FK
        INTEGER goal_id FK
        TEXT status
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    quotation {
        INTEGER id PK
        TEXT code
        INTEGER care_plan_version_id FK
        TEXT status
        DATE valid_until
        INTEGER total_paise
        DATETIME sent_at
        DATETIME accepted_at
        TEXT accepted_by_name
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    quotation_line {
        INTEGER id PK
        INTEGER quotation_id FK
        TEXT description
        INTEGER qty
        INTEGER unit_price_paise
        INTEGER tax_basis_points
        INTEGER amount_paise
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    session {
        INTEGER id PK
        TEXT code
        INTEGER appointment_id FK
        INTEGER care_plan_id FK
        INTEGER episode_id FK
        INTEGER session_no
        INTEGER therapist_staff_id FK
        DATETIME started_at
        DATETIME ended_at
        TEXT status
        TEXT subjective
        INTEGER pain_nprs
        TEXT findings
        TEXT treatment_given
        TEXT plan_next
        NUMERIC travel_km
        DATETIME signed_at
        INTEGER signed_by_staff_id FK
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    session_amendment {
        INTEGER id PK
        INTEGER session_id FK
        DATETIME at
        INTEGER by_staff_id FK
        TEXT reason
        JSON changes_json
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    session_exercise {
        INTEGER id PK
        INTEGER session_id FK
        INTEGER exercise_id FK
        INTEGER sets
        INTEGER reps
        INTEGER duration_minutes
        TEXT notes
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    session_supply {
        INTEGER id PK
        INTEGER session_id FK
        INTEGER item_id FK
        INTEGER qty
        INTEGER stock_movement_id FK
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    care_plan ||--o{ care_plan_version : references
    care_plan ||--o{ progress_review : references
    care_plan ||--o{ session : references
    care_plan_version ||--o{ quotation : references
    discharge ||--o{ discharge_exercise : references
    discharge ||--o{ followup : references
    dues_waiver ||--o{ discharge : references
    followup ||--o{ followup_reminder : references
    progress_review ||--o{ progress_review_goal : references
    quotation ||--o{ quotation_line : references
    session ||--o{ session_amendment : references
    session ||--o{ session_exercise : references
    session ||--o{ session_supply : references
```

### `care_plan`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `code` | `TEXT` | NO | - | - |
| `episode_id` | `INTEGER` | NO | - | FK `episode.id` ON DELETE RESTRICT |
| `status` | `TEXT` | NO | python_default | - |
| `activated_at` | `DATETIME` | YES | - | - |
| `activated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `closed_at` | `DATETIME` | YES | - | - |
| `close_reason` | `TEXT` | YES | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **UNIQUE** `uq_care_plan_code`: `(code)`
- **CHECK** `ck_care_plan_status_enum`: `status IN ('draft', 'proposed', 'active', 'on_hold', 'completed', 'discontinued')`
- **INDEX** `ix_care_plan_created_by_staff_id`: `(care_plan.created_by_staff_id)`
- **INDEX** `ix_care_plan_activated_by_staff_id`: `(care_plan.activated_by_staff_id)`
- **INDEX** `ix_care_plan_updated_by_staff_id`: `(care_plan.updated_by_staff_id)`
- **INDEX** `ix_care_plan_episode_id`: `(care_plan.episode_id)`

### `care_plan_version`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `care_plan_id` | `INTEGER` | NO | - | FK `care_plan.id` ON DELETE RESTRICT |
| `version_no` | `INTEGER` | NO | - | - |
| `is_current` | `BOOLEAN` | NO | python_default | - |
| `care_setting` | `TEXT` | NO | - | - |
| `sessions_total` | `INTEGER` | NO | - | - |
| `sessions_per_week` | `INTEGER` | NO | - | - |
| `expected_duration_weeks` | `INTEGER` | NO | - | - |
| `goals_note` | `TEXT` | YES | - | - |
| `proposed_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `proposed_at` | `DATETIME` | YES | - | - |
| `billing_mode` | `TEXT` | YES | - | - |
| `package_id` | `INTEGER` | YES | - | FK `package.id` ON DELETE RESTRICT |
| `unit_price_paise` | `INTEGER` | YES | - | - |
| `discount_paise` | `INTEGER` | NO | python_default | - |
| `discount_approved_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `change_reason` | `TEXT` | YES | - | - |
| `supersedes_version_id` | `INTEGER` | YES | - | FK `care_plan_version.id` ON DELETE RESTRICT |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_care_plan_version_version_no_positive`: `version_no >= 1`
- **CHECK** `ck_care_plan_version_expected_duration_weeks_non_negative`: `expected_duration_weeks >= 0`
- **CHECK** `ck_care_plan_version_discount_paise_non_negative`: `discount_paise >= 0`
- **CHECK** `ck_care_plan_version_sessions_total_non_negative`: `sessions_total >= 0`
- **CHECK** `ck_care_plan_version_unit_price_paise_non_negative`: `unit_price_paise IS NULL OR unit_price_paise >= 0`
- **UNIQUE** `uq_care_plan_version_plan_ver`: `(care_plan_id, version_no)`
- **CHECK** `ck_care_plan_version_care_setting_enum`: `care_setting IN ('opd', 'ipd', 'home')`
- **CHECK** `ck_care_plan_version_sessions_per_week_non_negative`: `sessions_per_week >= 0`
- **CHECK** `ck_care_plan_version_billing_mode_enum`: `(billing_mode IS NULL OR billing_mode IN ('package', 'per_session'))`
- **UNIQUE INDEX** `uq_care_plan_version_current`: `(care_plan_version.care_plan_id)` WHERE `is_current = 1`
- **INDEX** `ix_care_plan_version_proposed_by_staff_id`: `(care_plan_version.proposed_by_staff_id)`
- **INDEX** `ix_care_plan_version_supersedes_version_id`: `(care_plan_version.supersedes_version_id)`
- **INDEX** `ix_care_plan_version_package_id`: `(care_plan_version.package_id)`
- **INDEX** `ix_care_plan_version_updated_by_staff_id`: `(care_plan_version.updated_by_staff_id)`
- **INDEX** `ix_care_plan_version_care_plan_id`: `(care_plan_version.care_plan_id)`
- **INDEX** `ix_care_plan_version_discount_approved_by_staff_id`: `(care_plan_version.discount_approved_by_staff_id)`
- **INDEX** `ix_care_plan_version_created_by_staff_id`: `(care_plan_version.created_by_staff_id)`

### `discharge`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `code` | `TEXT` | NO | - | - |
| `episode_id` | `INTEGER` | NO | - | FK `episode.id` ON DELETE RESTRICT |
| `status` | `TEXT` | NO | python_default | - |
| `outcome` | `TEXT` | NO | - | - |
| `condition_at_discharge` | `TEXT` | YES | - | - |
| `advice` | `TEXT` | YES | - | - |
| `discharged_at` | `DATETIME` | YES | - | - |
| `discharged_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `waiver_id` | `INTEGER` | YES | - | FK `dues_waiver.id` ON DELETE RESTRICT |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **UNIQUE** `uq_discharge_episode_id`: `(episode_id)`
- **CHECK** `ck_discharge_outcome_enum`: `outcome IN ('goals_met', 'partly_met', 'stopped_by_patient', 'referred')`
- **UNIQUE** `uq_discharge_code`: `(code)`
- **CHECK** `ck_discharge_status_enum`: `status IN ('draft', 'final')`
- **INDEX** `ix_discharge_waiver_id`: `(discharge.waiver_id)`
- **INDEX** `ix_discharge_updated_by_staff_id`: `(discharge.updated_by_staff_id)`
- **INDEX** `ix_discharge_discharged_by_staff_id`: `(discharge.discharged_by_staff_id)`
- **INDEX** `ix_discharge_created_by_staff_id`: `(discharge.created_by_staff_id)`

### `discharge_exercise`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `discharge_id` | `INTEGER` | NO | - | FK `discharge.id` ON DELETE RESTRICT |
| `exercise_id` | `INTEGER` | NO | - | FK `exercise.id` ON DELETE RESTRICT |
| `instructions` | `TEXT` | YES | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **INDEX** `ix_discharge_exercise_updated_by_staff_id`: `(discharge_exercise.updated_by_staff_id)`
- **INDEX** `ix_discharge_exercise_discharge_id`: `(discharge_exercise.discharge_id)`
- **INDEX** `ix_discharge_exercise_created_by_staff_id`: `(discharge_exercise.created_by_staff_id)`
- **INDEX** `ix_discharge_exercise_exercise_id`: `(discharge_exercise.exercise_id)`

### `dues_waiver`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `episode_id` | `INTEGER` | NO | - | FK `episode.id` ON DELETE RESTRICT |
| `amount_paise` | `INTEGER` | NO | - | - |
| `reason` | `TEXT` | NO | - | - |
| `approved_by_staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `at` | `DATETIME` | NO | server_default | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_dues_waiver_reason_non_empty`: `length(trim(reason)) > 0`
- **CHECK** `ck_dues_waiver_amount_paise_non_negative`: `amount_paise >= 0`
- **INDEX** `ix_dues_waiver_updated_by_staff_id`: `(dues_waiver.updated_by_staff_id)`
- **INDEX** `ix_dues_waiver_episode_id`: `(dues_waiver.episode_id)`
- **INDEX** `ix_dues_waiver_created_by_staff_id`: `(dues_waiver.created_by_staff_id)`
- **INDEX** `ix_dues_waiver_approved_by_staff_id`: `(dues_waiver.approved_by_staff_id)`

### `followup`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `episode_id` | `INTEGER` | NO | - | FK `episode.id` ON DELETE RESTRICT |
| `discharge_id` | `INTEGER` | YES | - | FK `discharge.id` ON DELETE RESTRICT |
| `check_label` | `TEXT` | NO | - | - |
| `due_on` | `DATE` | NO | - | - |
| `status` | `TEXT` | NO | python_default | - |
| `appointment_id` | `INTEGER` | YES | - | FK `appointment.id` ON DELETE RESTRICT |
| `outcome_notes` | `TEXT` | YES | - | - |
| `done_at` | `DATETIME` | YES | - | - |
| `done_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_followup_status_enum`: `status IN ('due', 'done', 'rescheduled', 'unreachable', 'cancelled')`
- **INDEX** `ix_followup_discharge_id`: `(followup.discharge_id)`
- **INDEX** `ix_followup_updated_by_staff_id`: `(followup.updated_by_staff_id)`
- **INDEX** `ix_followup_appointment_id`: `(followup.appointment_id)`
- **INDEX** `ix_followup_created_by_staff_id`: `(followup.created_by_staff_id)`
- **INDEX** `ix_followup_episode_id`: `(followup.episode_id)`
- **INDEX** `ix_followup_done_by_staff_id`: `(followup.done_by_staff_id)`

### `followup_reminder`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `followup_id` | `INTEGER` | NO | - | FK `followup.id` ON DELETE RESTRICT |
| `at` | `DATETIME` | NO | server_default | - |
| `by_staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `channel` | `TEXT` | NO | python_default | - |
| `note` | `TEXT` | YES | - | - |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_followup_reminder_channel_enum`: `channel IN ('manual')`
- **INDEX** `ix_followup_reminder_followup_id`: `(followup_reminder.followup_id)`
- **INDEX** `ix_followup_reminder_created_by_staff_id`: `(followup_reminder.created_by_staff_id)`
- **INDEX** `ix_followup_reminder_by_staff_id`: `(followup_reminder.by_staff_id)`

### `progress_review`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `episode_id` | `INTEGER` | NO | - | FK `episode.id` ON DELETE RESTRICT |
| `care_plan_id` | `INTEGER` | YES | - | FK `care_plan.id` ON DELETE RESTRICT |
| `reviewed_at` | `DATETIME` | NO | server_default | - |
| `reviewed_by_staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `decision` | `TEXT` | NO | - | - |
| `notes` | `TEXT` | YES | - | - |
| `status` | `TEXT` | NO | python_default | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_progress_review_decision_enum`: `decision IN ('continue', 'change_plan', 'ready_to_discharge')`
- **CHECK** `ck_progress_review_status_enum`: `status IN ('draft', 'signed')`
- **INDEX** `ix_progress_review_episode_id`: `(progress_review.episode_id)`
- **INDEX** `ix_progress_review_updated_by_staff_id`: `(progress_review.updated_by_staff_id)`
- **INDEX** `ix_progress_review_care_plan_id`: `(progress_review.care_plan_id)`
- **INDEX** `ix_progress_review_created_by_staff_id`: `(progress_review.created_by_staff_id)`
- **INDEX** `ix_progress_review_reviewed_by_staff_id`: `(progress_review.reviewed_by_staff_id)`

### `progress_review_goal`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `review_id` | `INTEGER` | NO | - | FK `progress_review.id` ON DELETE RESTRICT |
| `goal_id` | `INTEGER` | NO | - | FK `goal.id` ON DELETE RESTRICT |
| `status` | `TEXT` | NO | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_progress_review_goal_status_enum`: `status IN ('open', 'met', 'not_met', 'dropped')`
- **INDEX** `ix_progress_review_goal_review_id`: `(progress_review_goal.review_id)`
- **INDEX** `ix_progress_review_goal_created_by_staff_id`: `(progress_review_goal.created_by_staff_id)`
- **INDEX** `ix_progress_review_goal_goal_id`: `(progress_review_goal.goal_id)`
- **INDEX** `ix_progress_review_goal_updated_by_staff_id`: `(progress_review_goal.updated_by_staff_id)`

### `quotation`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `code` | `TEXT` | NO | - | - |
| `care_plan_version_id` | `INTEGER` | NO | - | FK `care_plan_version.id` ON DELETE RESTRICT |
| `status` | `TEXT` | NO | python_default | - |
| `valid_until` | `DATE` | NO | - | - |
| `total_paise` | `INTEGER` | NO | python_default | - |
| `sent_at` | `DATETIME` | YES | - | - |
| `accepted_at` | `DATETIME` | YES | - | - |
| `accepted_by_name` | `TEXT` | YES | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_quotation_status_enum`: `status IN ('draft', 'sent', 'accepted', 'expired', 'rejected')`
- **UNIQUE** `uq_quotation_code`: `(code)`
- **CHECK** `ck_quotation_total_paise_non_negative`: `total_paise >= 0`
- **INDEX** `ix_quotation_care_plan_version_id`: `(quotation.care_plan_version_id)`
- **INDEX** `ix_quotation_updated_by_staff_id`: `(quotation.updated_by_staff_id)`
- **INDEX** `ix_quotation_created_by_staff_id`: `(quotation.created_by_staff_id)`

### `quotation_line`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `quotation_id` | `INTEGER` | NO | - | FK `quotation.id` ON DELETE RESTRICT |
| `description` | `TEXT` | NO | - | - |
| `qty` | `INTEGER` | NO | python_default | - |
| `unit_price_paise` | `INTEGER` | NO | - | - |
| `tax_basis_points` | `INTEGER` | NO | python_default | - |
| `amount_paise` | `INTEGER` | NO | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_quotation_line_unit_price_paise_non_negative`: `unit_price_paise >= 0`
- **CHECK** `ck_quotation_line_tax_basis_points_non_negative`: `tax_basis_points >= 0`
- **CHECK** `ck_quotation_line_amount_paise_non_negative`: `amount_paise >= 0`
- **CHECK** `ck_quotation_line_qty_positive`: `qty > 0`
- **INDEX** `ix_quotation_line_created_by_staff_id`: `(quotation_line.created_by_staff_id)`
- **INDEX** `ix_quotation_line_quotation_id`: `(quotation_line.quotation_id)`
- **INDEX** `ix_quotation_line_updated_by_staff_id`: `(quotation_line.updated_by_staff_id)`

### `session`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `code` | `TEXT` | NO | - | - |
| `appointment_id` | `INTEGER` | NO | - | FK `appointment.id` ON DELETE RESTRICT |
| `care_plan_id` | `INTEGER` | YES | - | FK `care_plan.id` ON DELETE RESTRICT |
| `episode_id` | `INTEGER` | NO | - | FK `episode.id` ON DELETE RESTRICT |
| `session_no` | `INTEGER` | NO | - | - |
| `therapist_staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `started_at` | `DATETIME` | YES | - | - |
| `ended_at` | `DATETIME` | YES | - | - |
| `status` | `TEXT` | NO | python_default | - |
| `subjective` | `TEXT` | YES | - | - |
| `pain_nprs` | `INTEGER` | YES | - | - |
| `findings` | `TEXT` | YES | - | - |
| `treatment_given` | `TEXT` | YES | - | - |
| `plan_next` | `TEXT` | YES | - | - |
| `travel_km` | `NUMERIC(8, 2)` | YES | - | - |
| `signed_at` | `DATETIME` | YES | - | - |
| `signed_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_session_session_no_positive`: `session_no >= 1`
- **CHECK** `ck_session_ended_after_started`: `ended_at IS NULL OR started_at IS NULL OR ended_at >= started_at`
- **UNIQUE** `uq_session_code`: `(code)`
- **CHECK** `ck_session_pain_nprs_range`: `pain_nprs IS NULL OR (pain_nprs BETWEEN 0 AND 10)`
- **UNIQUE** `uq_session_appointment_id`: `(appointment_id)`
- **CHECK** `ck_session_status_enum`: `status IN ('draft', 'signed')`
- **CHECK** `ck_session_travel_km_non_negative`: `travel_km IS NULL OR travel_km >= 0`
- **INDEX** `ix_session_therapist_staff_id`: `(session.therapist_staff_id)`
- **INDEX** `ix_session_created_by_staff_id`: `(session.created_by_staff_id)`
- **INDEX** `ix_session_care_plan_id`: `(session.care_plan_id)`
- **INDEX** `ix_session_signed_by_staff_id`: `(session.signed_by_staff_id)`
- **INDEX** `ix_session_episode_id`: `(session.episode_id)`
- **INDEX** `ix_session_updated_by_staff_id`: `(session.updated_by_staff_id)`

### `session_amendment`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `session_id` | `INTEGER` | NO | - | FK `session.id` ON DELETE RESTRICT |
| `at` | `DATETIME` | NO | server_default | - |
| `by_staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `reason` | `TEXT` | NO | - | - |
| `changes_json` | `JSON` | NO | - | - |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **INDEX** `ix_session_amendment_created_by_staff_id`: `(session_amendment.created_by_staff_id)`
- **INDEX** `ix_session_amendment_session_id`: `(session_amendment.session_id)`
- **INDEX** `ix_session_amendment_by_staff_id`: `(session_amendment.by_staff_id)`

### `session_exercise`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `session_id` | `INTEGER` | NO | - | FK `session.id` ON DELETE RESTRICT |
| `exercise_id` | `INTEGER` | NO | - | FK `exercise.id` ON DELETE RESTRICT |
| `sets` | `INTEGER` | YES | - | - |
| `reps` | `INTEGER` | YES | - | - |
| `duration_minutes` | `INTEGER` | YES | - | - |
| `notes` | `TEXT` | YES | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_session_exercise_sets_positive`: `sets IS NULL OR sets > 0`
- **CHECK** `ck_session_exercise_reps_positive`: `reps IS NULL OR reps > 0`
- **CHECK** `ck_session_exercise_duration_positive`: `duration_minutes IS NULL OR duration_minutes > 0`
- **INDEX** `ix_session_exercise_exercise_id`: `(session_exercise.exercise_id)`
- **INDEX** `ix_session_exercise_updated_by_staff_id`: `(session_exercise.updated_by_staff_id)`
- **INDEX** `ix_session_exercise_session_id`: `(session_exercise.session_id)`
- **INDEX** `ix_session_exercise_created_by_staff_id`: `(session_exercise.created_by_staff_id)`

### `session_supply`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `session_id` | `INTEGER` | NO | - | FK `session.id` ON DELETE RESTRICT |
| `item_id` | `INTEGER` | NO | - | FK `inventory_item.id` ON DELETE RESTRICT |
| `qty` | `INTEGER` | NO | - | - |
| `stock_movement_id` | `INTEGER` | YES | - | FK `stock_movement.id` ON DELETE RESTRICT |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_session_supply_qty_positive`: `qty > 0`
- **INDEX** `ix_session_supply_stock_movement_id`: `(session_supply.stock_movement_id)`
- **INDEX** `ix_session_supply_created_by_staff_id`: `(session_supply.created_by_staff_id)`
- **INDEX** `ix_session_supply_session_id`: `(session_supply.session_id)`
- **INDEX** `ix_session_supply_updated_by_staff_id`: `(session_supply.updated_by_staff_id)`
- **INDEX** `ix_session_supply_item_id`: `(session_supply.item_id)`

## 3F. Inpatient (8 tables)

```mermaid
erDiagram
    admission {
        INTEGER id PK
        TEXT code
        INTEGER branch_id FK
        INTEGER patient_id FK
        INTEGER episode_id FK
        INTEGER admission_advice_id FK
        INTEGER ordered_by_staff_id FK
        DATETIME admitted_at
        INTEGER admitted_by_staff_id FK
        TEXT status
        TEXT reason
        INTEGER expected_stay_days
        TEXT attendant_name
        TEXT attendant_phone
        TEXT insurance_value
        DATETIME discharged_at
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    bed {
        INTEGER id PK
        INTEGER ward_id FK
        INTEGER room_id FK
        TEXT code
        TEXT housekeeping_status
        BOOLEAN is_active
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    bed_assignment {
        INTEGER id PK
        INTEGER admission_id FK
        INTEGER bed_id FK
        DATETIME from_at
        DATETIME to_at
        INTEGER by_staff_id FK
        TEXT reason
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    nursing_task {
        INTEGER id PK
        INTEGER admission_id FK
        TEXT title
        TEXT shift
        DATETIME due_at
        TEXT status
        INTEGER done_by_staff_id FK
        DATETIME done_at
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    room {
        INTEGER id PK
        INTEGER ward_id FK
        TEXT name
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    shift_handover {
        INTEGER id PK
        INTEGER admission_id FK
        INTEGER ward_id FK
        INTEGER from_staff_id FK
        TEXT shift
        TEXT note
        DATETIME at
        INTEGER acknowledged_by_staff_id FK
        DATETIME acknowledged_at
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    staff_ward {
        INTEGER id PK
        INTEGER staff_id FK
        INTEGER ward_id FK
        DATE from_date
        DATE to_date
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    ward {
        INTEGER id PK
        INTEGER branch_id FK
        TEXT name
        TEXT ward_type_value
        BOOLEAN is_active
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    admission ||--o{ bed_assignment : references
    admission ||--o{ nursing_task : references
    admission ||--o{ shift_handover : references
    bed ||--o{ bed_assignment : references
    room ||--o{ bed : references
    ward ||--o{ bed : references
    ward ||--o{ room : references
    ward ||--o{ shift_handover : references
    ward ||--o{ staff_ward : references
```

### `admission`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `code` | `TEXT` | NO | - | - |
| `branch_id` | `INTEGER` | NO | - | FK `branch.id` ON DELETE RESTRICT |
| `patient_id` | `INTEGER` | NO | - | FK `patient.id` ON DELETE RESTRICT |
| `episode_id` | `INTEGER` | NO | - | FK `episode.id` ON DELETE RESTRICT |
| `admission_advice_id` | `INTEGER` | YES | - | FK `admission_advice.id` ON DELETE RESTRICT |
| `ordered_by_staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `admitted_at` | `DATETIME` | NO | server_default | - |
| `admitted_by_staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `status` | `TEXT` | NO | python_default | - |
| `reason` | `TEXT` | YES | - | - |
| `expected_stay_days` | `INTEGER` | YES | - | - |
| `attendant_name` | `TEXT` | YES | - | - |
| `attendant_phone` | `TEXT` | YES | - | - |
| `insurance_value` | `TEXT` | YES | - | - |
| `discharged_at` | `DATETIME` | YES | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_admission_status_enum`: `status IN ('active', 'discharged')`
- **UNIQUE** `uq_admission_code`: `(code)`
- **CHECK** `ck_admission_expected_stay_positive`: `expected_stay_days IS NULL OR expected_stay_days >= 1`
- **INDEX** `ix_admission_episode_id`: `(admission.episode_id)`
- **INDEX** `ix_admission_admitted_by_staff_id`: `(admission.admitted_by_staff_id)`
- **INDEX** `ix_admission_created_by_staff_id`: `(admission.created_by_staff_id)`
- **INDEX** `ix_admission_branch_id`: `(admission.branch_id)`
- **INDEX** `ix_admission_admission_advice_id`: `(admission.admission_advice_id)`
- **INDEX** `ix_admission_updated_by_staff_id`: `(admission.updated_by_staff_id)`
- **INDEX** `ix_admission_patient_id`: `(admission.patient_id)`
- **INDEX** `ix_admission_ordered_by_staff_id`: `(admission.ordered_by_staff_id)`

### `bed`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `ward_id` | `INTEGER` | NO | - | FK `ward.id` ON DELETE RESTRICT |
| `room_id` | `INTEGER` | YES | - | FK `room.id` ON DELETE RESTRICT |
| `code` | `TEXT` | NO | - | - |
| `housekeeping_status` | `TEXT` | NO | python_default | - |
| `is_active` | `BOOLEAN` | NO | python_default | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **UNIQUE** `uq_bed_ward_id_code`: `(ward_id, code)`
- **CHECK** `ck_bed_housekeeping_status_enum`: `housekeeping_status IN ('ready', 'cleaning')`
- **INDEX** `ix_bed_updated_by_staff_id`: `(bed.updated_by_staff_id)`
- **INDEX** `ix_bed_ward_id`: `(bed.ward_id)`
- **INDEX** `ix_bed_created_by_staff_id`: `(bed.created_by_staff_id)`
- **INDEX** `ix_bed_room_id`: `(bed.room_id)`

### `bed_assignment`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `admission_id` | `INTEGER` | NO | - | FK `admission.id` ON DELETE RESTRICT |
| `bed_id` | `INTEGER` | NO | - | FK `bed.id` ON DELETE RESTRICT |
| `from_at` | `DATETIME` | NO | server_default | - |
| `to_at` | `DATETIME` | YES | - | - |
| `by_staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `reason` | `TEXT` | YES | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_bed_assignment_to_at_after_from_at`: `to_at IS NULL OR to_at >= from_at`
- **INDEX** `ix_bed_assignment_admission_id`: `(bed_assignment.admission_id)`
- **INDEX** `ix_bed_assignment_updated_by_staff_id`: `(bed_assignment.updated_by_staff_id)`
- **UNIQUE INDEX** `uq_bed_assignment_open_bed`: `(bed_assignment.bed_id)` WHERE `to_at IS NULL`
- **INDEX** `ix_bed_assignment_bed_id`: `(bed_assignment.bed_id)`
- **INDEX** `ix_bed_assignment_created_by_staff_id`: `(bed_assignment.created_by_staff_id)`
- **UNIQUE INDEX** `uq_bed_assignment_open_admission`: `(bed_assignment.admission_id)` WHERE `to_at IS NULL`
- **INDEX** `ix_bed_assignment_by_staff_id`: `(bed_assignment.by_staff_id)`

### `nursing_task`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `admission_id` | `INTEGER` | NO | - | FK `admission.id` ON DELETE RESTRICT |
| `title` | `TEXT` | NO | - | - |
| `shift` | `TEXT` | NO | - | - |
| `due_at` | `DATETIME` | NO | - | - |
| `status` | `TEXT` | NO | python_default | - |
| `done_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `done_at` | `DATETIME` | YES | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_nursing_task_shift_enum`: `shift IN ('morning', 'afternoon', 'evening', 'night')`
- **CHECK** `ck_nursing_task_status_enum`: `status IN ('open', 'done')`
- **INDEX** `ix_nursing_task_admission_id`: `(nursing_task.admission_id)`
- **INDEX** `ix_nursing_task_created_by_staff_id`: `(nursing_task.created_by_staff_id)`
- **INDEX** `ix_nursing_task_done_by_staff_id`: `(nursing_task.done_by_staff_id)`
- **INDEX** `ix_nursing_task_updated_by_staff_id`: `(nursing_task.updated_by_staff_id)`

### `room`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `ward_id` | `INTEGER` | NO | - | FK `ward.id` ON DELETE RESTRICT |
| `name` | `TEXT` | NO | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **INDEX** `ix_room_updated_by_staff_id`: `(room.updated_by_staff_id)`
- **INDEX** `ix_room_created_by_staff_id`: `(room.created_by_staff_id)`
- **INDEX** `ix_room_ward_id`: `(room.ward_id)`

### `shift_handover`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `admission_id` | `INTEGER` | YES | - | FK `admission.id` ON DELETE RESTRICT |
| `ward_id` | `INTEGER` | NO | - | FK `ward.id` ON DELETE RESTRICT |
| `from_staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `shift` | `TEXT` | NO | - | - |
| `note` | `TEXT` | NO | - | - |
| `at` | `DATETIME` | NO | server_default | - |
| `acknowledged_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `acknowledged_at` | `DATETIME` | YES | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_shift_handover_shift_enum`: `shift IN ('morning', 'afternoon', 'evening', 'night')`
- **INDEX** `ix_shift_handover_acknowledged_by_staff_id`: `(shift_handover.acknowledged_by_staff_id)`
- **INDEX** `ix_shift_handover_ward_id`: `(shift_handover.ward_id)`
- **INDEX** `ix_shift_handover_updated_by_staff_id`: `(shift_handover.updated_by_staff_id)`
- **INDEX** `ix_shift_handover_from_staff_id`: `(shift_handover.from_staff_id)`
- **INDEX** `ix_shift_handover_created_by_staff_id`: `(shift_handover.created_by_staff_id)`
- **INDEX** `ix_shift_handover_admission_id`: `(shift_handover.admission_id)`

### `staff_ward`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `ward_id` | `INTEGER` | NO | - | FK `ward.id` ON DELETE RESTRICT |
| `from_date` | `DATE` | NO | - | - |
| `to_date` | `DATE` | YES | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_staff_ward_to_date_after_from_date`: `to_date IS NULL OR to_date >= from_date`
- **INDEX** `ix_staff_ward_updated_by_staff_id`: `(staff_ward.updated_by_staff_id)`
- **INDEX** `ix_staff_ward_staff_id`: `(staff_ward.staff_id)`
- **INDEX** `ix_staff_ward_created_by_staff_id`: `(staff_ward.created_by_staff_id)`
- **INDEX** `ix_staff_ward_ward_id`: `(staff_ward.ward_id)`

### `ward`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `branch_id` | `INTEGER` | NO | - | FK `branch.id` ON DELETE RESTRICT |
| `name` | `TEXT` | NO | - | - |
| `ward_type_value` | `TEXT` | NO | - | - |
| `is_active` | `BOOLEAN` | NO | python_default | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **INDEX** `ix_ward_branch_id`: `(ward.branch_id)`
- **INDEX** `ix_ward_created_by_staff_id`: `(ward.created_by_staff_id)`
- **INDEX** `ix_ward_updated_by_staff_id`: `(ward.updated_by_staff_id)`

## 3G. Billing (8 tables)

```mermaid
erDiagram
    credit_application {
        INTEGER id PK
        INTEGER payment_id FK
        INTEGER invoice_id FK
        INTEGER amount_paise
        INTEGER by_staff_id FK
        DATETIME at
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    day_close {
        INTEGER id PK
        INTEGER branch_id FK
        DATE business_date
        INTEGER expected_cash_paise
        INTEGER counted_cash_paise
        INTEGER variance_paise
        TEXT variance_reason
        INTEGER closed_by_staff_id FK
        DATETIME closed_at
        TEXT status
        INTEGER reopened_by_staff_id FK
        DATETIME reopened_at
        TEXT reopen_reason
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    invoice {
        INTEGER id PK
        TEXT code
        INTEGER branch_id FK
        INTEGER patient_id FK
        TEXT walk_in_name
        INTEGER episode_id FK
        TEXT kind
        TEXT status
        DATETIME issued_at
        TEXT void_reason
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    invoice_line {
        INTEGER id PK
        INTEGER invoice_id FK
        TEXT source_type
        INTEGER source_id
        TEXT description
        INTEGER qty
        INTEGER unit_price_paise
        INTEGER tax_basis_points
        INTEGER tax_paise
        INTEGER line_total_paise
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    payment {
        INTEGER id PK
        TEXT code
        INTEGER branch_id FK
        INTEGER patient_id FK
        DATE business_date
        DATETIME received_at
        INTEGER amount_paise
        TEXT method_value
        TEXT reference
        TEXT kind
        TEXT status
        TEXT reversed_reason
        INTEGER received_by_staff_id FK
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    payment_allocation {
        INTEGER id PK
        INTEGER payment_id FK
        INTEGER invoice_id FK
        INTEGER amount_paise
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    refund {
        INTEGER id PK
        TEXT code
        INTEGER branch_id FK
        INTEGER patient_id FK
        INTEGER payment_id FK
        INTEGER invoice_id FK
        INTEGER amount_paise
        TEXT reason
        JSON policy_snapshot_json
        INTEGER approved_by_staff_id FK
        DATETIME refunded_at
        TEXT method_value
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    sale_return {
        INTEGER id PK
        INTEGER invoice_line_id FK
        INTEGER qty
        TEXT reason
        INTEGER refund_id FK
        INTEGER stock_movement_id FK
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    invoice ||--o{ credit_application : references
    invoice ||--o{ invoice_line : references
    invoice ||--o{ payment_allocation : references
    invoice ||--o{ refund : references
    invoice_line ||--o{ sale_return : references
    payment ||--o{ credit_application : references
    payment ||--o{ payment_allocation : references
    payment ||--o{ refund : references
    refund ||--o{ sale_return : references
```

### `credit_application`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `payment_id` | `INTEGER` | NO | - | FK `payment.id` ON DELETE RESTRICT |
| `invoice_id` | `INTEGER` | NO | - | FK `invoice.id` ON DELETE RESTRICT |
| `amount_paise` | `INTEGER` | NO | - | - |
| `by_staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `at` | `DATETIME` | NO | server_default | - |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_credit_application_amount_paise_positive`: `amount_paise > 0`
- **INDEX** `ix_credit_application_invoice_id`: `(credit_application.invoice_id)`
- **INDEX** `ix_credit_application_by_staff_id`: `(credit_application.by_staff_id)`
- **INDEX** `ix_credit_application_payment_id`: `(credit_application.payment_id)`
- **INDEX** `ix_credit_application_created_by_staff_id`: `(credit_application.created_by_staff_id)`

### `day_close`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `branch_id` | `INTEGER` | NO | - | FK `branch.id` ON DELETE RESTRICT |
| `business_date` | `DATE` | NO | - | - |
| `expected_cash_paise` | `INTEGER` | NO | - | - |
| `counted_cash_paise` | `INTEGER` | NO | - | - |
| `variance_paise` | `INTEGER` | NO | - | - |
| `variance_reason` | `TEXT` | YES | - | - |
| `closed_by_staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `closed_at` | `DATETIME` | NO | server_default | - |
| `status` | `TEXT` | NO | python_default | - |
| `reopened_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `reopened_at` | `DATETIME` | YES | - | - |
| `reopen_reason` | `TEXT` | YES | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_day_close_status_enum`: `status IN ('closed', 'reopened')`
- **UNIQUE** `uq_day_close_branch_date`: `(branch_id, business_date)`
- **CHECK** `ck_day_close_counted_cash_paise_non_negative`: `counted_cash_paise >= 0`
- **CHECK** `ck_day_close_expected_cash_paise_non_negative`: `expected_cash_paise >= 0`
- **INDEX** `ix_day_close_closed_by_staff_id`: `(day_close.closed_by_staff_id)`
- **INDEX** `ix_day_close_created_by_staff_id`: `(day_close.created_by_staff_id)`
- **INDEX** `ix_day_close_reopened_by_staff_id`: `(day_close.reopened_by_staff_id)`
- **INDEX** `ix_day_close_branch_id`: `(day_close.branch_id)`
- **INDEX** `ix_day_close_updated_by_staff_id`: `(day_close.updated_by_staff_id)`

### `invoice`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `code` | `TEXT` | NO | - | - |
| `branch_id` | `INTEGER` | NO | - | FK `branch.id` ON DELETE RESTRICT |
| `patient_id` | `INTEGER` | YES | - | FK `patient.id` ON DELETE RESTRICT |
| `walk_in_name` | `TEXT` | YES | - | - |
| `episode_id` | `INTEGER` | YES | - | FK `episode.id` ON DELETE RESTRICT |
| `kind` | `TEXT` | NO | - | - |
| `status` | `TEXT` | NO | python_default | - |
| `issued_at` | `DATETIME` | YES | - | - |
| `void_reason` | `TEXT` | YES | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_invoice_patient_or_walk_in_required`: `patient_id IS NOT NULL OR walk_in_name IS NOT NULL`
- **CHECK** `ck_invoice_kind_enum`: `kind IN ('clinical', 'counter_sale')`
- **CHECK** `ck_invoice_clinical_requires_patient`: `kind = 'counter_sale' OR patient_id IS NOT NULL`
- **CHECK** `ck_invoice_status_enum`: `status IN ('draft', 'issued', 'void')`
- **UNIQUE** `uq_invoice_code`: `(code)`
- **INDEX** `ix_invoice_created_by_staff_id`: `(invoice.created_by_staff_id)`
- **INDEX** `ix_invoice_patient_id`: `(invoice.patient_id)`
- **INDEX** `ix_invoice_updated_by_staff_id`: `(invoice.updated_by_staff_id)`
- **INDEX** `ix_invoice_branch_id`: `(invoice.branch_id)`
- **INDEX** `ix_invoice_episode_id`: `(invoice.episode_id)`

### `invoice_line`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `invoice_id` | `INTEGER` | NO | - | FK `invoice.id` ON DELETE RESTRICT |
| `source_type` | `TEXT` | NO | - | - |
| `source_id` | `INTEGER` | YES | - | - |
| `description` | `TEXT` | NO | - | - |
| `qty` | `INTEGER` | NO | python_default | - |
| `unit_price_paise` | `INTEGER` | NO | - | - |
| `tax_basis_points` | `INTEGER` | NO | python_default | - |
| `tax_paise` | `INTEGER` | NO | python_default | - |
| `line_total_paise` | `INTEGER` | NO | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_invoice_line_line_total_paise_non_negative`: `line_total_paise >= 0`
- **CHECK** `ck_invoice_line_tax_basis_points_non_negative`: `tax_basis_points >= 0`
- **CHECK** `ck_invoice_line_tax_paise_non_negative`: `tax_paise >= 0`
- **CHECK** `ck_invoice_line_unit_price_paise_non_negative`: `unit_price_paise >= 0`
- **CHECK** `ck_invoice_line_source_type_enum`: `source_type IN ('registration', 'consultation', 'session', 'package_instalment', 'bed_day', 'home_travel', 'lab', 'pharmacy', 'manual')`
- **CHECK** `ck_invoice_line_qty_positive`: `qty > 0`
- **INDEX** `ix_invoice_line_source_id`: `(invoice_line.source_id)`
- **INDEX** `ix_invoice_line_updated_by_staff_id`: `(invoice_line.updated_by_staff_id)`
- **INDEX** `ix_invoice_line_invoice_id`: `(invoice_line.invoice_id)`
- **INDEX** `ix_invoice_line_created_by_staff_id`: `(invoice_line.created_by_staff_id)`
- **UNIQUE INDEX** `uq_invoice_line_source_once`: `(invoice_line.source_type, invoice_line.source_id)` WHERE `source_id IS NOT NULL`

### `payment`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `code` | `TEXT` | NO | - | - |
| `branch_id` | `INTEGER` | NO | - | FK `branch.id` ON DELETE RESTRICT |
| `patient_id` | `INTEGER` | NO | - | FK `patient.id` ON DELETE RESTRICT |
| `business_date` | `DATE` | NO | - | - |
| `received_at` | `DATETIME` | NO | server_default | - |
| `amount_paise` | `INTEGER` | NO | - | - |
| `method_value` | `TEXT` | NO | - | - |
| `reference` | `TEXT` | YES | - | - |
| `kind` | `TEXT` | NO | - | - |
| `status` | `TEXT` | NO | python_default | - |
| `reversed_reason` | `TEXT` | YES | - | - |
| `received_by_staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_payment_status_enum`: `status IN ('valid', 'reversed')`
- **CHECK** `ck_payment_kind_enum`: `kind IN ('payment', 'advance_deposit')`
- **CHECK** `ck_payment_amount_paise_positive`: `amount_paise > 0`
- **UNIQUE** `uq_payment_code`: `(code)`
- **INDEX** `ix_payment_received_by_staff_id`: `(payment.received_by_staff_id)`
- **INDEX** `ix_payment_updated_by_staff_id`: `(payment.updated_by_staff_id)`
- **INDEX** `ix_payment_branch_id`: `(payment.branch_id)`
- **INDEX** `ix_payment_patient_id`: `(payment.patient_id)`
- **INDEX** `ix_payment_created_by_staff_id`: `(payment.created_by_staff_id)`
- **INDEX** `ix_payment_business_date`: `(payment.business_date)`

### `payment_allocation`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `payment_id` | `INTEGER` | NO | - | FK `payment.id` ON DELETE RESTRICT |
| `invoice_id` | `INTEGER` | YES | - | FK `invoice.id` ON DELETE RESTRICT |
| `amount_paise` | `INTEGER` | NO | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_payment_allocation_amount_paise_positive`: `amount_paise > 0`
- **INDEX** `ix_payment_allocation_updated_by_staff_id`: `(payment_allocation.updated_by_staff_id)`
- **INDEX** `ix_payment_allocation_created_by_staff_id`: `(payment_allocation.created_by_staff_id)`
- **INDEX** `ix_payment_allocation_payment_id`: `(payment_allocation.payment_id)`
- **INDEX** `ix_payment_allocation_invoice_id`: `(payment_allocation.invoice_id)`

### `refund`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `code` | `TEXT` | NO | - | - |
| `branch_id` | `INTEGER` | NO | - | FK `branch.id` ON DELETE RESTRICT |
| `patient_id` | `INTEGER` | NO | - | FK `patient.id` ON DELETE RESTRICT |
| `payment_id` | `INTEGER` | YES | - | FK `payment.id` ON DELETE RESTRICT |
| `invoice_id` | `INTEGER` | YES | - | FK `invoice.id` ON DELETE RESTRICT |
| `amount_paise` | `INTEGER` | NO | - | - |
| `reason` | `TEXT` | NO | - | - |
| `policy_snapshot_json` | `JSON` | NO | - | - |
| `approved_by_staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `refunded_at` | `DATETIME` | NO | server_default | - |
| `method_value` | `TEXT` | NO | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_refund_amount_paise_positive`: `amount_paise > 0`
- **UNIQUE** `uq_refund_code`: `(code)`
- **INDEX** `ix_refund_payment_id`: `(refund.payment_id)`
- **INDEX** `ix_refund_updated_by_staff_id`: `(refund.updated_by_staff_id)`
- **INDEX** `ix_refund_branch_id`: `(refund.branch_id)`
- **INDEX** `ix_refund_invoice_id`: `(refund.invoice_id)`
- **INDEX** `ix_refund_created_by_staff_id`: `(refund.created_by_staff_id)`
- **INDEX** `ix_refund_patient_id`: `(refund.patient_id)`
- **INDEX** `ix_refund_approved_by_staff_id`: `(refund.approved_by_staff_id)`

### `sale_return`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `invoice_line_id` | `INTEGER` | NO | - | FK `invoice_line.id` ON DELETE RESTRICT |
| `qty` | `INTEGER` | NO | - | - |
| `reason` | `TEXT` | NO | - | - |
| `refund_id` | `INTEGER` | YES | - | FK `refund.id` ON DELETE RESTRICT |
| `stock_movement_id` | `INTEGER` | YES | - | FK `stock_movement.id` ON DELETE RESTRICT |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_sale_return_qty_positive`: `qty > 0`
- **INDEX** `ix_sale_return_stock_movement_id`: `(sale_return.stock_movement_id)`
- **INDEX** `ix_sale_return_invoice_line_id`: `(sale_return.invoice_line_id)`
- **INDEX** `ix_sale_return_updated_by_staff_id`: `(sale_return.updated_by_staff_id)`
- **INDEX** `ix_sale_return_refund_id`: `(sale_return.refund_id)`
- **INDEX** `ix_sale_return_created_by_staff_id`: `(sale_return.created_by_staff_id)`

## 3H. Pharmacy, Stock & Lab (12 tables)

```mermaid
erDiagram
    dispense {
        INTEGER id PK
        INTEGER prescription_item_id FK
        INTEGER qty
        INTEGER batch_id FK
        INTEGER stock_movement_id FK
        INTEGER dispensed_by_staff_id FK
        DATETIME at
        TEXT allergy_override_reason
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    external_referral {
        INTEGER id PK
        INTEGER lab_request_test_id FK
        TEXT external_lab_name
        DATETIME sent_at
        TEXT status
        INTEGER report_document_id FK
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    goods_receipt {
        INTEGER id PK
        INTEGER po_line_id FK
        INTEGER qty
        INTEGER batch_id FK
        DATETIME received_at
        INTEGER by_staff_id FK
        INTEGER stock_movement_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    lab_request {
        INTEGER id PK
        TEXT code
        INTEGER branch_id FK
        INTEGER patient_id FK
        INTEGER episode_id FK
        INTEGER ordered_by_staff_id FK
        TEXT status
        DATETIME collected_at
        INTEGER collected_by_staff_id FK
        TEXT cancel_reason
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    lab_request_test {
        INTEGER id PK
        INTEGER request_id FK
        INTEGER test_id FK
        BOOLEAN is_external
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    lab_result {
        INTEGER id PK
        INTEGER lab_request_test_id FK
        INTEGER parameter_id FK
        TEXT value_text
        NUMERIC value_numeric
        TEXT unit_snapshot
        NUMERIC ref_low_snapshot
        NUMERIC ref_high_snapshot
        TEXT flag_snapshot
        INTEGER entered_by_staff_id FK
        INTEGER verified_by_staff_id FK
        DATETIME released_at
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    po_line {
        INTEGER id PK
        INTEGER po_id FK
        INTEGER item_id FK
        INTEGER qty_ordered
        INTEGER cost_paise
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    prescription {
        INTEGER id PK
        TEXT code
        INTEGER branch_id FK
        INTEGER patient_id FK
        INTEGER episode_id FK
        INTEGER prescriber_staff_id FK
        TEXT status
        TEXT notes
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    prescription_item {
        INTEGER id PK
        INTEGER prescription_id FK
        INTEGER item_id FK
        TEXT dose
        TEXT frequency
        TEXT duration
        TEXT instructions
        INTEGER qty
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    purchase_order {
        INTEGER id PK
        TEXT code
        INTEGER branch_id FK
        INTEGER supplier_id FK
        TEXT status
        DATETIME ordered_at
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    stock_batch {
        INTEGER id PK
        INTEGER item_id FK
        TEXT batch_no
        DATE expiry_date
        INTEGER cost_paise
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    stock_movement {
        INTEGER id PK
        INTEGER item_id FK
        INTEGER batch_id FK
        INTEGER qty_delta
        TEXT reason
        TEXT ref_type
        INTEGER ref_id
        DATETIME at
        INTEGER by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    lab_request ||--o{ lab_request_test : references
    lab_request_test ||--o{ external_referral : references
    lab_request_test ||--o{ lab_result : references
    po_line ||--o{ goods_receipt : references
    prescription ||--o{ prescription_item : references
    prescription_item ||--o{ dispense : references
    purchase_order ||--o{ po_line : references
    stock_batch ||--o{ dispense : references
    stock_batch ||--o{ goods_receipt : references
    stock_batch ||--o{ stock_movement : references
    stock_movement ||--o{ dispense : references
    stock_movement ||--o{ goods_receipt : references
```

### `dispense`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `prescription_item_id` | `INTEGER` | NO | - | FK `prescription_item.id` ON DELETE RESTRICT |
| `qty` | `INTEGER` | NO | - | - |
| `batch_id` | `INTEGER` | NO | - | FK `stock_batch.id` ON DELETE RESTRICT |
| `stock_movement_id` | `INTEGER` | NO | - | FK `stock_movement.id` ON DELETE RESTRICT |
| `dispensed_by_staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `at` | `DATETIME` | NO | server_default | - |
| `allergy_override_reason` | `TEXT` | YES | - | - |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_dispense_qty_positive`: `qty > 0`
- **INDEX** `ix_dispense_dispensed_by_staff_id`: `(dispense.dispensed_by_staff_id)`
- **INDEX** `ix_dispense_batch_id`: `(dispense.batch_id)`
- **INDEX** `ix_dispense_created_by_staff_id`: `(dispense.created_by_staff_id)`
- **INDEX** `ix_dispense_stock_movement_id`: `(dispense.stock_movement_id)`
- **INDEX** `ix_dispense_prescription_item_id`: `(dispense.prescription_item_id)`

### `external_referral`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `lab_request_test_id` | `INTEGER` | NO | - | FK `lab_request_test.id` ON DELETE RESTRICT |
| `external_lab_name` | `TEXT` | NO | - | - |
| `sent_at` | `DATETIME` | NO | server_default | - |
| `status` | `TEXT` | NO | python_default | - |
| `report_document_id` | `INTEGER` | YES | - | FK `document.id` ON DELETE RESTRICT |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_external_referral_status_enum`: `status IN ('sent', 'received')`
- **INDEX** `ix_external_referral_created_by_staff_id`: `(external_referral.created_by_staff_id)`
- **INDEX** `ix_external_referral_report_document_id`: `(external_referral.report_document_id)`
- **INDEX** `ix_external_referral_updated_by_staff_id`: `(external_referral.updated_by_staff_id)`
- **INDEX** `ix_external_referral_lab_request_test_id`: `(external_referral.lab_request_test_id)`

### `goods_receipt`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `po_line_id` | `INTEGER` | NO | - | FK `po_line.id` ON DELETE RESTRICT |
| `qty` | `INTEGER` | NO | - | - |
| `batch_id` | `INTEGER` | NO | - | FK `stock_batch.id` ON DELETE RESTRICT |
| `received_at` | `DATETIME` | NO | server_default | - |
| `by_staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `stock_movement_id` | `INTEGER` | NO | - | FK `stock_movement.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_goods_receipt_qty_positive`: `qty > 0`
- **INDEX** `ix_goods_receipt_batch_id`: `(goods_receipt.batch_id)`
- **INDEX** `ix_goods_receipt_created_by_staff_id`: `(goods_receipt.created_by_staff_id)`
- **INDEX** `ix_goods_receipt_by_staff_id`: `(goods_receipt.by_staff_id)`
- **INDEX** `ix_goods_receipt_po_line_id`: `(goods_receipt.po_line_id)`
- **INDEX** `ix_goods_receipt_stock_movement_id`: `(goods_receipt.stock_movement_id)`

### `lab_request`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `code` | `TEXT` | NO | - | - |
| `branch_id` | `INTEGER` | NO | - | FK `branch.id` ON DELETE RESTRICT |
| `patient_id` | `INTEGER` | NO | - | FK `patient.id` ON DELETE RESTRICT |
| `episode_id` | `INTEGER` | YES | - | FK `episode.id` ON DELETE RESTRICT |
| `ordered_by_staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `status` | `TEXT` | NO | python_default | - |
| `collected_at` | `DATETIME` | YES | - | - |
| `collected_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `cancel_reason` | `TEXT` | YES | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_lab_request_status_enum`: `status IN ('requested', 'collected', 'resulted', 'released', 'cancelled')`
- **UNIQUE** `uq_lab_request_code`: `(code)`
- **INDEX** `ix_lab_request_patient_id`: `(lab_request.patient_id)`
- **INDEX** `ix_lab_request_collected_by_staff_id`: `(lab_request.collected_by_staff_id)`
- **INDEX** `ix_lab_request_episode_id`: `(lab_request.episode_id)`
- **INDEX** `ix_lab_request_updated_by_staff_id`: `(lab_request.updated_by_staff_id)`
- **INDEX** `ix_lab_request_branch_id`: `(lab_request.branch_id)`
- **INDEX** `ix_lab_request_ordered_by_staff_id`: `(lab_request.ordered_by_staff_id)`
- **INDEX** `ix_lab_request_created_by_staff_id`: `(lab_request.created_by_staff_id)`

### `lab_request_test`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `request_id` | `INTEGER` | NO | - | FK `lab_request.id` ON DELETE RESTRICT |
| `test_id` | `INTEGER` | NO | - | FK `lab_test.id` ON DELETE RESTRICT |
| `is_external` | `BOOLEAN` | NO | python_default | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **INDEX** `ix_lab_request_test_test_id`: `(lab_request_test.test_id)`
- **INDEX** `ix_lab_request_test_updated_by_staff_id`: `(lab_request_test.updated_by_staff_id)`
- **INDEX** `ix_lab_request_test_request_id`: `(lab_request_test.request_id)`
- **INDEX** `ix_lab_request_test_created_by_staff_id`: `(lab_request_test.created_by_staff_id)`

### `lab_result`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `lab_request_test_id` | `INTEGER` | NO | - | FK `lab_request_test.id` ON DELETE RESTRICT |
| `parameter_id` | `INTEGER` | NO | - | FK `lab_test_parameter.id` ON DELETE RESTRICT |
| `value_text` | `TEXT` | YES | - | - |
| `value_numeric` | `NUMERIC(12, 4)` | YES | - | - |
| `unit_snapshot` | `TEXT` | YES | - | - |
| `ref_low_snapshot` | `NUMERIC(12, 4)` | YES | - | - |
| `ref_high_snapshot` | `NUMERIC(12, 4)` | YES | - | - |
| `flag_snapshot` | `TEXT` | YES | - | - |
| `entered_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `verified_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `released_at` | `DATETIME` | YES | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_lab_result_flag_snapshot_enum`: `(flag_snapshot IS NULL OR flag_snapshot IN ('normal', 'low', 'high', 'abnormal'))`
- **INDEX** `ix_lab_result_entered_by_staff_id`: `(lab_result.entered_by_staff_id)`
- **INDEX** `ix_lab_result_created_by_staff_id`: `(lab_result.created_by_staff_id)`
- **INDEX** `ix_lab_result_lab_request_test_id`: `(lab_result.lab_request_test_id)`
- **INDEX** `ix_lab_result_verified_by_staff_id`: `(lab_result.verified_by_staff_id)`
- **INDEX** `ix_lab_result_parameter_id`: `(lab_result.parameter_id)`
- **INDEX** `ix_lab_result_updated_by_staff_id`: `(lab_result.updated_by_staff_id)`

### `po_line`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `po_id` | `INTEGER` | NO | - | FK `purchase_order.id` ON DELETE RESTRICT |
| `item_id` | `INTEGER` | NO | - | FK `inventory_item.id` ON DELETE RESTRICT |
| `qty_ordered` | `INTEGER` | NO | - | - |
| `cost_paise` | `INTEGER` | NO | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_po_line_qty_ordered_positive`: `qty_ordered > 0`
- **CHECK** `ck_po_line_cost_paise_non_negative`: `cost_paise >= 0`
- **INDEX** `ix_po_line_po_id`: `(po_line.po_id)`
- **INDEX** `ix_po_line_item_id`: `(po_line.item_id)`
- **INDEX** `ix_po_line_created_by_staff_id`: `(po_line.created_by_staff_id)`
- **INDEX** `ix_po_line_updated_by_staff_id`: `(po_line.updated_by_staff_id)`

### `prescription`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `code` | `TEXT` | NO | - | - |
| `branch_id` | `INTEGER` | NO | - | FK `branch.id` ON DELETE RESTRICT |
| `patient_id` | `INTEGER` | NO | - | FK `patient.id` ON DELETE RESTRICT |
| `episode_id` | `INTEGER` | YES | - | FK `episode.id` ON DELETE RESTRICT |
| `prescriber_staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `status` | `TEXT` | NO | python_default | - |
| `notes` | `TEXT` | YES | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_prescription_status_enum`: `status IN ('pending', 'part_dispensed', 'dispensed', 'cancelled')`
- **UNIQUE** `uq_prescription_code`: `(code)`
- **INDEX** `ix_prescription_patient_id`: `(prescription.patient_id)`
- **INDEX** `ix_prescription_updated_by_staff_id`: `(prescription.updated_by_staff_id)`
- **INDEX** `ix_prescription_episode_id`: `(prescription.episode_id)`
- **INDEX** `ix_prescription_created_by_staff_id`: `(prescription.created_by_staff_id)`
- **INDEX** `ix_prescription_branch_id`: `(prescription.branch_id)`
- **INDEX** `ix_prescription_prescriber_staff_id`: `(prescription.prescriber_staff_id)`

### `prescription_item`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `prescription_id` | `INTEGER` | NO | - | FK `prescription.id` ON DELETE RESTRICT |
| `item_id` | `INTEGER` | NO | - | FK `inventory_item.id` ON DELETE RESTRICT |
| `dose` | `TEXT` | YES | - | - |
| `frequency` | `TEXT` | YES | - | - |
| `duration` | `TEXT` | YES | - | - |
| `instructions` | `TEXT` | YES | - | - |
| `qty` | `INTEGER` | NO | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_prescription_item_qty_positive`: `qty > 0`
- **INDEX** `ix_prescription_item_prescription_id`: `(prescription_item.prescription_id)`
- **INDEX** `ix_prescription_item_created_by_staff_id`: `(prescription_item.created_by_staff_id)`
- **INDEX** `ix_prescription_item_item_id`: `(prescription_item.item_id)`
- **INDEX** `ix_prescription_item_updated_by_staff_id`: `(prescription_item.updated_by_staff_id)`

### `purchase_order`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `code` | `TEXT` | NO | - | - |
| `branch_id` | `INTEGER` | NO | - | FK `branch.id` ON DELETE RESTRICT |
| `supplier_id` | `INTEGER` | NO | - | FK `supplier.id` ON DELETE RESTRICT |
| `status` | `TEXT` | NO | python_default | - |
| `ordered_at` | `DATETIME` | YES | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_purchase_order_status_enum`: `status IN ('draft', 'ordered', 'part_received', 'received', 'cancelled')`
- **UNIQUE** `uq_purchase_order_code`: `(code)`
- **INDEX** `ix_purchase_order_branch_id`: `(purchase_order.branch_id)`
- **INDEX** `ix_purchase_order_created_by_staff_id`: `(purchase_order.created_by_staff_id)`
- **INDEX** `ix_purchase_order_supplier_id`: `(purchase_order.supplier_id)`
- **INDEX** `ix_purchase_order_updated_by_staff_id`: `(purchase_order.updated_by_staff_id)`

### `stock_batch`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `item_id` | `INTEGER` | NO | - | FK `inventory_item.id` ON DELETE RESTRICT |
| `batch_no` | `TEXT` | NO | - | - |
| `expiry_date` | `DATE` | YES | - | - |
| `cost_paise` | `INTEGER` | NO | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_stock_batch_cost_paise_non_negative`: `cost_paise >= 0`
- **UNIQUE** `uq_stock_batch_item_batch`: `(item_id, batch_no)`
- **INDEX** `ix_stock_batch_created_by_staff_id`: `(stock_batch.created_by_staff_id)`
- **INDEX** `ix_stock_batch_item_id`: `(stock_batch.item_id)`
- **INDEX** `ix_stock_batch_updated_by_staff_id`: `(stock_batch.updated_by_staff_id)`

### `stock_movement`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `item_id` | `INTEGER` | NO | - | FK `inventory_item.id` ON DELETE RESTRICT |
| `batch_id` | `INTEGER` | NO | - | FK `stock_batch.id` ON DELETE RESTRICT |
| `qty_delta` | `INTEGER` | NO | - | - |
| `reason` | `TEXT` | NO | - | - |
| `ref_type` | `TEXT` | YES | - | - |
| `ref_id` | `INTEGER` | YES | - | - |
| `at` | `DATETIME` | NO | server_default | - |
| `by_staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_stock_movement_qty_delta_non_zero`: `qty_delta != 0`
- **CHECK** `ck_stock_movement_reason_enum`: `reason IN ('receipt', 'dispense', 'sale', 'return', 'adjustment', 'usage', 'purchase_receipt')`
- **INDEX** `ix_stock_movement_by_staff_id`: `(stock_movement.by_staff_id)`
- **INDEX** `ix_stock_movement_item_id`: `(stock_movement.item_id)`
- **INDEX** `ix_stock_movement_created_by_staff_id`: `(stock_movement.created_by_staff_id)`
- **INDEX** `ix_stock_movement_batch_id`: `(stock_movement.batch_id)`

## 3I. Staff Operations (10 tables)

```mermaid
erDiagram
    attendance {
        INTEGER id PK
        INTEGER staff_id FK
        DATE attendance_date
        DATETIME check_in
        DATETIME check_out
        TEXT status
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    leave_request {
        INTEGER id PK
        INTEGER staff_id FK
        TEXT leave_type_value
        DATE from_date
        DATE to_date
        TEXT status
        INTEGER decided_by_staff_id FK
        DATETIME decided_at
        TEXT reason
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    payroll_run {
        INTEGER id PK
        INTEGER branch_id FK
        TEXT month
        TEXT status
        INTEGER run_by_staff_id FK
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    payslip {
        INTEGER id PK
        INTEGER run_id FK
        INTEGER staff_id FK
        INTEGER base_paise
        INTEGER net_paise
        TEXT status
        DATETIME paid_at
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    payslip_line {
        INTEGER id PK
        INTEGER payslip_id FK
        TEXT kind
        TEXT label
        INTEGER amount_paise
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    performance_review {
        INTEGER id PK
        INTEGER staff_id FK
        TEXT period
        INTEGER rating
        TEXT notes
        INTEGER reviewer_staff_id FK
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    salary_structure {
        INTEGER id PK
        INTEGER staff_id FK
        INTEGER base_paise
        DATE valid_from
        DATE valid_to
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    training {
        INTEGER id PK
        TEXT title
        DATE held_on
        TEXT notes
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    training_attendee {
        INTEGER id PK
        INTEGER training_id FK
        INTEGER staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    working_hours {
        INTEGER id PK
        INTEGER staff_id FK
        INTEGER branch_id FK
        INTEGER weekday
        TIME start_time
        TIME end_time
        TIME break_start
        TIME break_end
        TEXT shift_label
        DATE valid_from
        DATE valid_to
        DATETIME updated_at
        INTEGER updated_by_staff_id FK
        DATETIME created_at
        INTEGER created_by_staff_id FK
    }
    payroll_run ||--o{ payslip : references
    payslip ||--o{ payslip_line : references
    training ||--o{ training_attendee : references
```

### `attendance`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `attendance_date` | `DATE` | NO | - | - |
| `check_in` | `DATETIME` | YES | - | - |
| `check_out` | `DATETIME` | YES | - | - |
| `status` | `TEXT` | NO | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_attendance_check_out_after_in`: `check_out IS NULL OR check_in IS NULL OR check_out >= check_in`
- **UNIQUE** `uq_attendance_staff_date`: `(staff_id, attendance_date)`
- **CHECK** `ck_attendance_status_enum`: `status IN ('present', 'absent', 'leave', 'half_day')`
- **INDEX** `ix_attendance_created_by_staff_id`: `(attendance.created_by_staff_id)`
- **INDEX** `ix_attendance_staff_id`: `(attendance.staff_id)`
- **INDEX** `ix_attendance_updated_by_staff_id`: `(attendance.updated_by_staff_id)`

### `leave_request`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `leave_type_value` | `TEXT` | NO | - | - |
| `from_date` | `DATE` | NO | - | - |
| `to_date` | `DATE` | NO | - | - |
| `status` | `TEXT` | NO | python_default | - |
| `decided_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `decided_at` | `DATETIME` | YES | - | - |
| `reason` | `TEXT` | YES | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_leave_request_status_enum`: `status IN ('requested', 'approved', 'rejected', 'cancelled')`
- **CHECK** `ck_leave_request_to_date_after_from_date`: `to_date >= from_date`
- **INDEX** `ix_leave_request_created_by_staff_id`: `(leave_request.created_by_staff_id)`
- **INDEX** `ix_leave_request_decided_by_staff_id`: `(leave_request.decided_by_staff_id)`
- **INDEX** `ix_leave_request_updated_by_staff_id`: `(leave_request.updated_by_staff_id)`
- **INDEX** `ix_leave_request_staff_id`: `(leave_request.staff_id)`

### `payroll_run`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `branch_id` | `INTEGER` | NO | - | FK `branch.id` ON DELETE RESTRICT |
| `month` | `TEXT` | NO | - | - |
| `status` | `TEXT` | NO | python_default | - |
| `run_by_staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_payroll_run_month_yyyy_mm`: `length(month) = 7 AND substr(month, 5, 1) = '-'`
- **UNIQUE** `uq_payroll_run_branch_month`: `(branch_id, month)`
- **CHECK** `ck_payroll_run_status_enum`: `status IN ('draft', 'final')`
- **INDEX** `ix_payroll_run_branch_id`: `(payroll_run.branch_id)`
- **INDEX** `ix_payroll_run_created_by_staff_id`: `(payroll_run.created_by_staff_id)`
- **INDEX** `ix_payroll_run_run_by_staff_id`: `(payroll_run.run_by_staff_id)`
- **INDEX** `ix_payroll_run_updated_by_staff_id`: `(payroll_run.updated_by_staff_id)`

### `payslip`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `run_id` | `INTEGER` | NO | - | FK `payroll_run.id` ON DELETE RESTRICT |
| `staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `base_paise` | `INTEGER` | NO | - | - |
| `net_paise` | `INTEGER` | NO | - | - |
| `status` | `TEXT` | NO | python_default | - |
| `paid_at` | `DATETIME` | YES | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **UNIQUE** `uq_payslip_run_staff`: `(run_id, staff_id)`
- **CHECK** `ck_payslip_status_enum`: `status IN ('draft', 'paid')`
- **CHECK** `ck_payslip_base_paise_non_negative`: `base_paise >= 0`
- **CHECK** `ck_payslip_net_paise_non_negative`: `net_paise >= 0`
- **INDEX** `ix_payslip_created_by_staff_id`: `(payslip.created_by_staff_id)`
- **INDEX** `ix_payslip_staff_id`: `(payslip.staff_id)`
- **INDEX** `ix_payslip_updated_by_staff_id`: `(payslip.updated_by_staff_id)`
- **INDEX** `ix_payslip_run_id`: `(payslip.run_id)`

### `payslip_line`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `payslip_id` | `INTEGER` | NO | - | FK `payslip.id` ON DELETE RESTRICT |
| `kind` | `TEXT` | NO | - | - |
| `label` | `TEXT` | NO | - | - |
| `amount_paise` | `INTEGER` | NO | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_payslip_line_kind_enum`: `kind IN ('allowance', 'deduction')`
- **CHECK** `ck_payslip_line_amount_paise_non_negative`: `amount_paise >= 0`
- **INDEX** `ix_payslip_line_updated_by_staff_id`: `(payslip_line.updated_by_staff_id)`
- **INDEX** `ix_payslip_line_created_by_staff_id`: `(payslip_line.created_by_staff_id)`
- **INDEX** `ix_payslip_line_payslip_id`: `(payslip_line.payslip_id)`

### `performance_review`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `period` | `TEXT` | NO | - | - |
| `rating` | `INTEGER` | NO | - | - |
| `notes` | `TEXT` | YES | - | - |
| `reviewer_staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_performance_review_rating_range`: `rating BETWEEN 1 AND 5`
- **INDEX** `ix_performance_review_updated_by_staff_id`: `(performance_review.updated_by_staff_id)`
- **INDEX** `ix_performance_review_staff_id`: `(performance_review.staff_id)`
- **INDEX** `ix_performance_review_created_by_staff_id`: `(performance_review.created_by_staff_id)`
- **INDEX** `ix_performance_review_reviewer_staff_id`: `(performance_review.reviewer_staff_id)`

### `salary_structure`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `base_paise` | `INTEGER` | NO | - | - |
| `valid_from` | `DATE` | NO | - | - |
| `valid_to` | `DATE` | YES | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_salary_structure_base_paise_non_negative`: `base_paise >= 0`
- **CHECK** `ck_salary_structure_valid_to_after_from`: `valid_to IS NULL OR valid_to >= valid_from`
- **INDEX** `ix_salary_structure_created_by_staff_id`: `(salary_structure.created_by_staff_id)`
- **INDEX** `ix_salary_structure_staff_id`: `(salary_structure.staff_id)`
- **INDEX** `ix_salary_structure_updated_by_staff_id`: `(salary_structure.updated_by_staff_id)`

### `training`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `title` | `TEXT` | NO | - | - |
| `held_on` | `DATE` | NO | - | - |
| `notes` | `TEXT` | YES | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **INDEX** `ix_training_updated_by_staff_id`: `(training.updated_by_staff_id)`
- **INDEX** `ix_training_created_by_staff_id`: `(training.created_by_staff_id)`

### `training_attendee`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `training_id` | `INTEGER` | NO | - | FK `training.id` ON DELETE RESTRICT |
| `staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **UNIQUE** `uq_training_attendee_pair`: `(training_id, staff_id)`
- **INDEX** `ix_training_attendee_created_by_staff_id`: `(training_attendee.created_by_staff_id)`
- **INDEX** `ix_training_attendee_training_id`: `(training_attendee.training_id)`
- **INDEX** `ix_training_attendee_staff_id`: `(training_attendee.staff_id)`

### `working_hours`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `branch_id` | `INTEGER` | NO | - | FK `branch.id` ON DELETE RESTRICT |
| `weekday` | `INTEGER` | NO | - | - |
| `start_time` | `TIME` | NO | - | - |
| `end_time` | `TIME` | NO | - | - |
| `break_start` | `TIME` | YES | - | - |
| `break_end` | `TIME` | YES | - | - |
| `shift_label` | `TEXT` | YES | - | - |
| `valid_from` | `DATE` | NO | - | - |
| `valid_to` | `DATE` | YES | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_working_hours_valid_to_after_from`: `valid_to IS NULL OR valid_to >= valid_from`
- **CHECK** `ck_working_hours_weekday_range`: `weekday BETWEEN 0 AND 6`
- **CHECK** `ck_working_hours_end_after_start`: `end_time > start_time`
- **CHECK** `ck_working_hours_break_both_or_neither`: `(break_start IS NULL AND break_end IS NULL) OR (break_start IS NOT NULL AND break_end IS NOT NULL)`
- **CHECK** `ck_working_hours_break_inside_shift`: `break_start IS NULL OR (break_start > start_time AND break_end > break_start AND break_end < end_time)`
- **INDEX** `ix_working_hours_updated_by_staff_id`: `(working_hours.updated_by_staff_id)`
- **INDEX** `ix_working_hours_staff_id`: `(working_hours.staff_id)`
- **INDEX** `ix_working_hours_created_by_staff_id`: `(working_hours.created_by_staff_id)`
- **INDEX** `ix_working_hours_branch_id`: `(working_hours.branch_id)`

## 3J. DB-2A Finance and MIS additions (15 new tables, 10 altered tables, 3 new views)

Added by Alembic `0013_finance_mis_schema`. Additive only: no existing column or table was renamed, retyped or dropped. Table codes use `code_counter` prefixes (`DEPT`, `CA`, `CN`, `PKP`, `CI`, `EXP`, `FB`, `CMP`). Money is integer paise.

### 3J.1 New tables

#### `department`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `branch_id` | `INTEGER` | NO | - | FK `branch.id` ON DELETE RESTRICT |
| `code` | `TEXT` | NO | - | - |
| `name` | `TEXT` | NO | - | - |
| `is_active` | `BOOLEAN` | NO | python_default | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **UNIQUE** `uq_department_branch_id_name`: `(branch_id, name)`
- **UNIQUE** `uq_department_code`: `(code)`

#### `corporate_account`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `code` | `TEXT` | NO | - | - |
| `branch_id` | `INTEGER` | NO | - | FK `branch.id` ON DELETE RESTRICT |
| `name` | `TEXT` | NO | - | - |
| `contact_person` | `TEXT` | YES | - | - |
| `phone` | `TEXT` | YES | - | - |
| `email` | `TEXT` | YES | - | - |
| `address` | `TEXT` | YES | - | - |
| `credit_period_days` | `INTEGER` | NO | server_default | - |
| `status` | `TEXT` | NO | python_default | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_corporate_account_ck_corporate_account_credit_period_days_non_negative`: `credit_period_days >= 0`
- **CHECK** `ck_corporate_account_ck_corporate_account_status_enum`: `status IN ('active', 'inactive')`
- **UNIQUE** `uq_corporate_account_code`: `(code)`

#### `corporate_rate`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `corporate_account_id` | `INTEGER` | NO | - | FK `corporate_account.id` ON DELETE RESTRICT |
| `service_item_id` | `INTEGER` | NO | - | FK `service_item.id` ON DELETE RESTRICT |
| `price_paise` | `INTEGER` | NO | - | - |
| `effective_from` | `DATE` | NO | - | - |
| `effective_to` | `DATE` | YES | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_corporate_rate_ck_corporate_rate_effective_to_after_from`: `effective_to IS NULL OR effective_to >= effective_from`
- **CHECK** `ck_corporate_rate_ck_corporate_rate_price_paise_non_negative`: `price_paise >= 0`

#### `service_rate`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `service_item_id` | `INTEGER` | NO | - | FK `service_item.id` ON DELETE RESTRICT |
| `branch_id` | `INTEGER` | YES | - | FK `branch.id` ON DELETE RESTRICT |
| `department_id` | `INTEGER` | YES | - | FK `department.id` ON DELETE RESTRICT |
| `therapist_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `price_paise` | `INTEGER` | NO | - | - |
| `effective_from` | `DATE` | NO | - | - |
| `effective_to` | `DATE` | YES | - | - |
| `reason` | `TEXT` | YES | - | - |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_service_rate_ck_service_rate_effective_to_after_from`: `effective_to IS NULL OR effective_to >= effective_from`
- **CHECK** `ck_service_rate_ck_service_rate_price_paise_non_negative`: `price_paise >= 0`
- **UNIQUE** `uq_service_rate_scope_effective`: `(service_item_id, branch_id, department_id, therapist_staff_id, effective_from)`

#### `credit_note`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `code` | `TEXT` | NO | - | - |
| `branch_id` | `INTEGER` | NO | - | FK `branch.id` ON DELETE RESTRICT |
| `invoice_id` | `INTEGER` | NO | - | FK `invoice.id` ON DELETE RESTRICT |
| `patient_id` | `INTEGER` | NO | - | FK `patient.id` ON DELETE RESTRICT |
| `invoice_line_id` | `INTEGER` | YES | - | FK `invoice_line.id` ON DELETE RESTRICT |
| `amount_paise` | `INTEGER` | NO | - | - |
| `kind` | `TEXT` | NO | - | - |
| `reason` | `TEXT` | NO | - | - |
| `issued_by_staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `approved_by_staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `issued_at` | `DATETIME` | NO | server_default | - |
| `status` | `TEXT` | NO | python_default | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_credit_note_ck_credit_note_amount_paise_positive`: `amount_paise > 0`
- **CHECK** `ck_credit_note_ck_credit_note_kind_enum`: `kind IN ('adjustment', 'cancelled_service', 'correction')`
- **CHECK** `ck_credit_note_ck_credit_note_reason_length`: `length(trim(reason)) BETWEEN 10 AND 500`
- **CHECK** `ck_credit_note_ck_credit_note_status_enum`: `status IN ('issued', 'void')`
- **UNIQUE** `uq_credit_note_code`: `(code)`

#### `package_purchase`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `code` | `TEXT` | NO | - | - |
| `branch_id` | `INTEGER` | NO | - | FK `branch.id` ON DELETE RESTRICT |
| `patient_id` | `INTEGER` | NO | - | FK `patient.id` ON DELETE RESTRICT |
| `package_id` | `INTEGER` | NO | - | FK `package.id` ON DELETE RESTRICT |
| `invoice_id` | `INTEGER` | YES | - | FK `invoice.id` ON DELETE RESTRICT |
| `purchased_on` | `DATE` | NO | - | - |
| `valid_from` | `DATE` | NO | - | - |
| `valid_to` | `DATE` | NO | - | - |
| `sessions_total` | `INTEGER` | NO | - | - |
| `price_paise_snapshot` | `INTEGER` | NO | - | - |
| `status` | `TEXT` | NO | python_default | - |
| `activated_at` | `DATETIME` | YES | - | - |
| `closed_at` | `DATETIME` | YES | - | - |
| `close_reason` | `TEXT` | YES | - | - |
| `renewed_from_id` | `INTEGER` | YES | - | FK `package_purchase.id` ON DELETE RESTRICT |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_package_purchase_ck_package_purchase_price_paise_snapshot_non_negative`: `price_paise_snapshot >= 0`
- **CHECK** `ck_package_purchase_ck_package_purchase_sessions_total_positive`: `sessions_total > 0`
- **CHECK** `ck_package_purchase_ck_package_purchase_status_enum`: `status IN ('pending_payment', 'active', 'completed', 'expired', 'cancelled', 'refunded')`
- **CHECK** `ck_package_purchase_ck_package_purchase_valid_to_after_from`: `valid_to >= valid_from`
- **UNIQUE** `uq_package_purchase_code`: `(code)`

#### `package_session_use`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `package_purchase_id` | `INTEGER` | NO | - | FK `package_purchase.id` ON DELETE RESTRICT |
| `appointment_id` | `INTEGER` | NO | - | FK `appointment.id` ON DELETE RESTRICT |
| `used_on` | `DATE` | NO | - | - |
| `qty` | `INTEGER` | NO | python_default | - |
| `by_staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `status` | `TEXT` | NO | python_default | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_package_session_use_ck_package_session_use_qty_positive`: `qty > 0`
- **CHECK** `ck_package_session_use_ck_package_session_use_status_enum`: `status IN ('used', 'reversed')`
- **UNIQUE** `uq_package_session_use_appointment_id`: `(appointment_id)`

#### `receivable_followup`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `invoice_id` | `INTEGER` | NO | - | FK `invoice.id` ON DELETE RESTRICT |
| `patient_id` | `INTEGER` | NO | - | FK `patient.id` ON DELETE RESTRICT |
| `at` | `DATETIME` | NO | server_default | - |
| `by_staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `channel` | `TEXT` | NO | - | - |
| `note` | `TEXT` | NO | - | - |
| `status` | `TEXT` | NO | python_default | - |
| `next_followup_on` | `DATE` | YES | - | - |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_receivable_followup_ck_receivable_followup_channel_enum`: `channel IN ('call', 'visit', 'message', 'other')`
- **CHECK** `ck_receivable_followup_ck_receivable_followup_status_enum`: `status IN ('open', 'promised', 'paid', 'escalated', 'closed')`

#### `consolidated_invoice`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `code` | `TEXT` | NO | - | - |
| `branch_id` | `INTEGER` | NO | - | FK `branch.id` ON DELETE RESTRICT |
| `corporate_account_id` | `INTEGER` | NO | - | FK `corporate_account.id` ON DELETE RESTRICT |
| `period_from` | `DATE` | NO | - | - |
| `period_to` | `DATE` | NO | - | - |
| `status` | `TEXT` | NO | python_default | - |
| `issued_at` | `DATETIME` | YES | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_consolidated_invoice_ck_consolidated_invoice_period_to_after_from`: `period_to >= period_from`
- **CHECK** `ck_consolidated_invoice_ck_consolidated_invoice_status_enum`: `status IN ('draft', 'issued', 'void')`
- **UNIQUE** `uq_consolidated_invoice_code`: `(code)`

#### `consolidated_invoice_item`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `consolidated_invoice_id` | `INTEGER` | NO | - | FK `consolidated_invoice.id` ON DELETE RESTRICT |
| `invoice_id` | `INTEGER` | NO | - | FK `invoice.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **UNIQUE** `uq_consolidated_invoice_item_invoice_id`: `(invoice_id)`

#### `expense_category`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `branch_id` | `INTEGER` | NO | - | FK `branch.id` ON DELETE RESTRICT |
| `name` | `TEXT` | NO | - | - |
| `kind` | `TEXT` | NO | - | - |
| `is_active` | `BOOLEAN` | NO | python_default | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_expense_category_ck_expense_category_kind_enum`: `kind IN ('salary', 'consultant', 'rent', 'utilities', 'equipment', 'consumables', 'administrative', 'software', 'marketing', 'reimbursement', 'other')`
- **UNIQUE** `uq_expense_category_branch_id_name`: `(branch_id, name)`

#### `expense`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `code` | `TEXT` | NO | - | - |
| `branch_id` | `INTEGER` | NO | - | FK `branch.id` ON DELETE RESTRICT |
| `category_id` | `INTEGER` | NO | - | FK `expense_category.id` ON DELETE RESTRICT |
| `payee_type` | `TEXT` | NO | - | - |
| `supplier_id` | `INTEGER` | YES | - | FK `supplier.id` ON DELETE RESTRICT |
| `staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `payee_name` | `TEXT` | NO | - | - |
| `description` | `TEXT` | NO | - | - |
| `bill_reference` | `TEXT` | YES | - | - |
| `expense_date` | `DATE` | NO | - | - |
| `due_date` | `DATE` | YES | - | - |
| `amount_paise` | `INTEGER` | NO | - | - |
| `tax_paise` | `INTEGER` | NO | server_default | - |
| `department_id` | `INTEGER` | YES | - | FK `department.id` ON DELETE RESTRICT |
| `status` | `TEXT` | NO | python_default | - |
| `approved_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `approved_at` | `DATETIME` | YES | - | - |
| `cancel_reason` | `TEXT` | YES | - | - |
| `document_id` | `INTEGER` | YES | - | FK `document.id` ON DELETE RESTRICT |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_expense_ck_expense_amount_paise_non_negative`: `amount_paise >= 0`
- **CHECK** `ck_expense_ck_expense_payee_type_enum`: `payee_type IN ('supplier', 'staff', 'other')`
- **CHECK** `ck_expense_ck_expense_status_enum`: `status IN ('draft', 'submitted', 'approved', 'rejected', 'cancelled')`
- **CHECK** `ck_expense_ck_expense_tax_paise_non_negative`: `tax_paise >= 0`
- **UNIQUE** `uq_expense_code`: `(code)`

#### `expense_payment`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `expense_id` | `INTEGER` | NO | - | FK `expense.id` ON DELETE RESTRICT |
| `business_date` | `DATE` | NO | - | - |
| `amount_paise` | `INTEGER` | NO | - | - |
| `method_value` | `TEXT` | NO | - | - |
| `reference` | `TEXT` | YES | - | - |
| `paid_by_staff_id` | `INTEGER` | NO | - | FK `staff.id` ON DELETE RESTRICT |
| `paid_at` | `DATETIME` | NO | server_default | - |
| `status` | `TEXT` | NO | python_default | - |
| `reversed_reason` | `TEXT` | YES | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_expense_payment_ck_expense_payment_amount_paise_positive`: `amount_paise > 0`
- **CHECK** `ck_expense_payment_ck_expense_payment_status_enum`: `status IN ('valid', 'reversed')`

#### `patient_feedback`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `code` | `TEXT` | NO | - | - |
| `branch_id` | `INTEGER` | NO | - | FK `branch.id` ON DELETE RESTRICT |
| `patient_id` | `INTEGER` | NO | - | FK `patient.id` ON DELETE RESTRICT |
| `episode_id` | `INTEGER` | YES | - | FK `episode.id` ON DELETE RESTRICT |
| `staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `department_id` | `INTEGER` | YES | - | FK `department.id` ON DELETE RESTRICT |
| `collected_on` | `DATE` | NO | - | - |
| `rating` | `INTEGER` | NO | - | - |
| `comment` | `TEXT` | YES | - | - |
| `discontinuation_reason_value` | `TEXT` | YES | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_patient_feedback_ck_patient_feedback_rating_range`: `rating BETWEEN 1 AND 5`
- **UNIQUE** `uq_patient_feedback_code`: `(code)`

#### `complaint`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `id` | `INTEGER` | NO | - | PK |
| `code` | `TEXT` | NO | - | - |
| `branch_id` | `INTEGER` | NO | - | FK `branch.id` ON DELETE RESTRICT |
| `patient_id` | `INTEGER` | YES | - | FK `patient.id` ON DELETE RESTRICT |
| `raised_on` | `DATE` | NO | - | - |
| `category_value` | `TEXT` | NO | - | - |
| `description` | `TEXT` | NO | - | - |
| `status` | `TEXT` | NO | python_default | - |
| `assigned_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `resolved_at` | `DATETIME` | YES | - | - |
| `resolution_note` | `TEXT` | YES | - | - |
| `updated_at` | `DATETIME` | NO | server_default | - |
| `updated_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `created_at` | `DATETIME` | NO | server_default | - |
| `created_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_complaint_ck_complaint_status_enum`: `status IN ('open', 'in_progress', 'resolved', 'closed')`
- **UNIQUE** `uq_complaint_code`: `(code)`

### 3J.2 Columns added to existing tables

#### `staff`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `department_id` | `INTEGER` | YES | - | FK `department.id` ON DELETE RESTRICT |


#### `service_item`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `department_id` | `INTEGER` | YES | - | FK `department.id` ON DELETE RESTRICT |
| `category_value` | `TEXT` | YES | - | - |
| `description` | `TEXT` | YES | - | - |
| `session_minutes` | `INTEGER` | YES | - | - |
| `effective_from` | `DATE` | YES | - | - |

- **CHECK** `ck_service_item_ck_service_item_session_minutes_positive`: `session_minutes IS NULL OR session_minutes > 0`

#### `invoice_line`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `list_price_paise` | `INTEGER` | YES | - | - |
| `discount_type` | `TEXT` | YES | - | - |
| `discount_value` | `INTEGER` | YES | - | - |
| `discount_paise` | `INTEGER` | NO | server_default | - |
| `discount_reason_value` | `TEXT` | YES | - | - |
| `discount_approved_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `discount_approved_at` | `DATETIME` | YES | - | - |
| `service_date` | `DATE` | YES | - | - |
| `department_id` | `INTEGER` | YES | - | FK `department.id` ON DELETE RESTRICT |
| `therapist_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_invoice_line_ck_invoice_line_discount_paise_within_line`: `discount_paise >= 0 AND discount_paise <= qty * unit_price_paise`
- **CHECK** `ck_invoice_line_ck_invoice_line_discount_reason_required`: `discount_paise = 0 OR (discount_reason_value IS NOT NULL AND length(trim(discount_reason_value)) > 0)`
- **CHECK** `ck_invoice_line_ck_invoice_line_discount_type_enum`: `(discount_type IS NULL OR discount_type IN ('percent', 'fixed'))`
- **CHECK** `ck_invoice_line_ck_invoice_line_discount_value_non_negative`: `discount_value IS NULL OR discount_value >= 0`
- **CHECK** `ck_invoice_line_ck_invoice_line_list_price_paise_non_negative`: `list_price_paise IS NULL OR list_price_paise >= 0`

#### `invoice`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `due_date` | `DATE` | YES | - | - |
| `corporate_account_id` | `INTEGER` | YES | - | FK `corporate_account.id` ON DELETE RESTRICT |
| `voided_at` | `DATETIME` | YES | - | - |
| `voided_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |


#### `payment`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `patient_id` | `INTEGER` | YES | - | FK `patient.id` ON DELETE RESTRICT |
| `corporate_account_id` | `INTEGER` | YES | - | FK `corporate_account.id` ON DELETE RESTRICT |
| `reversed_at` | `DATETIME` | YES | - | - |
| `reversed_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |

- **CHECK** `ck_payment_ck_payment_patient_or_corporate_required`: `patient_id IS NOT NULL OR corporate_account_id IS NOT NULL`

#### `package`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `kind` | `TEXT` | NO | server_default | - |
| `period` | `TEXT` | YES | - | - |
| `sessions_per_period` | `INTEGER` | YES | - | - |

- **CHECK** `ck_package_ck_package_kind_enum`: `kind IN ('fixed_sessions', 'membership')`
- **CHECK** `ck_package_ck_package_membership_requires_period`: `kind != 'membership' OR period IS NOT NULL`
- **CHECK** `ck_package_ck_package_period_enum`: `(period IS NULL OR period IN ('monthly', 'quarterly'))`
- **CHECK** `ck_package_ck_package_sessions_per_period_positive`: `sessions_per_period IS NULL OR sessions_per_period > 0`

#### `patient`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `corporate_account_id` | `INTEGER` | YES | - | FK `corporate_account.id` ON DELETE RESTRICT |


#### `day_close`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `opening_cash_paise` | `INTEGER` | NO | server_default | - |
| `closing_approved_by_staff_id` | `INTEGER` | YES | - | FK `staff.id` ON DELETE RESTRICT |
| `closing_approved_at` | `DATETIME` | YES | - | - |
| `snapshot_json` | `JSON` | YES | - | - |

- **CHECK** `ck_day_close_ck_day_close_opening_cash_paise_non_negative`: `opening_cash_paise >= 0`

#### `enquiry`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `campaign` | `TEXT` | YES | - | - |
| `enquiry_date` | `DATE` | YES | python_default | - |
| `notes` | `TEXT` | YES | - | - |


#### `appointment`

| Column | Type | Nullable | Default | Constraints / Notes |
|---|---|---|---|---|
| `started_at` | `DATETIME` | YES | - | - |
| `ended_at` | `DATETIME` | YES | - | - |
| `reschedule_count` | `INTEGER` | NO | server_default | - |

- **CHECK** `ck_appointment_ck_appointment_ended_after_started`: `ended_at IS NULL OR started_at IS NULL OR ended_at >= started_at`
- **CHECK** `ck_appointment_ck_appointment_reschedule_count_non_negative`: `reschedule_count >= 0`

### 3J.3 Reference lists, roles and settings added by bootstrap (editable starter data, not dummy data)

- `ref_item` lists: `service_category` (8), `discount_reason` (6), `complaint_category` (7), `discontinuation_reason` (7); `payment_method` gains `Cheque` and `Online payment`.
- `department` starter rows (10) and `expense_category` starter rows (11) are created per branch when missing and are never overwritten.
- Permission keys: `billing.view`, `billing.catalogue`, `billing.expenses`, `billing.reconcile`, `reports.management`, `reports.operations`, `reports.clinical`, `reports.financial`, `reports.hr` (access); `approve.expense`, `approve.credit_note`, `approve.payment_reversal` (approval).
- Default roles (editable, created only when the name is absent): Finance Manager, HR Manager, Operations Manager, Clinical Head, Department Head, Management. An existing Admin role gains newly added permissions only.
- Settings: `discount_approval_threshold_percent` (0), `refund_requires_approval` (true), `package_revenue_recognition` (`on_delivery`), `registration_fee_blocks_booking` (false), `absence_flag_days` (15; allowed 7, 15, 30).

### 3J.4 ER diagram: finance

```mermaid
erDiagram
    patient ||--o{ invoice : "billed to"
    corporate_account ||--o{ invoice : "bills"
    corporate_account ||--o{ corporate_rate : "has"
    corporate_account ||--o{ payment : "pays"
    corporate_account ||--o{ consolidated_invoice : "has"
    corporate_account ||--o{ patient : "sponsors"
    service_item ||--o{ corporate_rate : "priced by"
    service_item ||--o{ service_rate : "priced by"
    department ||--o{ service_rate : "scopes"
    department ||--o{ service_item : "groups"
    department ||--o{ invoice_line : "tags"
    invoice ||--|{ invoice_line : "has"
    invoice ||--o{ credit_note : "reduced by"
    invoice ||--o{ receivable_followup : "chased by"
    invoice ||--o{ payment_allocation : "paid by"
    invoice ||--o| consolidated_invoice_item : "rolled into"
    consolidated_invoice ||--|{ consolidated_invoice_item : "lists"
    payment ||--o{ payment_allocation : "split into"
    patient ||--o{ payment : "pays"
    package ||--o{ package_purchase : "sold as"
    patient ||--o{ package_purchase : "buys"
    invoice ||--o{ package_purchase : "bills"
    package_purchase ||--o{ package_session_use : "consumed by"
    appointment ||--o| package_session_use : "covered once"
    expense_category ||--o{ expense : "classifies"
    expense ||--o{ expense_payment : "settled by"
    supplier ||--o{ expense : "payee"
    department ||--o{ expense : "charged to"
    branch ||--o{ day_close : "closes"
```

### 3J.5 ER diagram: MIS support tables

```mermaid
erDiagram
    department ||--o{ staff : "employs"
    department ||--o{ patient_feedback : "about"
    staff ||--o{ patient_feedback : "about"
    patient ||--o{ patient_feedback : "gives"
    episode ||--o{ patient_feedback : "relates to"
    patient ||--o{ complaint : "raises"
    staff ||--o{ complaint : "assigned"
    enquiry }o--o| patient : "converted to"
    appointment {
        datetime started_at
        datetime ended_at
        int reschedule_count
    }
    enquiry {
        string campaign
        date enquiry_date
        string notes
    }
    day_close {
        int opening_cash_paise
        json snapshot_json
    }
```

### 3K. Billing B-1 behaviour (no schema change)

B-1 adds no tables or columns. It uses the DB-2A schema as follows.

- `invoice`: created as `draft`, `issued` sets `issued_at` and `due_date`, `void` sets `voided_at`, `voided_by_staff_id`, `void_reason`. Totals are never stored: `v_invoice_balance` gives `total_paise`, `credit_paise`, `paid_paise` and `balance_paise`.
- `invoice_line`: `unit_price_paise` is the resolved rate at billing time (older invoices keep their price), `list_price_paise` the same value, `discount_*` hold the discount, reason and approver, `tax_paise` is the discounted amount times the tax rate rounded half up, `line_total_paise = quantity x unit price - discount + tax`. Voiding an invoice sets `source_id` to NULL on its lines so the unique `(source_type, source_id)` frees the item; the released sources are in the `invoice.void` audit entry.
- `service_rate`: append only. A new rate for the same scope that starts later closes the previous open-ended rate by setting its `effective_to` to the day before.
- `credit_note`: `approved_by_staff_id` is the approver (the issuing user when they hold `approve.credit_note`).

Service rules built in B-1 (these were deferred in the DB-2A matrix): S13 rate resolution, S14 immutability of issued invoices, S17 discount approval threshold. See `v2/docs/modules/billing/B1_TEST_MAP.md`.

### 3L. Billing B-2 (migration 0014)

New tables
- `invoice_waiver` (`WV` codes): `invoice_id`, `patient_id`, `amount_paise > 0`, `reason_value` (discount_reason list, not blank), `note`, `approved_by_staff_id` NOT NULL, `waived_at`. Never deleted. A waiver is separate from a discount (`invoice_line.discount_*`) and from a credit note.
- `refund_request` (`RQ` codes): workflow `requested`, `approved` or `rejected`, then `processed`. Exactly one source (`payment_id` or `credit_note_id`), `amount_paise > 0`, `reason`, `method_value`, requested, decided and processed staff and times, `process_reference`, `refund_id` (set when processed; `CHECK status != 'processed' OR refund_id IS NOT NULL`). Processing posts the existing `refund` row.

View change
- `v_invoice_balance` gains `waived_paise`. `paid_paise` now also subtracts refunds posted against the invoice (`refund.invoice_id` set, `payment_id` NULL: refunds of a credit note on an overpaid invoice). `balance_paise = total - credit - waived - paid`. `v_patient_balance` and `v_corporate_balance` are recreated unchanged; `v_payment_unallocated` is unchanged (refunds with a `payment_id` reduce unallocated).

Permission: `billing.manual_line` (access, edit) added; Finance Manager holds it.

Service rules built in B-2 (deferred in the DB-2A matrix): S1 payment above due only as advance (kind `advance_deposit`; kind `payment` must allocate its full amount), S2 allocation never above the invoice balance, S3 no payment on a closed business date.

Statement identity: `closing balance = dues_paise - advance_held_paise` (both from the views), checked in tests after payments, advances, credit notes, waivers, reversals and refunds.

### 3M. Billing B-3 (migration 0015)

New table
- `package_service` (`package_id`, `service_item_id`, unique pair): the services a package covers. A visit for any listed service consumes one session.

New columns and rules
- `package.department_id` (optional).
- `package_session_use.reversed_reason`, `reversed_at`, `reversed_by_staff_id`; `CHECK (status != 'reversed' OR reversed_reason IS NOT NULL)`. One use per appointment stays unique, so a reversed use also blocks a second use for that visit (the visit becomes billable instead).
- `receivable_followup.promised_on`, `promised_paise`; `CHECK (promised_paise IS NULL OR promised_paise > 0)` and `CHECK (status != 'promised' OR (promised_on IS NOT NULL AND promised_paise IS NOT NULL))`. The `note` column holds the outcome text.

View changes
- `v_patient_balance`: `dues_paise` now excludes invoices billed to a corporate account (`invoice.corporate_account_id IS NOT NULL`). Advance held is unchanged.
- `v_package_balance` gains `price_paise`, `billed_paise` (issued package invoice line), `collected_paise` (invoice paid), `consumed_value_paise` (price x sessions used / sessions total, rounded half up), `receivable_paise` (invoice balance) and `adjustment_paise` (credit notes). The package service applies the `package_revenue_recognition` setting to these to give recognised and deferred.
- `v_corporate_balance` is unchanged; it equals the corporate receivable.

Service rules built in B-3
- Rate resolution (S13) now starts with a contracted corporate rate: corporate, then therapist, department, branch, then the standard price. Among valid contracts the latest start date wins.
- A visit covered by a package (used, or waiting for completion with a session reserved) is never billed as a single session (S15).
- Ageing buckets are computed in `receivable_service` from days past the due date (S18).

## 3M. Billing B-4 use of existing tables (no migration)

B-4 adds no table and no column. It uses the DB-2A tables as follows.

- `expense_category`: reference data per branch (name, kind). Deactivate instead of delete.
- `expense`: status stored as `draft`, `approved` or `cancelled`. "Paid" and "partly paid" are derived from `v_expense_balance`, never stored. `approved_by_staff_id` and `approved_at` record the approver. `payee_name` holds the vendor, `bill_reference` the bill number, `document_id` stays empty until the attachments task (D-1).
- `expense_payment`: one row per payment, `business_date` decides the day close it belongs to.
- `day_close`: one row per branch and date. `expected_cash_paise`, `counted_cash_paise` and `variance_paise` are the cash figures. `snapshot_json` holds the per-mode table (collected, refunds, expense payments, expected, counted, difference), warnings at close and the close and reopen history. `status` is `closed` or `reopened`. A reopened day is closed again by updating the same row.
- Service rules S3 (closed day blocks payments) now also covers refund payout (`process_refund`) and expense payments. S16 is implemented in `dayclose_service.figures`.

## 3N. DB-2B additions (migration 0016_db_2b: 4 new tables, 9 altered tables, no new views)

New tables
- `diagnostic_centre` (code DGC-, branch_id, name, contact_person, phone, email, address, is_active): external centre catalogue; `external_referral.diagnostic_centre_id` (nullable FK) links a referral to it, `external_lab_name` stays.
- `therapy_template` (code TPL-, branch_id, name, body_region, note_text, modalities, is_active) and `therapy_template_exercise` (template_id, exercise_id, sets, reps, sort_order; unique per template and exercise): saved session note templates.
- `staff_pay_component` (staff_id, kind allowance or deduction, name, amount_paise, is_active; unique per staff, kind, name): default allowances and deductions read by payroll in the HR phase.

Altered tables (all additive)
- `patient`: email, blood_group (A+ ... O-, unknown), marital_status, priority (normal, high, urgent; default normal), referring_doctor, referral_centre, known_conditions. Existing `referred_by` and `referral_source_value` are untouched.
- `outcome_measure`: version (default 1), uses_region, uses_side, uses_movement, keywords.
- `measure_reading`: value is now nullable; observation_status (recorded, not_recorded, not_applicable, unable_to_assess, declined), status_reason, body_region, side (reuses BodySide: left, right, both, na), movement, method, measure_version. CHECKs: value present exactly when status is recorded; unable_to_assess and declined need a reason of 10 or more characters.
- `inventory_item`: serial_number, last_service_date, next_service_due, equipment_status (in_service, under_maintenance, out_of_service, retired). CHECK: these fields exist only when kind = equipment; next service cannot precede last service.
- `exercise`: default_sets (1 to 50), default_reps (1 to 500).
- `lab_test`: sample_type (blood, serum, urine, stool, swab, sputum, fluid, tissue, other), fasting_required, turnaround_hours (1 to 2160).
- `staff`: employment_type (full_time, part_time, contract, consultant, visiting, intern), weekly_off (comma separated weekday keys in Monday to Sunday order). `staff.department_id` already existed and is now exposed in the staff API.

Migration notes: patient and staff use plain ADD COLUMN so their expression indexes survive; other tables use batch mode and the migration saves, drops and recreates all SQLite views around the rebuild (no view definition changed).
