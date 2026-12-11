# By-eye checklist: DB-2B (use the demo database `hospai_v2_demo_db2b.db`, log in as `admin`)

1. Patients, Register patient: a card "More details (optional)" shows email, blood group, marital status, priority, referring doctor, referral centre, known conditions.
2. Register a patient with email "bad" and save: a plain message under Email, nothing saved.
3. Register a patient with blood group O+, priority High and a known condition: saved, and the patient record lists all three.
4. Open any demo patient, Edit details, change priority to Urgent, give a reason, save: the record shows Priority: Urgent after reload.
5. Admin, Catalogues, Exercises: columns Default sets and Default reps are filled (for example Heel slides 3 and 10).
6. Add an exercise with default sets 0: refused with a message about 1 to 50.
7. Admin, Catalogues, Inventory items, open Ultrasound therapy unit: serial number, last service date, next service due and equipment status are shown.
8. In that form change Kind to Supply: the equipment boxes disappear and a one-line note explains they apply only to equipment.
9. Admin, Catalogues, Equipment service due: Ultrasound therapy unit is listed as Overdue and TENS machine and Laser therapy unit as Due soon; Treadmill and Shockwave unit are not listed. There is no Add button.
10. Admin, Catalogues, Lab tests: Fasting blood sugar shows Sample Blood, Fasting Yes, Turnaround 6.
11. Admin, Catalogues, Diagnostic centres: three centres. Add one with the same name as an existing one: refused with "already exists".
12. Admin, Catalogues, Therapy templates: three templates; open "Post knee replacement week 2": three exercises with sets and reps. Add an exercise already in the list: it is not offered in the dropdown.
13. Admin, Catalogues, Outcome measures: 12 measures (NPRS, ROM, MMT, LEFS, ODI, NDI, QUICKDASH, BERG, TUG, 6MWT, PSFS, GIRTH), each with a version.
14. Admin, Staff, open a therapist: department, employment type and weekly off days are shown; the section "Allowances and default deductions" lists Travel allowance and Provident fund with totals.
15. In that staff form add an allowance with an empty name and press Save allowances: a message asks for a name and an amount.
16. Log in as a front desk user (frontdesk1): the Admin area is not shown and the pay components cannot be opened.
