import sqlite3
import shutil
import os

DB_PATH = 'restore.db'
BAK_PATH = 'restore.db.bak_before_plan_nullable'

if not os.path.exists(BAK_PATH):
    shutil.copyfile(DB_PATH, BAK_PATH)
    print(f"Backed up {DB_PATH} to {BAK_PATH}")

con = sqlite3.connect(DB_PATH)
cur = con.cursor()

# Check existing schema
cur.execute("SELECT sql FROM sqlite_master WHERE name='appointments'")
orig_sql = cur.fetchone()[0]
print("Original schema:\n", orig_sql)

if '"plan" VARCHAR(36) NOT NULL' in orig_sql or 'plan VARCHAR(36) NOT NULL' in orig_sql:
    print("Migrating appointments table to make plan nullable...")
    
    cur.execute("PRAGMA foreign_keys=OFF;")
    cur.execute("BEGIN TRANSACTION;")
    
    new_sql = orig_sql.replace('"plan" VARCHAR(36) NOT NULL', '"plan" VARCHAR(36) NULL').replace('plan VARCHAR(36) NOT NULL', 'plan VARCHAR(36) NULL')
    new_sql = new_sql.replace('CREATE TABLE appointments (', 'CREATE TABLE appointments_new (')
    
    cur.execute(new_sql)
    
    # Get column names of appointments
    cur.execute("PRAGMA table_info(appointments)")
    cols = [r[1] for r in cur.fetchall()]
    cols_str = ", ".join([f'"{c}"' for c in cols])
    
    cur.execute(f"INSERT INTO appointments_new ({cols_str}) SELECT {cols_str} FROM appointments;")
    cur.execute("DROP TABLE appointments;")
    cur.execute("ALTER TABLE appointments_new RENAME TO appointments;")
    
    # Recreate index if any
    cur.execute("SELECT sql FROM sqlite_master WHERE type='index' AND tbl_name='appointments'")
    indexes = cur.fetchall()
    for idx in indexes:
        if idx and idx[0]:
            try:
                cur.execute(idx[0])
            except Exception as e:
                print("Index recreation warning:", e)
                
    cur.execute("COMMIT;")
    cur.execute("PRAGMA foreign_keys=ON;")
    print("Migration successful!")
else:
    print("appointments.plan is already nullable.")

cur.execute("SELECT sql FROM sqlite_master WHERE name='appointments'")
print("New schema:\n", cur.fetchone()[0])
con.close()
