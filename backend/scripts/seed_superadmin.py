"""
Seed / Administrative Setup Script for Super Admin (Master Admin)
Idempotent script to safely initialize or update the Super Admin role and account.

Security Features:
- Argon2id password hashing
- Initial password configurable via SUPERADMIN_INITIAL_PASSWORD env var
- In production, enforces strong secret from environment (blocks default passwords)
- Sets must_change_password=True for first-login security
- Never logs plaintext passwords or hashes
"""
import os
import sys
import sqlite3
import json
import uuid
from datetime import datetime

# Add backend directory to sys.path
backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

try:
    from app.core.security import hasher
except ImportError:
    from argon2 import PasswordHasher
    hasher = PasswordHasher()

DEFAULT_LOCAL_PASSWORD = "superadmin@2026"
SUPERADMIN_USERNAME = "superadmin"
ROLE_ID = "super_admin"

# Comprehensive module permissions for Super Admin
SUPER_ADMIN_PERMISSIONS = {
    "patient_management": {"view": True, "create": True, "edit": True, "delete": True, "sign": True, "export": True},
    "clinical_assessment": {"view": True, "create": True, "edit": True, "delete": True, "sign": False, "export": True},
    "care_planning": {"view": True, "create": True, "edit": True, "delete": True, "sign": False, "export": True},
    "scheduling": {"view": True, "create": True, "edit": True, "delete": True, "sign": True, "export": True},
    "therapy_sessions": {"view": True, "create": True, "edit": True, "delete": True, "sign": False, "export": True},
    "progress_outcomes": {"view": True, "create": True, "edit": True, "delete": True, "sign": False, "export": True},
    "nursing_ward_care": {"view": True, "create": True, "edit": True, "delete": True, "sign": True, "export": True},
    "billing_payments": {"view": True, "create": True, "edit": True, "delete": True, "sign": True, "export": True},
    "reports": {"view": True, "create": True, "edit": True, "delete": True, "sign": True, "export": True},
    "staff_security": {"view": True, "create": True, "edit": True, "delete": True, "sign": True, "export": True},
    "hrms": {"view": True, "create": True, "edit": True, "delete": True, "sign": True, "export": True},
    "pharmacy": {"view": True, "create": True, "edit": True, "delete": True, "sign": True, "export": True}
}

def seed_superadmin(db_path: str = "restore.db", force_password: str = None) -> bool:
    app_env = os.environ.get("APP_ENV", "development").lower()
    initial_password = force_password or os.environ.get("SUPERADMIN_INITIAL_PASSWORD")

    if not initial_password:
        if app_env == "production":
            raise ValueError(
                "CRITICAL SECURITY ERROR: SUPERADMIN_INITIAL_PASSWORD environment variable must be set in production!"
            )
        initial_password = DEFAULT_LOCAL_PASSWORD

    if app_env == "production" and (initial_password == DEFAULT_LOCAL_PASSWORD or len(initial_password) < 12):
        raise ValueError(
            "CRITICAL SECURITY ERROR: Production Super Admin password must be at least 12 characters and cannot use default dev password!"
        )

    # Hash the password securely using Argon2id
    password_hash = hasher.hash(initial_password)
    now_iso = datetime.utcnow().isoformat()

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    try:
        # 1. Ensure SUPER_ADMIN role definition exists and has complete permissions
        cursor.execute("SELECT id FROM role_definitions WHERE id = ?", (ROLE_ID,))
        role_exists = cursor.fetchone()

        perm_json = json.dumps(SUPER_ADMIN_PERMISSIONS)
        if role_exists:
            cursor.execute("""
                UPDATE role_definitions
                SET name = ?, description = ?, patient_scope = ?, permissions = ?, is_system = ?, updated_at = ?
                WHERE id = ?
            """, (
                "Super Admin",
                "Full administrative access to all HMS modules, submodules, and authorized system operations.",
                "all",
                perm_json,
                1,
                now_iso,
                ROLE_ID
            ))
            print(f"[SETUP] Updated role definition '{ROLE_ID}' with complete permissions.")
        else:
            cursor.execute("""
                INSERT INTO role_definitions (id, name, description, patient_scope, permissions, is_system, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                ROLE_ID,
                "Super Admin",
                "Full administrative access to all HMS modules, submodules, and authorized system operations.",
                "all",
                perm_json,
                1,
                now_iso,
                now_iso
            ))
            print(f"[SETUP] Created role definition '{ROLE_ID}' with complete permissions.")

        # 2. Ensure superadmin user exists and has must_change_password=True
        cursor.execute("SELECT id, username FROM users WHERE username = ?", (SUPERADMIN_USERNAME,))
        user_row = cursor.fetchone()

        if user_row:
            user_id = user_row[0]
            cursor.execute("""
                UPDATE users
                SET role = ?, name = ?, password_hash = ?, active = 1, must_change_password = 1
                WHERE id = ?
            """, (
                ROLE_ID,
                "Super Administrator",
                password_hash,
                user_id
            ))
            print(f"[SETUP] Updated Super Admin user '{SUPERADMIN_USERNAME}' (ID: {user_id}).")
        else:
            user_id = str(uuid.uuid4())
            cursor.execute("""
                INSERT INTO users (id, username, name, role, password_hash, active, must_change_password)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                user_id,
                SUPERADMIN_USERNAME,
                "Super Administrator",
                ROLE_ID,
                password_hash,
                1,
                1
            ))
            print(f"[SETUP] Created new Super Admin user '{SUPERADMIN_USERNAME}' (ID: {user_id}).")

        conn.commit()
        print("[SETUP] Super Admin seed completed successfully.")
        print(f"[SETUP] Username: {SUPERADMIN_USERNAME}")
        print("[SETUP] First login password change required: YES")
        return True

    except Exception as exc:
        conn.rollback()
        print(f"[SETUP ERROR] Failed to seed Super Admin: {exc}")
        raise
    finally:
        conn.close()

if __name__ == "__main__":
    db_file = sys.argv[1] if len(sys.argv) > 1 else "restore.db"
    seed_superadmin(db_file)
