"""Safe SQLite database migration helper with mandatory backup for populated databases."""
from __future__ import annotations

import argparse
from datetime import datetime
import os
from pathlib import Path
import shutil
import sqlite3
import sys

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from preflight_constraints import run_preflight

ALEMBIC_INI = REPO_ROOT / "alembic.ini"
BASELINE_REVISION = "0001_baseline_55_tables"


def _sqlite_table_counts(db_path: Path) -> dict[str, int]:
    """Return sorted {table_name: row_count} for all non-internal SQLite tables."""
    con = sqlite3.connect(db_path)
    try:
        tables = [
            r[0]
            for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
        ]
        return {tbl: int(con.execute(f'SELECT COUNT(*) FROM "{tbl}"').fetchone()[0]) for tbl in tables}
    finally:
        con.close()


def _current_alembic_revision(db_path: Path) -> str | None:
    con = sqlite3.connect(db_path)
    try:
        has_tbl = con.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='alembic_version'"
        ).fetchone()
        if not has_tbl:
            return None
        row = con.execute("SELECT version_num FROM alembic_version LIMIT 1").fetchone()
        return str(row[0]) if row else None
    finally:
        con.close()


def _timestamped_backup_path(db_path: Path, backup_dir: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    candidate = backup_dir / f"{db_path.stem}.{stamp}{db_path.suffix}"
    counter = 1
    while candidate.exists():
        candidate = backup_dir / f"{db_path.stem}.{stamp}-{counter}{db_path.suffix}"
        counter += 1
    return candidate


def _backup_database(db_path: Path, backup_dir: Path) -> Path:
    backup_dir.mkdir(parents=True, exist_ok=True)
    backup_path = _timestamped_backup_path(db_path, backup_dir)
    shutil.copy2(db_path, backup_path)
    for sidecar in ("-wal", "-shm"):
        sidecar_src = Path(f"{db_path}{sidecar}")
        if sidecar_src.exists():
            shutil.copy2(sidecar_src, Path(f"{backup_path}{sidecar}"))
    return backup_path


def _alembic_config(db_path: Path) -> Config:
    db_url = f"sqlite:///{db_path.resolve().as_posix()}"
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("script_location", str(REPO_ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    cfg.cmd_opts = argparse.Namespace(x=[f"db_url={db_url}"])
    return cfg


def migrate_database(db_path: Path, backup_dir: Path) -> dict:
    """Create absent db_path, back up only if populated, check preflight, and upgrade to head."""
    created_file = False
    backup_path: Path | None = None

    if not db_path.exists():
        db_path.parent.mkdir(parents=True, exist_ok=True)
        sqlite3.connect(db_path).close()
        created_file = True
    elif db_path.stat().st_size > 0:
        backup_path = _backup_database(db_path, backup_dir)

    before_counts = _sqlite_table_counts(db_path)
    has_alembic_table = "alembic_version" in before_counts
    before_rev = _current_alembic_revision(db_path)

    cfg = _alembic_config(db_path)
    head_rev = ScriptDirectory.from_config(cfg).get_current_head()

    prev_env_url = os.environ.get("ALEMBIC_DATABASE_URL")
    os.environ["ALEMBIC_DATABASE_URL"] = f"sqlite:///{db_path.resolve().as_posix()}"
    stamped_baseline = False
    upgraded = False
    violating: list[dict] = []
    try:
        is_empty_db = len(before_counts) == 0
        if not is_empty_db and not has_alembic_table:
            command.stamp(cfg, BASELINE_REVISION)
            stamped_baseline = True

        if not is_empty_db:
            preflight_results = run_preflight(db_path)
            violating = [r for r in preflight_results if r["violations"] > 0]
            if violating:
                details = "; ".join(f"{r['check']}={r['violations']}" for r in violating)
                raise ValueError(f"Preflight found constraint violations ({details}); refusing to apply migrations.")

        if before_rev != head_rev:
            command.upgrade(cfg, "head")
            upgraded = True
    finally:
        if prev_env_url is None:
            os.environ.pop("ALEMBIC_DATABASE_URL", None)
        else:
            os.environ["ALEMBIC_DATABASE_URL"] = prev_env_url

    after_counts = _sqlite_table_counts(db_path)
    final_rev = _current_alembic_revision(db_path)

    return {
        "db_path": db_path,
        "created_file": created_file,
        "backup_path": backup_path,
        "stamped_baseline": stamped_baseline,
        "upgraded": upgraded,
        "before_revision": before_rev,
        "final_revision": final_rev,
        "preflight_violations": len(violating),
        "before_counts": before_counts,
        "after_counts": after_counts,
    }


def _print_report(res: dict) -> None:
    print(f"Database: {res['db_path']}")
    if res["backup_path"] is not None:
        print(f"Backup created: {res['backup_path']}")
    else:
        print("Backup skipped (fresh/empty database).")
    print(f"Baseline stamped: {'yes (' + BASELINE_REVISION + ')' if res['stamped_baseline'] else 'no'}")
    print(f"Preflight checks with violations: {res['preflight_violations']}")
    print(f"Final revision: {res['final_revision']}")
    print("Per-table row counts (before -> after):")
    all_tables = sorted(set(res["before_counts"]) | set(res["after_counts"]))
    for tbl in all_tables:
        before_val = res["before_counts"].get(tbl, "-")
        after_val = res["after_counts"].get(tbl, "-")
        print(f"  {tbl}: {before_val} -> {after_val}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Safely back up a SQLite database (if populated), run preflight checks, and upgrade to Alembic head."
    )
    parser.add_argument("--db", required=True, help="Path to SQLite database file to create or migrate")
    parser.add_argument("--backup-dir", default=None, help="Directory where timestamped backups are saved when DB has data")
    args = parser.parse_args(argv)

    if not args.backup_dir or not str(args.backup_dir).strip():
        print("Error: --backup-dir is required; refusing to run without a backup directory.", file=sys.stderr)
        return 2

    db_path = Path(args.db)
    backup_dir = Path(args.backup_dir)

    try:
        res = migrate_database(db_path, backup_dir)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    _print_report(res)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
