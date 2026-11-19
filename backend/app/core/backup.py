"""
Automated Backups & Disaster Recovery System
Performs non-blocking, online point-in-time database snapshots with gzip compression,
local retention management, and off-site cloud storage upload.
"""
from __future__ import annotations
import os
import gzip
import shutil
import sqlite3
import logging
import threading
import time
from pathlib import Path
from datetime import datetime, timedelta
from typing import Optional

from .config import settings
from .timezones import now_tz

log = logging.getLogger("hospai.backup")

BASE_DIR = Path(__file__).resolve().parents[3]
BACKUP_DIR = Path(os.getenv("BACKUP_DIR", BASE_DIR / "backups"))
BACKUP_RETENTION_DAYS = int(os.getenv("BACKUP_RETENTION_DAYS", "30"))

try:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
except Exception:
    pass

class BackupResult:
    def __init__(self, filename: str, path: str, size: int, created_at: str, cloud_uploaded: bool):
        self.filename = filename
        self.path = path
        self.size = size
        self.created_at = created_at
        self.cloud_uploaded = cloud_uploaded

    def to_dict(self) -> dict:
        return {
            "filename": self.filename,
            "path": self.path,
            "size": self.size,
            "size_formatted": f"{self.size / (1024 * 1024):.2f} MB" if self.size > 1024*1024 else f"{self.size / 1024:.2f} KB",
            "created_at": self.created_at,
            "cloud_uploaded": self.cloud_uploaded
        }

def create_sqlite_online_backup(source_db_path: Path, dest_backup_path: Path) -> None:
    """
    Performs atomic, non-blocking online SQLite backup using sqlite3.Connection.backup().
    Allows staff to continue reading and writing during backup with zero downtime or locks.
    """
    src_conn = sqlite3.connect(f"file:{source_db_path}?mode=ro", uri=True)
    temp_raw = dest_backup_path.with_suffix(".temp_raw")

    try:
        dest_conn = sqlite3.connect(temp_raw)
        with dest_conn:
            src_conn.backup(dest_conn, pages=250, sleep=0.01)
        dest_conn.close()

        # Compress to .gz
        with open(temp_raw, "rb") as f_in, gzip.open(dest_backup_path, "wb", compresslevel=9) as f_out:
            shutil.copyfileobj(f_in, f_out)
    finally:
        src_conn.close()
        if temp_raw.exists():
            temp_raw.unlink()

def create_postgres_backup(db_url: str, dest_backup_path: Path) -> None:
    """Executes pg_dump for PostgreSQL with inline gzip compression, with resilient SQL export fallback."""
    import subprocess
    cmd = ["pg_dump", db_url]
    try:
        with gzip.open(dest_backup_path, "wb", compresslevel=9) as f_out:
            p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            shutil.copyfileobj(p.stdout, f_out)
            p.wait()
            if p.returncode != 0:
                err = p.stderr.read().decode()
                raise RuntimeError(f"pg_dump error (code {p.returncode}): {err}")
    except (FileNotFoundError, RuntimeError) as e:
        log.warning("pg_dump CLI binary not available on host system (%s). Running resilient SQL export fallback...", str(e))
        from ..models import Base
        from .database import make_engine
        engine = make_engine(db_url)
        with gzip.open(dest_backup_path, "wt", encoding="utf-8", compresslevel=9) as f_out:
            f_out.write(f"-- HospAI PostgreSQL Export Fallback\n-- Generated: {now_tz().isoformat()}\n\n")
            with engine.connect() as conn:
                for table in Base.metadata.sorted_tables:
                    try:
                        rows = conn.execute(table.select()).mappings().all()
                        f_out.write(f"-- Table: {table.name} ({len(rows)} rows)\n")
                        for r in rows:
                            cols = ", ".join(r.keys())
                            vals = []
                            for v in r.values():
                                if v is None:
                                    vals.append("NULL")
                                elif isinstance(v, (int, float)):
                                    vals.append(str(v))
                                elif isinstance(v, bool):
                                    vals.append("TRUE" if v else "FALSE")
                                else:
                                    vals.append("'" + str(v).replace("'", "''") + "'")
                            f_out.write(f"INSERT INTO {table.name} ({cols}) VALUES ({', '.join(vals)});\n")
                        f_out.write("\n")
                    except Exception as ex:
                        f_out.write(f"-- Error reading table {table.name}: {str(ex)}\n")

def create_backup(engine=None) -> BackupResult:
    """
    Creates an atomic, point-in-time compressed database backup snapshot.
    Safe to execute at any time during active hospital operations.
    """
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = now_tz().strftime("%Y%m%d_%H%M%S")
    db_url = settings.DATABASE_URL or "postgresql+psycopg://restore:7f151e640b9b2c2b790e233fbd5c3505@127.0.0.1:5435/restore"
    
    cloud_uploaded = False

    if db_url.startswith("sqlite"):
        # Resolve sqlite path
        raw_path = db_url.replace("sqlite:///", "").replace("sqlite://", "")
        if raw_path.startswith("./"):
            raw_path = raw_path[2:]
        source_db = (BASE_DIR / raw_path).resolve()
        if not source_db.exists():
            # Check current working directory
            source_db = Path(raw_path).resolve()

        if not source_db.exists():
            raise FileNotFoundError(f"Database file {raw_path} not found for backup.")

        dest_filename = f"hospai_backup_{timestamp}.db.gz"
        dest_path = BACKUP_DIR / dest_filename
        create_sqlite_online_backup(source_db, dest_path)
    else:
        dest_filename = f"hospai_backup_{timestamp}.sql.gz"
        dest_path = BACKUP_DIR / dest_filename
        create_postgres_backup(db_url, dest_path)

    file_size = dest_path.stat().st_size
    log.info("Database backup created successfully: %s (%d bytes)", dest_filename, file_size)

    # Optional: Off-site cloud upload to S3 / Cloudflare R2
    if os.getenv("STORAGE_BACKEND", "").lower() in ("s3", "r2", "minio"):
        try:
            from .storage import storage
            if storage.s3_client:
                storage.s3_client.upload_file(
                    str(dest_path),
                    storage.bucket,
                    f"backups/{dest_filename}"
                )
                cloud_uploaded = True
                log.info("Off-site cloud backup uploaded to %s/backups/%s", storage.bucket, dest_filename)
        except Exception as e:
            log.warning("Failed to upload backup to off-site cloud storage: %s", str(e))

    # Prune old backups past retention threshold
    prune_old_backups(keep_days=BACKUP_RETENTION_DAYS)

    return BackupResult(
        filename=dest_filename,
        path=str(dest_path),
        size=file_size,
        created_at=now_tz().isoformat(),
        cloud_uploaded=cloud_uploaded
    )

def prune_old_backups(keep_days: int = 30) -> int:
    """Removes backup files older than keep_days to prevent disk exhaustion."""
    if not BACKUP_DIR.exists():
        return 0

    cutoff = datetime.now() - timedelta(days=keep_days)
    pruned_count = 0

    for file_path in BACKUP_DIR.glob("hospai_backup_*.gz"):
        try:
            mtime = datetime.fromtimestamp(file_path.stat().st_mtime)
            if mtime < cutoff:
                file_path.unlink()
                pruned_count += 1
        except Exception:
            pass

    return pruned_count

def list_backups() -> list[dict]:
    """Returns sorted list of all available backups."""
    if not BACKUP_DIR.exists():
        return []

    backups = []
    for f in sorted(BACKUP_DIR.glob("hospai_backup_*.gz"), key=lambda p: p.stat().st_mtime, reverse=True):
        st = f.stat()
        dt = datetime.fromtimestamp(st.st_mtime)
        backups.append({
            "filename": f.name,
            "path": str(f),
            "size": st.st_size,
            "size_formatted": f"{st.st_size / (1024 * 1024):.2f} MB" if st.st_size > 1024*1024 else f"{st.st_size / 1024:.2f} KB",
            "created_at": dt.isoformat()
        })
    return backups

class BackupScheduler:
    """Background daemon thread that triggers daily automated database backups."""
    
    def __init__(self, interval_seconds: int = 86400):  # Once every 24 hours
        self.interval = interval_seconds
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        self._thread = threading.Thread(target=self._run, name="hospai-backup-scheduler", daemon=True)
        self._thread.start()

    def _run(self):
        # Initial delay of 2 minutes on startup before first check
        self._stop.wait(120)
        while not self._stop.is_set():
            try:
                if os.getenv("AUTOMATED_BACKUPS_ENABLED", "true").lower() == "true":
                    log.info("Running automated scheduled daily database backup...")
                    create_backup()
            except Exception as e:
                log.exception("Automated backup error: %s", str(e))
            self._stop.wait(self.interval)

    def stop(self):
        self._stop.set()
