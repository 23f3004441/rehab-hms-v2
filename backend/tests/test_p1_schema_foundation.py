"""P1 schema foundation tests: Alembic migrations, restore.db copy safety, FK pragma setting, fresh startup."""
from pathlib import Path
import shutil
import sqlite3
import sys

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.core.database import factory, make_engine
from app.main import create_app
from app.models import Appointment, Base


REPO_ROOT = Path(__file__).resolve().parents[2]
ALEMBIC_INI = REPO_ROOT / 'alembic.ini'
RESTORE_DB = REPO_ROOT / 'restore.db'


def _alembic_cfg(db_url: str) -> Config:
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option('script_location', str(REPO_ROOT / 'alembic'))
    cfg.set_main_option('sqlalchemy.url', db_url)
    return cfg


def test_migration_empty_to_head_sqlite(tmp_path, monkeypatch):
    db_path = tmp_path / 'empty_to_head.sqlite'
    db_url = f'sqlite:///{db_path.as_posix()}'
    monkeypatch.setenv('ALEMBIC_DATABASE_URL', db_url)

    command.upgrade(_alembic_cfg(db_url), 'head')

    con = sqlite3.connect(db_path)
    try:
        tables = {
            r[0]
            for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
        }
        assert {'quotations', 'invoice_lines', 'payment_allocations'} <= tables
        # 55 baseline tables + 3 new P1 tables + alembic_version
        assert len(tables) == 59

        pt_cols = {r[1] for r in con.execute('PRAGMA table_info(patients)')}
        assert {'alt_id_type', 'alt_id_number', 'qr_token', 'qr_token_revoked_at'} <= pt_cols

        cp_cols = {r[1] for r in con.execute('PRAGMA table_info(care_plans)')}
        assert {'billing_mode', 'quotation_id', 'fee_per_session_paise', 'discount_pct', 'approved_at', 'superseded_by'} <= cp_cols
    finally:
        con.close()


def test_migration_copy_of_restore_db_preserves_every_row_count(tmp_path, monkeypatch):
    if not RESTORE_DB.exists():
        pytest.skip('restore.db not present')

    copy_path = tmp_path / 'restore_copy.sqlite'
    shutil.copy2(RESTORE_DB, copy_path)
    db_url = f'sqlite:///{copy_path.as_posix()}'
    monkeypatch.setenv('ALEMBIC_DATABASE_URL', db_url)

    con_before = sqlite3.connect(copy_path)
    try:
        base_tables = sorted(
            r[0]
            for r in con_before.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
        )
        assert len(base_tables) == 55
        before_counts = {t: con_before.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in base_tables}
    finally:
        con_before.close()

    cfg = _alembic_cfg(db_url)
    command.stamp(cfg, '0001_baseline_55_tables')
    command.upgrade(cfg, 'head')

    con_after = sqlite3.connect(copy_path)
    try:
        assert con_after.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
        for t, expected_cnt in before_counts.items():
            actual_cnt = con_after.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
            assert actual_cnt == expected_cnt, f'Row count changed for {t}: {expected_cnt} -> {actual_cnt}'

        for new_tbl in ('quotations', 'invoice_lines', 'payment_allocations'):
            assert con_after.execute(f'SELECT COUNT(*) FROM "{new_tbl}"').fetchone()[0] == 0

        adm_idxs = {r[0] for r in con_after.execute("SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='admissions'")}
        assert {'one_active_patient_stay', 'one_active_bed_stay', 'uq_admissions_admission_code'} <= adm_idxs
    finally:
        con_after.close()


def test_sqlite_foreign_keys_setting_and_orphan_rejection(tmp_path, monkeypatch):
    monkeypatch.delenv('SQLITE_FOREIGN_KEYS', raising=False)
    assert settings.sqlite_foreign_keys_enabled('sqlite:///c:/some/dir/restore.db') is False
    assert settings.sqlite_foreign_keys_enabled('sqlite:///c:/some/dir/test_fresh.sqlite') is True
    assert settings.sqlite_foreign_keys_enabled('sqlite:///:memory:') is True

    monkeypatch.setenv('SQLITE_FOREIGN_KEYS', '1')
    assert settings.sqlite_foreign_keys_enabled('sqlite:///c:/some/dir/restore.db') is True
    monkeypatch.setenv('SQLITE_FOREIGN_KEYS', '0')
    assert settings.sqlite_foreign_keys_enabled('sqlite:///c:/some/dir/test_fresh.sqlite') is False
    monkeypatch.delenv('SQLITE_FOREIGN_KEYS', raising=False)

    engine = make_engine('sqlite:///' + (tmp_path / 'fk_fresh.sqlite').as_posix())
    Base.metadata.create_all(engine)
    try:
        with engine.connect() as conn:
            assert conn.exec_driver_sql('PRAGMA foreign_keys').fetchone()[0] == 1

        with factory(engine)() as db, db.begin():
            db.add(Appointment(
                patient='nonexistent-patient',
                therapist='nonexistent-user',
                date='2026-12-02',
                time='10:00',
                duration=45,
                room='Therapy 1',
                status='Scheduled',
            ))
        pytest.fail('Expected IntegrityError for orphan Appointment when foreign_keys=ON')
    except IntegrityError:
        pass
    finally:
        engine.dispose()


def test_app_starts_cleanly_on_fresh_database(tmp_path, monkeypatch):
    monkeypatch.setenv('APP_ENV', 'test')
    monkeypatch.delenv('SQLITE_FOREIGN_KEYS', raising=False)
    db_path = tmp_path / 'fresh_app.sqlite'
    engine = make_engine('sqlite:///' + db_path.as_posix())
    app = create_app(engine)
    try:
        with TestClient(app) as client:
            r = client.get('/api/health')
            assert r.status_code == 200
        insp = inspect(engine)
        tbls = set(insp.get_table_names())
        assert {'patients', 'quotations', 'invoice_lines', 'payment_allocations'} <= tbls
        assert len(tbls) == 58
    finally:
        engine.dispose()


def _load_migrate_db():
    scripts_dir = str(REPO_ROOT / 'scripts')
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import migrate_db
    return migrate_db


EXPECTED_ZERO_VIOLATION_INDEXES = {
    'uq_patients_patient_code',
    'uq_patients_qr_token',
    'uq_episodes_episode_code',
    'uq_episodes_one_active_per_patient',
    'uq_assessments_assessment_code',
    'uq_care_plans_plan_code',
    'uq_care_plans_one_active_per_episode',
    'uq_admissions_admission_code',
    'uq_session_notes_session_code',
    'uq_charges_source_active',
    'uq_invoices_invoice_code',
    'uq_payments_receipt_code',
    'uq_discharges_discharge_code',
    'uq_discharges_episode_id',
    'uq_pharmacy_purchases_number',
}


def _all_sqlite_indexes(db_path: Path) -> set[str]:
    con = sqlite3.connect(db_path)
    try:
        return {
            r[0]
            for r in con.execute("SELECT name FROM sqlite_master WHERE type='index' AND name NOT LIKE 'sqlite_%'")
        }
    finally:
        con.close()


def _all_table_counts(db_path: Path) -> dict[str, int]:
    con = sqlite3.connect(db_path)
    try:
        tables = sorted(
            r[0]
            for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
        )
        return {t: con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in tables}
    finally:
        con.close()


def test_migrate_db_refuses_without_backup_dir(tmp_path, capsys):
    migrate_db = _load_migrate_db()
    db_path = tmp_path / 'dummy.sqlite'
    sqlite3.connect(db_path).close()

    rc = migrate_db.main(['--db', str(db_path)])
    err = capsys.readouterr().err
    assert rc != 0
    assert '--backup-dir' in err


def test_migrate_db_after_app_startup_on_restore_copy_and_idempotent_second_run(tmp_path, monkeypatch, capsys):
    if not RESTORE_DB.exists():
        pytest.skip('restore.db not present')

    migrate_db = _load_migrate_db()
    monkeypatch.setenv('APP_ENV', 'test')
    monkeypatch.delenv('SQLITE_FOREIGN_KEYS', raising=False)

    copy_path = tmp_path / 'restore_startup_copy.sqlite'
    backup_dir = tmp_path / 'backups'
    shutil.copy2(RESTORE_DB, copy_path)

    pre_counts = _all_table_counts(copy_path)
    assert len(pre_counts) == 55
    assert 'alembic_version' not in pre_counts

    # (a) Let app startup create_all + ALTER TABLE ADD COLUMN run first against the copy.
    engine = make_engine('sqlite:///' + copy_path.as_posix(), foreign_keys=False)
    try:
        with TestClient(create_app(engine)) as client:
            assert client.get('/api/health').status_code == 200
    finally:
        engine.dispose()

    post_startup_counts = _all_table_counts(copy_path)
    assert {'quotations', 'invoice_lines', 'payment_allocations'} <= set(post_startup_counts)
    assert 'alembic_version' not in post_startup_counts
    assert not (EXPECTED_ZERO_VIOLATION_INDEXES & _all_sqlite_indexes(copy_path))

    # Now run migrate_db.py on the copy.
    rc1 = migrate_db.main(['--db', str(copy_path), '--backup-dir', str(backup_dir)])
    out1 = capsys.readouterr().out
    assert rc1 == 0
    assert 'Final revision: 0002_p1_additive_schema' in out1
    assert 'Baseline stamped: yes (0001_baseline_55_tables)' in out1
    assert len(list(backup_dir.glob('restore_startup_copy.*.sqlite'))) == 1

    post_migrate_counts = _all_table_counts(copy_path)
    for tbl, cnt in pre_counts.items():
        assert post_migrate_counts[tbl] == cnt, f'Row count changed for {tbl}: {cnt} -> {post_migrate_counts[tbl]}'
    assert EXPECTED_ZERO_VIOLATION_INDEXES <= _all_sqlite_indexes(copy_path)

    con = sqlite3.connect(copy_path)
    try:
        assert con.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
        assert con.execute('SELECT version_num FROM alembic_version').fetchone()[0] == '0002_p1_additive_schema'
    finally:
        con.close()

    # (b) Second run is a clean no-op migration step.
    res2 = migrate_db.migrate_database(copy_path, backup_dir)
    assert res2['stamped_baseline'] is False
    assert res2['upgraded'] is False
    assert res2['final_revision'] == '0002_p1_additive_schema'
    assert res2['after_counts'] == post_migrate_counts
    assert len(list(backup_dir.glob('restore_startup_copy.*.sqlite'))) == 2


def test_migrate_db_empty_database_upgrades_to_head(tmp_path, capsys):
    migrate_db = _load_migrate_db()
    empty_db = tmp_path / 'empty_new.sqlite'
    backup_dir = tmp_path / 'empty_backups'
    sqlite3.connect(empty_db).close()

    rc = migrate_db.main(['--db', str(empty_db), '--backup-dir', str(backup_dir)])
    out = capsys.readouterr().out
    assert rc == 0
    assert 'Baseline stamped: no' in out
    assert 'Final revision: 0002_p1_additive_schema' in out
    assert len(list(backup_dir.glob('empty_new.*.sqlite'))) == 1

    counts = _all_table_counts(empty_db)
    assert len(counts) == 59
    assert {'quotations', 'invoice_lines', 'payment_allocations', 'alembic_version'} <= set(counts)
    assert EXPECTED_ZERO_VIOLATION_INDEXES <= _all_sqlite_indexes(empty_db)
