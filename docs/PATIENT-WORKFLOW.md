# Patient Journey & Operational Workflow Guide
## Restore — Physiotherapy Rehabilitation Hospital Management System (Rehab-HMS)

---

### Executive Summary

This document details the end-to-end operational and clinical journey of a patient within the **Restore Physiotherapy & Rehabilitation Application** (Rehab-HMS). It maps every touchpoint—from arrival and reception intake through clinical evaluation, inpatient bed management, daily therapy documentation, progress reviews, discharge, and final financial reconciliation.

```mermaid
flowchart TD
    A([Patient Arrives at Facility]) --> B[Stage 1: Reception & Intake]
    B --> C[Stage 2: Clinical Assessment]
    C --> D[Stage 3: Goal-Based Care Plan]
    
    D --> E{Admission Pathway}
    E -- Inpatient Episode --> F[Stage 4A: Bed Allocation & Ward Stay]
    E -- Outpatient Episode --> G[Stage 4B: Therapy Appointment Booking]
    
    F --> H[Stage 5: Session Delivery & Check-in]
    G --> H
    
    H --> I[Stage 6: SOAP Note & Cryptographic Sign-Off]
    I --> J[Stage 7: Progress & Outcome Review]
    
    J --> K{Treatment Ongoing?}
    K -- Yes --> H
    K -- Goal Achieved / Episode Concluded --> L[Stage 8: Clinical Discharge & Bed Clearance]
    
    L --> M[Stage 9: Financial Settlement & Statements]
    M --> N[Stage 10: Day-End Reconciliation & Audit]
    N --> O([Patient Exits Centre / Home Care])
```

---

### Stage 1: Patient Intake & Front Desk Registration

```
[Patient / Family] ──(Arrival)──> [Reception Desk] ──(Registers Patient)──> [PostgreSQL Database]
```

#### 1.1 Trigger & Entry Points
A patient arrives at the rehabilitation centre through one of three pathways:
1. **Outpatient Referral:** Referred by orthopedic surgeons, neurologists, or general physicians for physical therapy.
2. **Direct Walk-in:** Seeking rehabilitation for musculoskeletal injuries, chronic pain, or sports trauma.
3. **Inpatient Transfer:** Post-surgical, stroke, or spinal-cord injury patients requiring 24/7 rehabilitation nursing and bed stays.

#### 1.2 Reception Responsibilities (`Role: reception` / `admin`)
- **Demographic Information Capture:**
  - Full Name, Age, Biological Sex, Primary 10-digit Phone Number.
  - Caregiver / Guardian / Emergency Contact details.
  - Primary presenting complaint or physician referral reason.
- **Mandatory Consent Acknowledgement:**
  - Front-desk staff must confirm that informed consent was obtained for recording medical data.
  - The system records `consentRecordedBy` (Staff User ID) and `consentRecordedAt` (ISO-8601 UTC timestamp).
- **Privacy Enforcement:**
  - Under reception access, clinical assessment details and patient financial ledgers are restricted and redacted.

#### 1.3 System Outputs
- Unique persistent Patient ID (`UUID`) generated in the `patients` table.
- Patient card appears in the **Patient Directory**.
- Longitudinal patient record initialized with blank clinical state.

---

### Stage 2: Initial Clinical Assessment & Baseline Examination

```
[Patient] ──(Consultation)──> [Senior Physiotherapist] ──(Documents Examination)──> [Clinical Workspace]
```

#### 2.1 Trigger
The patient is called into the examination room for their initial physiotherapy evaluation.

#### 2.2 Clinician Responsibilities (`Role: therapist` / `admin`)
- **Subjective Intake:**
  - Chief complaints, onset mechanism, injury history, medical/surgical history.
- **Objective Physical Examination:**
  - **Pain Scale:** Visual Analog Scale / Numerical Rating Scale (0 to 10).
  - **Range of Motion (ROM):** Goniometric joint angles (degrees of active/passive flexion, extension, rotation).
  - **Muscle Strength:** Manual Muscle Testing (Oxford MMT Grade 0 to 5).
  - **Gait & Balance:** Assessment of gait pattern, stride length, assistive device usage, and transfer capabilities.
  - **Standardized Outcome Measures:** Initial baseline score using validated clinical tools (e.g., Berg Balance Scale, FIM, DASH, Oswestry Disability Index).
- **Clinical Safety Precautions:**
  - Red flags, surgical contraindications, weight-bearing restrictions, and physician precautions.
- **Assessment Consultation Charge:**
  - Standard evaluation fee entered (e.g., ₹800). The fee is recorded as an integer in paise (`80000`).

#### 2.3 System Outputs
- Immutable Assessment Record created in `assessments` table.
- Author identity is derived directly from the authenticated session cookie (cannot be forged or spoofed).
- Charge posted automatically to `charges` table with source link `assessment:<id>`.

---

### Stage 3: Goal-Oriented Care Planning

```
[Assessment Findings] ──(Clinical Synthesis)──> [Functional Goals & Target Dates] ──(Care Plan Formulated)
```

#### 3.1 Clinician Responsibilities (`Role: therapist` / `admin`)
- An active care plan must be linked to an existing assessment.
- **Functional Goal Formulation:**
  - Must define a concrete, measurable rehabilitation objective (e.g., *"Achieve independent community ambulation with elbow crutches for 100 meters"*).
  - **Baseline:** Starting point (e.g., *"Bed-bound, requires maximum 2-person assistance for transfers"*).
  - **Target Milestone:** Measurable target (e.g., *"Minimal 1-person contact guard transfer to wheelchair"*).
- **Treatment Prescription:**
  - Planned frequency (e.g., *"Daily 45-min sessions, 5 days per week"*).
  - Prescribed home exercise programme (HEP) instructions.
  - Target formal clinical review date.

#### 3.2 System Outputs
- Care plan activated in `care_plans` table (`status: Active`).
- Patient unlocked for therapy session bookings and inpatient admissions.

---

### Stage 4: Pathway Selection — Inpatient Admission vs. Outpatient Care

#### Pathway A: Inpatient Admission (20-Bed Rehabilitation Ward)
1. **Bed Board Inspection:**
   - Staff navigates to **Beds & admissions**.
   - Inspects the live visual 20-bed layout:
     - **Rehab Ward A:** Beds `B-01` to `B-10`
     - **Rehab Ward B:** Beds `B-11` to `B-20`
   - Bed indicators show real-time states: **Ready** (Green), **Occupied** (Teal), or **Cleaning** (Amber).
2. **Admission Form Execution:**
   - Select an available "Ready" bed.
   - Set admission start date and agreed daily bed tariff rate (e.g., ₹1,500/day).
3. **Database Integrity Constraints:**
   - PostgreSQL advisory lock prevents race conditions during simultaneous admissions.
   - PostgreSQL partial index ensures:
     - A bed cannot have more than one active stay.
     - A patient cannot be admitted to multiple beds simultaneously.
   - Bed status flips to **Occupied**.

#### Pathway B: Outpatient Scheduling
- The patient continues residing at home and visits the facility according to their scheduled care plan frequency.

---

### Stage 5: Scheduling, Patient Arrival & Session Execution

```
[Therapy Schedule] ──(Book Slot)──> [Patient Arrives] ──(Check In)──> [Treatment Room Session]
```

#### 5.1 Appointment Booking (`Role: reception`, `therapist`, `admin`)
- Navigate to **Therapy schedule** -> Click **+ Book session**.
- Select patient, linked active care plan, treatment date, start time, and session duration (minutes).
- Assign physiotherapist and dedicated treatment area:
  - *Therapy Room 1* (Electrotherapy & Manual Therapy)
  - *Therapy Room 2* (Spinal traction & dry needling)
  - *Neuro Gym* (Parallel bars, body-weight supported treadmill)
  - *Bedside* (For high-dependency inpatients)
- **Conflict Prevention Engine:**
  - Validates that neither the practitioner nor the room is double-booked for overlapping time slots.

#### 5.2 Patient Check-in
- When the patient arrives at the department, staff clicks **Check in**.
- Status updates from `Scheduled` to `Arrived`, placing the patient in the clinician's active queue.

---

### Stage 6: Clinical Documentation & Cryptographic Sign-Off

```
[Treatment Performed] ──(SOAP Entry)──> [Session Note] ──(SHA-256 Digest)──> [Cryptographic Sign-Off]
```

#### 6.1 SOAP Clinical Note Entry (`Role: therapist` / `admin`)
Upon completion of the therapy session, the treating physiotherapist clicks **Session note**:
- **S — Subjective:** Patient-reported feedback (pain intensity, fatigue level, overnight stiffness).
- **O — Objective:** Specific interventions quantified (e.g., 3 sets of 10 quadriceps sets, 15 minutes of gait training, TENS parameters).
- **A — Assessment / Treatment:** Therapeutic response, tolerance level, muscle substitution patterns observed.
- **P — Plan:** Dosage progression, modifications for next session, prescribed home exercises.
- **Session Fee Posting:** Associated session tariff entered (e.g., ₹600).

#### 6.2 Medico-Legal Attestation & Append-Only Corrections
- **Attestation Sign-Off (`signNote`):**
  - The author checks the legal attestation acknowledgment.
  - The system computes an automated **SHA-256 content hash** of the clinical note.
  - The signature record stores author ID, timestamp, and content hash in `note_signoffs`.
- **Append-Only Corrections (`amendNote`):**
  - In compliance with medical record regulations, signed treatment notes **cannot be overwritten or deleted**.
  - Any amendments require entering a formal clinical justification and correction.
  - The correction is permanently appended in `note_amendments` while preserving the original historical record intact.

---

### Stage 7: Longitudinal Progress Review & Milestone Tracking

```
[Periodic Re-evaluation] ──(Record Review)──> [Compare with Baseline] ──(Update Goal Status)
```

#### 7.1 Objective Outcome Re-evaluation (`Role: therapist` / `admin`)
- Conducted at scheduled care plan review milestones (e.g., every 2 to 4 weeks).
- The therapist navigates to **Progress & outcomes** -> Click **+ Record review**:
  - Re-evaluates target standardized measure (e.g., Berg Balance Score improved from 28/56 to 44/56).
  - Documents functional observations and clinical trajectory.
  - Updates goal status: **Active** (Progressing) or **Achieved**.
  - Schedules next formal review date.
- Generates printed **Progress Review Reports** for referring doctors and insurance carriers.

---

### Stage 8: Clinical Discharge & Bed Cleaning Protocol

```
[Rehabilitation Completed] ──(Discharge Summary)──> [Bed to 'Cleaning'] ──(Sanitization)──> [Bed 'Ready']
```

#### 8.1 Clinical Discharge Workflow (`Role: therapist` / `admin`)
1. **Prerequisite Check:** Open/unresolved appointments for the admission must be completed or cancelled.
2. **Discharge Summary Formulation:**
   - Final functional status at discharge.
   - Comprehensive care trajectory summary.
   - Long-term home exercise maintenance instructions and follow-up consultation dates.
3. **Automated Bed Charge Posting:**
   - The system calculates elapsed calendar days (minimum one day).
   - Accrued accommodation charges post automatically to the patient's billing ledger.
   - Inpatient admission status transitions from `Active` to `Discharged`.
4. **Sanitization Safety Protocol:**
   - The evacuated bed automatically transitions to **Cleaning** status.
   - The bed is locked; no other patient can be admitted to that bed until cleaning staff complete sanitization and click **Mark ready**.

---

### Stage 9: Financial Settlement & Statements (Accounts)

```
[Patient Account] ──(Itemised Ledger)──> [Multi-Channel Receipt] ──(Statement Printed)
```

#### 9.1 Account Aggregation (`Role: accounts` / `admin`)
- Navigate to **Bills & payments**.
- The patient account transparently aggregates all posted charges:
  - Initial Assessment Fee
  - Itemized Daily Physiotherapy Sessions
  - Inpatient Accommodation Tariff
- Displays:
  - **Total Posted Charges**
  - **Total Receipts / Advances**
  - **Net Outstanding Amount Due** (or Advance Credit Balance)

#### 9.2 Payment Receipt Issuance
- Click **+ Receive payment**:
  - Enter received amount.
  - Select transaction channel: **Cash**, **UPI**, **Card**, or **Bank transfer**.
  - Enter transaction reference ID (mandatory for non-cash).
- Instant receipt printing with centre header, transaction serial number, and timestamp.
- **Ethical Discharge Policy:** Clinical discharge is independent of payment collection; an outstanding balance remains visible on the ledger without delaying clinical discharge.

---

### Stage 10: End-of-Day Financial Close & Administrator Reopening

```
[Shift End] ──(Reconcile Cash)──> [Day Close Locked] ──[Admin Reopen if Required]──> [Audit History]
```

#### 10.1 Daily Reconciliation (`Role: accounts` / `admin`)
- Navigate to **Reports & day close**.
- System calculates total collections grouped by payment method (UPI, Card, Bank, Cash).
- Accounts staff clicks **+ Reconcile a day**:
  - Enters the physical counted cash in the drawer.
  - System automatically calculates **Variance** (Counted Cash vs. Expected Cash).
  - Submits day close.
- **Book Locking:** Closing the day locks financial receipts for that date to prevent back-dated alterations.

#### 10.2 Administrator Reopening Safeguard (`Role: admin`)
- If an adjustment is required (e.g., late emergency receipt), an Administrator can click **Reopen**.
- The system mandates entering an audit reason.
- The prior close snapshot (Counted, Expected, Variance, Timestamp) is preserved in `close_reopenings`.
- Accounts can record the receipt and re-close the books with full audit visibility.

---

### Staff Role Matrix

| Capability / Action | Reception | Physiotherapist | Accounts | Administrator |
| :--- | :---: | :---: | :---: | :---: |
| Register Patients & Consent | Yes | No | No | Yes |
| View Clinical Notes & Concerns | Restricted | Yes | Redacted | Yes |
| Perform Assessments & Care Plans | No | Yes | No | Yes |
| Book Therapy Appointments | Yes | Yes | No | Yes |
| Document SOAP Notes & Sign Off | No | Yes | No | Yes |
| Append Corrections to Notes | No | Yes | No | Yes |
| Inpatient Bed Allocation | Yes | No | No | Yes |
| Clinical Discharge | No | Yes | No | Yes |
| Clear Bed Sanitization (Cleaning -> Ready) | Yes | No | No | Yes |
| Receive Payments & Print Receipts | No | No | Yes | Yes |
| View Financial Ledgers & Collections | Restricted | Restricted | Yes | Yes |
| Reconcile & Close Day | No | No | Yes | Yes |
| Reopen Closed Day Books | No | No | No | Yes |
| Manage Centre Settings & Staff Users | No | No | No | Yes |
| Inspect System Security Audit Logs | No | No | No | Yes |

