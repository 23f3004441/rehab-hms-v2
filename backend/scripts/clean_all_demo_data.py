import sqlite3
import shutil
import os

DB_PATH = 'restore.db'
BAK_PATH = 'restore.db.bak_before_clean_demo'

if not os.path.exists(BAK_PATH):
    shutil.copyfile(DB_PATH, BAK_PATH)
    print(f"Backed up {DB_PATH} to {BAK_PATH}")

con = sqlite3.connect(DB_PATH)
cur = con.cursor()

# Get existing tables
cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
all_tables = {r[0] for r in cur.fetchall()}

tables_to_clear = [
    "note_amendments",
    "note_signoffs",
    "session_notes",
    "clinical_discharges",
    "progress_reviews",
    "home_visits",
    "measure_observations",
    "episode_measures",
    "shift_handovers",
    "nursing_tasks",
    "nursing_observations",
    "ward_assignments",
    "patient_assignments",
    "messaging_permissions",
    "notifications",
    "invoices",
    "payments",
    "charges",
    "day_closes",
    "close_reopenings",
    "inventory_usage_logs",
    "pharmacy_prescriptions",
    "pharmacy_sales",
    "diagnostic_requests",
    "diagnostic_referrals",
    "appointments",
    "care_plans",
    "assessments",
    "admissions",
    "rehabilitation_episodes",
    "audit_events",
    "idempotency_commands",
    "patients"
]

cur.execute("PRAGMA foreign_keys = OFF;")
cur.execute("BEGIN TRANSACTION;")

cleared_counts = {}
for tbl in tables_to_clear:
    if tbl in all_tables:
        cur.execute(f"SELECT count(*) FROM {tbl}")
        before_cnt = cur.fetchone()[0]
        cur.execute(f"DELETE FROM {tbl}")
        cleared_counts[tbl] = before_cnt
        print(f"Cleared {tbl}: {before_cnt} records removed")

# Reset all beds to Ready
if 'beds' in all_tables:
    cur.execute("UPDATE beds SET status = 'Ready'")
    print("Reset all beds to Ready")

cur.execute("COMMIT;")
cur.execute("PRAGMA foreign_keys = ON;")

# Verification
print("\n=== VERIFICATION AFTER CLEANING ===")
for tbl in ["patients", "rehabilitation_episodes", "appointments", "care_plans", "admissions", "charges", "payments", "invoices"]:
    if tbl in all_tables:
        cur.execute(f"SELECT count(*) FROM {tbl}")
        cnt = cur.fetchone()[0]
        print(f"{tbl}: {cnt} (Expected: 0)")

cur.execute("SELECT count(*), status FROM beds GROUP BY status")
bed_summary = cur.fetchall()
print("Beds status:", bed_summary)

cur.execute("SELECT count(*) FROM users")
print("Retained users:", cur.fetchone()[0])

con.close()
print("\nALL SAMPLE AND DEMO DATA SUCCESSFULLY REMOVED!")
