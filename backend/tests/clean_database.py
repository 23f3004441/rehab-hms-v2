"""
Clean / Reset Script for HospAI Physiotherapy Database
Cleans all clinical and transactional records via DELETE in reverse FK dependency order.
Retains users, roles, beds (reset to Ready), inventory, and centre settings.
"""
import sys
from pathlib import Path

# Add backend to path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import make_engine
from sqlalchemy import text

DB_URL = "postgresql+psycopg://restore:RestoreProd_2026_Secure!@127.0.0.1:5432/restore"

def clean_database():
    engine = make_engine(DB_URL)
    
    with engine.begin() as conn:
        print("Cleaning clinical records in safe dependency order...")
        
        tables = [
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
            "invoices",
            "payments",
            "charges",
            "day_closes",
            "close_reopenings",
            "appointments",
            "care_plans",
            "assessments",
            "admissions",
            "audit_events",
            "idempotency_commands",
            "patients"
        ]
        
        for t in tables:
            conn.execute(text(f"DELETE FROM {t};"))
            print(f" - Cleared {t}")
            
        # Reset all beds to Ready
        conn.execute(text("UPDATE beds SET status = 'Ready';"))
        
        # Verify counts
        pt_count = conn.execute(text("SELECT count(*) FROM patients;")).scalar()
        bed_ready = conn.execute(text("SELECT count(*) FROM beds WHERE status = 'Ready';")).scalar()
        
        print("\n==========================================")
        print("DATABASE CLEAN SUCCESSFUL!")
        print(f"Total active patients: {pt_count} (Expected: 0)")
        print(f"Beds in Ready status: {bed_ready} (Expected: 20)")
        print("==========================================\n")

if __name__ == "__main__":
    clean_database()
