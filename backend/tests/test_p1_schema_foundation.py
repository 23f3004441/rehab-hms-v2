"""P1 schema foundation tests: Alembic migrations, restore.db copy safety, FK pragma setting, fresh startup."""
from pathlib import Path
import shutil
import sqlite3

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
