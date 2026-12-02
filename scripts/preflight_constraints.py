"""Read-only preflight check for planned P1/P11 unique indexes, foreign keys, and CHECK constraints."""
from __future__ import annotations

import argparse
from pathlib import Path
import sqlite3
import sys


def _open_ro(db_path: Path) -> sqlite3.Connection:
    uri = f"file:{db_path.resolve().as_posix()}?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    con.row_factory = sqlite3.Row
    return con


def run_preflight(db_path: Path) -> list[dict]:
    con = _open_ro(db_path)
    results: list[dict] = []

    def add(name: str, kind: str, rows: list, ids: list[str] | None = None):
        sample = ids if ids is not None else [str(r[0]) for r in rows[:5]]
        results.append({
            "check": name,
            "kind": kind,
            "violations": len(rows),
            "sample_ids": sample[:5],
        })

    try:
        # 1. Foreign key orphan check
        fk_rows = con.execute("PRAGMA foreign_key_check").fetchall()
        by_table: dict[str, list[str]] = {}
        for r in fk_rows:
            tbl = r["table"]
            by_table.setdefault(tbl, []).append(f"rowid={r['rowid']}->parent={r['parent']}")
        if not by_table:
            add("fk_all_tables", "FK", [])
        else:
            for tbl, ids in sorted(by_table.items()):
                add(f"fk_{tbl}", "FK", ids, ids)

        # 2. Planned unique indexes
        unique_queries = [
            ("uq_patients_patient_code", "SELECT COALESCE(patient_code, id), COUNT(*) c FROM patients WHERE patient_code IS NOT NULL AND patient_code != '' GROUP BY patient_code HAVING c > 1"),
            ("uq_patients_aadhaar_number", "SELECT COALESCE(patient_code, id), COUNT(*) c FROM patients WHERE aadhaar_number IS NOT NULL AND aadhaar_number != '' GROUP BY aadhaar_number HAVING c > 1"),
            ("uq_episodes_episode_code", "SELECT episode_code, COUNT(*) c FROM rehabilitation_episodes WHERE episode_code IS NOT NULL AND episode_code != '' GROUP BY episode_code HAVING c > 1"),
            ("uq_episodes_one_active_per_patient", "SELECT patient, COUNT(*) c FROM rehabilitation_episodes WHERE status = 'Active' GROUP BY patient HAVING c > 1"),
            ("uq_assessments_assessment_code", "SELECT assessment_code, COUNT(*) c FROM assessments WHERE assessment_code IS NOT NULL AND assessment_code != '' GROUP BY assessment_code HAVING c > 1"),
            ("uq_care_plans_plan_code", "SELECT plan_code, COUNT(*) c FROM care_plans WHERE plan_code IS NOT NULL AND plan_code != '' GROUP BY plan_code HAVING c > 1"),
            ("uq_care_plans_one_active_per_episode", "SELECT episode_id, COUNT(*) c FROM care_plans WHERE status = 'Active' AND episode_id IS NOT NULL GROUP BY episode_id HAVING c > 1"),
            ("uq_admissions_admission_code", "SELECT admission_code, COUNT(*) c FROM admissions WHERE admission_code IS NOT NULL AND admission_code != '' GROUP BY admission_code HAVING c > 1"),
            ("uq_admissions_one_active_patient", "SELECT patient, COUNT(*) c FROM admissions WHERE status = 'Active' GROUP BY patient HAVING c > 1"),
            ("uq_admissions_one_active_bed", "SELECT bed, COUNT(*) c FROM admissions WHERE status = 'Active' GROUP BY bed HAVING c > 1"),
            ("uq_session_notes_session_code", "SELECT session_code, COUNT(*) c FROM session_notes WHERE session_code IS NOT NULL AND session_code != '' GROUP BY session_code HAVING c > 1"),
            ("uq_session_notes_appointment", "SELECT appointment, COUNT(*) c FROM session_notes WHERE appointment IS NOT NULL AND appointment != '' GROUP BY appointment HAVING c > 1"),
            ("uq_discharges_discharge_code", "SELECT discharge_code, COUNT(*) c FROM clinical_discharges WHERE discharge_code IS NOT NULL AND discharge_code != '' GROUP BY discharge_code HAVING c > 1"),
            ("uq_discharges_episode_id", "SELECT episode_id, COUNT(*) c FROM clinical_discharges WHERE episode_id IS NOT NULL AND episode_id != '' GROUP BY episode_id HAVING c > 1"),
            ("uq_hrms_employees_user_id", "SELECT user_id, COUNT(*) c FROM hrms_employees WHERE user_id IS NOT NULL AND user_id != '' GROUP BY user_id HAVING c > 1"),
            ("uq_pharmacy_suppliers_name_ci", "SELECT lower(trim(name)) || ' (x' || COUNT(*) || ')' FROM pharmacy_suppliers GROUP BY lower(trim(name)) HAVING COUNT(*) > 1"),
            ("uq_pharmacy_medicines_name_batch_ci", "SELECT lower(trim(name)) || '|' || lower(trim(batch_number)) || ' (x' || COUNT(*) || ')' FROM pharmacy_medicines GROUP BY lower(trim(name)), lower(trim(batch_number)) HAVING COUNT(*) > 1"),
            ("uq_pharmacy_purchases_number", "SELECT purchase_number, COUNT(*) c FROM pharmacy_purchases WHERE purchase_number IS NOT NULL AND purchase_number != '' GROUP BY purchase_number HAVING c > 1"),
        ]
        for name, sql in unique_queries:
            rows = con.execute(sql).fetchall()
            add(name, "UNIQUE", rows)

        # 3. Planned CHECK constraints
        check_queries = [
            ("chk_patients_aadhaar_12_digits", "SELECT COALESCE(patient_code, id) FROM patients WHERE aadhaar_number IS NOT NULL AND aadhaar_number != '' AND (length(aadhaar_number) != 12 OR aadhaar_number GLOB '*[^0-9]*')"),
            ("chk_episodes_recommended_cs_canonical", "SELECT id FROM rehabilitation_episodes WHERE recommended_care_setting NOT IN ('OPD','IPD','Home')"),
            ("chk_assessments_status", "SELECT id FROM assessments WHERE status NOT IN ('Waiting','Draft','Pending review','Awaiting review','Signed','Returned')"),
            ("chk_care_plans_status", "SELECT id FROM care_plans WHERE status NOT IN ('Draft','Active','Completed','Superseded','Discontinued')"),
            ("chk_care_plans_total_sessions", "SELECT id FROM care_plans WHERE total_sessions IS NOT NULL AND (total_sessions < 1 OR total_sessions > 100)"),
            ("chk_appointments_duration", "SELECT id FROM appointments WHERE duration < 15 OR duration > 180"),
            ("chk_appointments_status", "SELECT id FROM appointments WHERE status NOT IN ('Scheduled','Booked','Arrived','In session','Completed','Cancelled','No-show')"),
            ("chk_session_notes_pain_range", "SELECT id FROM session_notes WHERE (pain_before IS NOT NULL AND (pain_before < 0 OR pain_before > 10)) OR (pain_after IS NOT NULL AND (pain_after < 0 OR pain_after > 10))"),
            ("chk_beds_housekeeping_status", "SELECT id FROM beds WHERE status NOT IN ('Ready','Cleaning')"),
            ("chk_admissions_status", "SELECT id FROM admissions WHERE status NOT IN ('Active','Discharged')"),
            ("chk_invoices_total_nonneg", "SELECT id FROM invoices WHERE total < 0"),
            ("chk_invoices_status", "SELECT id FROM invoices WHERE status NOT IN ('Unpaid','Partial','Paid','Void')"),
            ("chk_payments_amount_pos", "SELECT id FROM payments WHERE amount <= 0"),
            ("chk_payments_method", "SELECT id FROM payments WHERE method NOT IN ('Cash','UPI','Card','Bank transfer','Insurance')"),
        ]
        for name, sql in check_queries:
            rows = con.execute(sql).fetchall()
            add(name, "CHECK", rows)
    finally:
        con.close()

    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only DB constraint preflight check.")
    parser.add_argument("--db", default=str(Path(__file__).resolve().parents[1] / "restore.db"), help="Path to SQLite DB")
    args = parser.parse_args()
    db_path = Path(args.db)
    if not db_path.exists():
        print(f"Database not found: {db_path}", file=sys.stderr)
        return 2

    results = run_preflight(db_path)
    total_v = sum(1 for r in results if r["violations"] > 0)
    print(f"Preflight checked {len(results)} constraints on {db_path.name} (mode=ro); checks with violations: {total_v}")
    for r in results:
        ids_str = ", ".join(r["sample_ids"]) if r["sample_ids"] else "-"
        print(f"[{r['kind']}] {r['check']}: {r['violations']} | sample: {ids_str}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
