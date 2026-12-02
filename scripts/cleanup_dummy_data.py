"""Dummy-data cleanup for the 4 preflight findings before enabling P1b/P11 constraints."""
from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path
import shutil
import sqlite3
import sys


REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.reference_data import get_canonical_values, normalize_care_setting


def _timestamped_backup_path(db_path: Path, backup_dir: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    candidate = backup_dir / f"{db_path.stem}.pre-cleanup-{stamp}{db_path.suffix}"
    counter = 1
    while candidate.exists():
        candidate = backup_dir / f"{db_path.stem}.pre-cleanup-{stamp}-{counter}{db_path.suffix}"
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


def _find_fk_references(con: sqlite3.Connection, target_table: str) -> list[tuple[str, str]]:
    """Return all (child_table, fk_column) pairs referencing target_table in SQLite."""
    tables = [
        r[0]
        for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
    ]
    refs: list[tuple[str, str]] = []
    for tbl in tables:
        for fk in con.execute(f'PRAGMA foreign_key_list("{tbl}")').fetchall():
            # PRAGMA foreign_key_list columns: id, seq, table, from, to, ...
            if fk[2] == target_table:
                refs.append((tbl, fk[3]))
    return refs


def _merge_duplicate_group(
    con: sqlite3.Connection,
    *,
    table: str,
    keep_row: sqlite3.Row,
    dup_rows: list[sqlite3.Row],
    fk_refs: list[tuple[str, str]],
    apply: bool,
    changes: list[str],
    label: str,
) -> tuple[int, int]:
    """Repoint all FK references from duplicate rows to keep_row, then delete duplicates."""
    keep_id = keep_row["id"]
    repointed = 0
    deleted = 0
    for dup in dup_rows:
        dup_id = dup["id"]
        for child_tbl, fk_col in fk_refs:
            cnt = int(
                con.execute(f'SELECT COUNT(*) FROM "{child_tbl}" WHERE "{fk_col}" = ?', (dup_id,)).fetchone()[0]
            )
            if cnt > 0:
                changes.append(f"repoint {child_tbl}.{fk_col} ({cnt} row(s)) {dup_id} -> {keep_id} ({label})")
                if apply:
                    con.execute(f'UPDATE "{child_tbl}" SET "{fk_col}" = ? WHERE "{fk_col}" = ?', (keep_id, dup_id))
                repointed += cnt
        changes.append(f"delete {table} id={dup_id} ({label})")
        if apply:
            con.execute(f'DELETE FROM "{table}" WHERE id = ?', (dup_id,))
        deleted += 1
    return repointed, deleted


def _repoint_pharmacy_sales_json(
    con: sqlite3.Connection,
    dup_to_keep: dict[str, str],
    *,
    apply: bool,
    changes: list[str],
) -> int:
    """Repoint any medicine_id inside pharmacy_sales.items JSON arrays if present."""
    if not dup_to_keep:
        return 0
    has_sales = con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='pharmacy_sales'"
    ).fetchone()
    if not has_sales:
        return 0
    updated_refs = 0
    for row in con.execute("SELECT id, bill_number, items FROM pharmacy_sales").fetchall():
        raw_items = row["items"]
        if not raw_items:
            continue
        items = json.loads(raw_items) if isinstance(raw_items, str) else raw_items
        if not isinstance(items, list):
            continue
        row_changed = False
        for item in items:
            if isinstance(item, dict) and item.get("medicine_id") in dup_to_keep:
                old_id = item["medicine_id"]
                new_id = dup_to_keep[old_id]
                changes.append(f"repoint pharmacy_sales.items medicine_id ({row['bill_number']}) {old_id} -> {new_id}")
                item["medicine_id"] = new_id
                updated_refs += 1
                row_changed = True
        if row_changed and apply:
            con.execute("UPDATE pharmacy_sales SET items = ? WHERE id = ?", (json.dumps(items), row["id"]))
    return updated_refs


def cleanup_database(db_path: Path, *, apply: bool = False, backup_dir: Path | None = None) -> dict:
    """Inspect or apply the 4 targeted dummy-data cleanups on db_path."""
    if not db_path.exists():
        raise FileNotFoundError(f"Database not found: {db_path}")
    if apply and (backup_dir is None or not str(backup_dir).strip()):
        raise ValueError("--backup-dir is required when --apply is specified.")

    backup_path: Path | None = None
    if apply:
        assert backup_dir is not None
        backup_path = _backup_database(db_path, backup_dir)

    if apply:
        con = sqlite3.connect(db_path)
    else:
        con = sqlite3.connect(f"file:{db_path.resolve().as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row

    changes: list[str] = []
    orphan_payroll_deleted = 0
    supplier_groups_merged = 0
    supplier_rows_deleted = 0
    supplier_refs_repointed = 0
    medicine_groups_merged = 0
    medicine_rows_deleted = 0
    medicine_refs_repointed = 0
    episode_care_settings_converted = 0

    try:
        # 1. Delete orphan hrms_payroll rows referencing missing hrms_employees.
        orphans = con.execute(
            "SELECT id, employee_id, month, status FROM hrms_payroll "
            "WHERE employee_id NOT IN (SELECT id FROM hrms_employees) ORDER BY rowid"
        ).fetchall()
        for row in orphans:
            changes.append(
                f"delete orphan hrms_payroll id={row['id']} employee_id={row['employee_id']} month={row['month']} status={row['status']}"
            )
        orphan_payroll_deleted = len(orphans)
        if apply and orphans:
            con.execute("DELETE FROM hrms_payroll WHERE employee_id NOT IN (SELECT id FROM hrms_employees)")

        # 2. Merge duplicate pharmacy_suppliers (case-insensitive trimmed name; keep earliest row).
        sup_refs = _find_fk_references(con, "pharmacy_suppliers")
        sup_rows = con.execute(
            "SELECT id, name, created_at, rowid FROM pharmacy_suppliers "
            "ORDER BY lower(trim(name)), created_at ASC, rowid ASC"
        ).fetchall()
        sup_groups: dict[str, list[sqlite3.Row]] = {}
        for r in sup_rows:
            sup_groups.setdefault(r["name"].strip().lower(), []).append(r)
        for key, group in sup_groups.items():
            if len(group) <= 1:
                continue
            supplier_groups_merged += 1
            repointed, deleted = _merge_duplicate_group(
                con,
                table="pharmacy_suppliers",
                keep_row=group[0],
                dup_rows=group[1:],
                fk_refs=sup_refs,
                apply=apply,
                changes=changes,
                label=f"supplier={group[0]['name']}",
            )
            supplier_refs_repointed += repointed
            supplier_rows_deleted += deleted

        # 3. Merge duplicate pharmacy_medicines (case-insensitive trimmed name + batch_number; keep earliest row).
        med_refs = _find_fk_references(con, "pharmacy_medicines")
        med_rows = con.execute(
            "SELECT id, name, batch_number, created_at, rowid FROM pharmacy_medicines "
            "ORDER BY lower(trim(name)), lower(trim(batch_number)), created_at ASC, rowid ASC"
        ).fetchall()
        med_groups: dict[tuple[str, str], list[sqlite3.Row]] = {}
        for r in med_rows:
            med_groups.setdefault((r["name"].strip().lower(), (r["batch_number"] or "").strip().lower()), []).append(r)
        med_dup_to_keep: dict[str, str] = {}
        for key, group in med_groups.items():
            if len(group) <= 1:
                continue
            medicine_groups_merged += 1
            for dup in group[1:]:
                med_dup_to_keep[dup["id"]] = group[0]["id"]
            repointed, deleted = _merge_duplicate_group(
                con,
                table="pharmacy_medicines",
                keep_row=group[0],
                dup_rows=group[1:],
                fk_refs=med_refs,
                apply=apply,
                changes=changes,
                label=f"medicine={group[0]['name']}|{group[0]['batch_number']}",
            )
            medicine_refs_repointed += repointed
            medicine_rows_deleted += deleted
        medicine_refs_repointed += _repoint_pharmacy_sales_json(
            con, med_dup_to_keep, apply=apply, changes=changes
        )

        # 4. Convert legacy OP / IP values in rehabilitation_episodes.recommended_care_setting via reference_data.
        canonical_cs = set(get_canonical_values("care_settings"))
        ep_rows = con.execute(
            "SELECT id, episode_code, recommended_care_setting FROM rehabilitation_episodes "
            "WHERE recommended_care_setting IS NOT NULL ORDER BY rowid"
        ).fetchall()
        for row in ep_rows:
            raw_cs = row["recommended_care_setting"]
            if raw_cs in canonical_cs:
                continue
            canon_cs = normalize_care_setting(raw_cs, allow_blank=False)
            changes.append(
                f"convert rehabilitation_episodes {row['episode_code']} (id={row['id']}) recommended_care_setting: '{raw_cs}' -> '{canon_cs}'"
            )
            episode_care_settings_converted += 1
            if apply:
                con.execute(
                    "UPDATE rehabilitation_episodes SET recommended_care_setting = ? WHERE id = ?",
                    (canon_cs, row["id"]),
                )

        if apply:
            con.commit()
    finally:
        con.close()

    return {
        "db_path": db_path,
        "mode": "apply" if apply else "dry-run",
        "backup_path": backup_path,
        "orphan_payroll_deleted": orphan_payroll_deleted,
        "supplier_groups_merged": supplier_groups_merged,
        "supplier_rows_deleted": supplier_rows_deleted,
        "supplier_refs_repointed": supplier_refs_repointed,
        "medicine_groups_merged": medicine_groups_merged,
        "medicine_rows_deleted": medicine_rows_deleted,
        "medicine_refs_repointed": medicine_refs_repointed,
        "episode_care_settings_converted": episode_care_settings_converted,
        "changes": changes,
    }


def _print_report(res: dict) -> None:
    prefix = "APPLIED" if res["mode"] == "apply" else "DRY-RUN"
    print(f"[{prefix}] Database: {res['db_path']}")
    if res["backup_path"] is not None:
        print(f"Backup created: {res['backup_path']}")
    if not res["changes"]:
        print("Planned/applied changes: none (0 violations).")
    else:
        print(f"Changes ({len(res['changes'])}):")
        for line in res["changes"]:
            print(f"  - {line}")
    print(
        "Summary: "
        f"orphan_payroll_deleted={res['orphan_payroll_deleted']}, "
        f"supplier_groups_merged={res['supplier_groups_merged']}, "
        f"supplier_rows_deleted={res['supplier_rows_deleted']}, "
        f"supplier_refs_repointed={res['supplier_refs_repointed']}, "
        f"medicine_groups_merged={res['medicine_groups_merged']}, "
        f"medicine_rows_deleted={res['medicine_rows_deleted']}, "
        f"medicine_refs_repointed={res['medicine_refs_repointed']}, "
        f"episode_care_settings_converted={res['episode_care_settings_converted']}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Clean up dummy-data violations for the 4 deferred P1 constraints (dry-run by default)."
    )
    parser.add_argument("--db", required=True, help="Path to SQLite database file")
    parser.add_argument("--apply", action="store_true", help="Apply cleanup changes (default is read-only dry-run)")
    parser.add_argument("--backup-dir", default=None, help="Backup directory (required when --apply is set)")
    args = parser.parse_args(argv)

    db_path = Path(args.db)
    if not db_path.exists():
        print(f"Error: database not found: {db_path}", file=sys.stderr)
        return 2

    if args.apply and (not args.backup_dir or not str(args.backup_dir).strip()):
        print("Error: --backup-dir is required with --apply; refusing to modify database without a backup.", file=sys.stderr)
        return 2

    backup_dir = Path(args.backup_dir) if args.backup_dir else None
    res = cleanup_database(db_path, apply=args.apply, backup_dir=backup_dir)
    _print_report(res)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
