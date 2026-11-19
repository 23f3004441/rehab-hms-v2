"""
Production Data Migration Engine: SQLite -> PostgreSQL
Accurately copies all domain models, schemas, and clinical records from SQLite to PostgreSQL.
Usage:
    python scripts/migrate_to_postgres.py --sqlite restore.db --postgres postgresql+psycopg://restore:7f151e640b9b2c2b790e233fbd5c3505@127.0.0.1:5435/restore
"""
import argparse
import sys
import os
import json
from pathlib import Path

# Add backend to path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from sqlalchemy import create_engine, select, text, Boolean, JSON
from app.models import Base

def clean_row_data(table, raw_row):
    """Converts SQLite types (integers for booleans, json strings) to proper PostgreSQL types."""
    cleaned = dict(raw_row)
    for col in table.columns:
        val = cleaned.get(col.name)
        if val is None:
            continue

        # Handle boolean conversion
        if isinstance(col.type, Boolean):
            if isinstance(val, int):
                cleaned[col.name] = bool(val)
            elif isinstance(val, str):
                cleaned[col.name] = val.lower() in ("true", "1", "t", "yes")

        # Handle JSON columns
        elif isinstance(col.type, JSON):
            if isinstance(val, str):
                try:
                    cleaned[col.name] = json.loads(val)
                except Exception:
                    pass

    return cleaned

def migrate(sqlite_path: str, pg_url: str):
    print(f"[*] Starting migration from SQLite ({sqlite_path}) to PostgreSQL ({pg_url})...")
    
    if not os.path.exists(sqlite_path):
        print(f"[!] Error: SQLite database file '{sqlite_path}' does not exist.")
        sys.exit(1)

    sqlite_engine = create_engine(f"sqlite:///{sqlite_path}")
    pg_engine = create_engine(pg_url)

    # 1. Recreate clean target schema in PostgreSQL
    print("[*] Recreating clean target schema in PostgreSQL matching latest models...")
    with pg_engine.connect() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
        conn.commit()
    Base.metadata.create_all(pg_engine)

    # 2. Transfer table data
    total_migrated = 0
    table_stats = []

    with pg_engine.connect() as dst_conn, sqlite_engine.connect() as src_conn:
        # Disable foreign key triggers during migration to avoid constraint order collisions
        print("[*] Setting session_replication_role = 'replica' for clean foreign-key loading...")
        dst_conn.execute(text("SET session_replication_role = 'replica';"))

        for table in Base.metadata.sorted_tables:
            table_name = table.name
            
            # Check if source table exists in SQLite
            has_table = src_conn.exec_driver_sql(
                f"SELECT name FROM sqlite_master WHERE type='table' AND name='{table_name}'"
            ).scalar()

            if not has_table:
                continue

            raw_rows = src_conn.execute(table.select()).mappings().all()
            count = len(raw_rows)

            # Clear existing data in target table
            dst_conn.execute(text(f"TRUNCATE TABLE {table_name} CASCADE"))

            if count > 0:
                cleaned_rows = [clean_row_data(table, r) for r in raw_rows]
                dst_conn.execute(table.insert(), cleaned_rows)
                total_migrated += count

            table_stats.append((table_name, count))
            print(f"  -> {table_name:30} : {count:5} records")

        # Re-enable foreign key checks
        dst_conn.execute(text("SET session_replication_role = 'origin';"))
        dst_conn.commit()

    print("\n=======================================================")
    print(f"[✓] MIGRATION COMPLETE: {total_migrated} records migrated across {len(table_stats)} tables!")
    print("=======================================================")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Migrate HospAI HMS from SQLite to PostgreSQL")
    parser.add_argument("--sqlite", default="restore.db", help="Path to SQLite database file")
    parser.add_argument("--postgres", default=os.getenv("DATABASE_URL", ""), help="Target PostgreSQL connection URL")
    args = parser.parse_args()

    if not args.postgres or "postgresql" not in args.postgres:
        print("[!] Target PostgreSQL connection URL must be specified via --postgres or DATABASE_URL env var.")
        sys.exit(1)

    migrate(args.sqlite, args.postgres)
