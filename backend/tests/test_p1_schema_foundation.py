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
    command.upgrade(cfg, '0002_p1_additive_schema')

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
    assert settings.sqlite_foreign_keys_enabled('sqlite:///c:/some/dir/hospai.db') is True
    assert settings.sqlite_foreign_keys_enabled('sqlite:///c:/some/dir/test_fresh.sqlite') is True
    assert settings.sqlite_foreign_keys_enabled('sqlite:///:memory:') is True
    from app.core.config import _DEFAULT_SQLITE_URL
    assert Path(_DEFAULT_SQLITE_URL.split(':///', 1)[1]).name == 'hospai.db'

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


def test_startup_refuses_database_not_at_head(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv('APP_ENV', 'test')
    monkeypatch.delenv('SQLITE_FOREIGN_KEYS', raising=False)

    # 1. Fresh empty DB (not migrated) must be refused without creating tables or seeding rows.
    empty_db = tmp_path / 'unmigrated.sqlite'
    engine = make_engine('sqlite:///' + empty_db.as_posix())
    try:
        with pytest.raises(RuntimeError) as exc_info:
            with TestClient(create_app(engine)):
                pass
        msg = str(exc_info.value) + capsys.readouterr().err
        assert 'Alembic head' in msg
        assert 'migrate_db.py' in msg
        assert _all_table_counts(empty_db) == {}
    finally:
        engine.dispose()

    # 2. DB stamped behind head (0001) must also be refused.
    behind_db = tmp_path / 'behind.sqlite'
    db_url = f'sqlite:///{behind_db.as_posix()}'
    monkeypatch.setenv('ALEMBIC_DATABASE_URL', db_url)
    command.upgrade(_alembic_cfg(db_url), '0001_baseline_55_tables')
    engine2 = make_engine(db_url)
    try:
        with pytest.raises(RuntimeError):
            with TestClient(create_app(engine2)):
                pass
    finally:
        engine2.dispose()


def test_fresh_database_via_migrate_db_create_admin_and_startup(tmp_path, monkeypatch, capsys):
    migrate_db = _load_script('migrate_db')
    create_admin = _load_script('create_admin')

    fresh_db = tmp_path / 'hospai.db'
    backup_dir = tmp_path / 'backups'
    assert not fresh_db.exists()

    # migrate_db creates the absent file, skips backup for absent DB, and upgrades to head.
    rc1 = migrate_db.main(['--db', str(fresh_db), '--backup-dir', str(backup_dir)])
    out1 = capsys.readouterr().out
    assert rc1 == 0
    assert fresh_db.exists()
    assert 'Backup skipped (fresh/empty database).' in out1
    assert 'Final revision: 0003_p1b_deferred_constraints' in out1
    assert not backup_dir.exists() or list(backup_dir.glob('*')) == []

    # Second run sees populated schema file, takes backup, and is a no-op migration.
    res2 = migrate_db.migrate_database(fresh_db, backup_dir)
    assert res2['upgraded'] is False
    assert res2['backup_path'] is not None and res2['backup_path'].exists()

    # Startup succeeds after migration; zero demo/patient/appointment/invoice records exist.
    monkeypatch.setenv('APP_ENV', 'test')
    monkeypatch.delenv('SQLITE_FOREIGN_KEYS', raising=False)
    engine = make_engine('sqlite:///' + fresh_db.as_posix())
    try:
        with TestClient(create_app(engine)) as client:
            assert client.get('/api/health').status_code == 200
        with engine.connect() as conn:
            assert conn.exec_driver_sql('PRAGMA foreign_keys').fetchone()[0] == 1
    finally:
        engine.dispose()

    counts = _all_table_counts(fresh_db)
    assert counts['patients'] == 0
    assert counts['appointments'] == 0
    assert counts['invoices'] == 0
    assert counts['users'] == 0
    assert counts['beds'] == 0
    assert counts['role_definitions'] == 0

    # create_admin creates roles/permissions + ONE admin user using ADMIN_PASSWORD env var, and refuses second run.
    monkeypatch.setenv('ADMIN_PASSWORD', 'Strong-Admin-Pass-123!')
    rc_adm1 = create_admin.main(['--db', str(fresh_db)])
    out_adm1 = capsys.readouterr().out
    assert rc_adm1 == 0
    assert "initial admin user 'admin'" in out_adm1

    after_adm = _all_table_counts(fresh_db)
    assert after_adm['users'] == 1
    assert after_adm['role_definitions'] == 9
    assert after_adm['patients'] == 0
    assert after_adm['appointments'] == 0
    assert after_adm['invoices'] == 0

    rc_adm2 = create_admin.main(['--db', str(fresh_db)])
    err_adm2 = capsys.readouterr().err
    assert rc_adm2 != 0
    assert 'already exists' in err_adm2


def test_migrated_database_matches_models_schema(tmp_path, monkeypatch):
    mig_db = tmp_path / 'from_migrations.sqlite'
    orm_db = tmp_path / 'from_models.sqlite'

    mig_url = f'sqlite:///{mig_db.as_posix()}'
    monkeypatch.setenv('ALEMBIC_DATABASE_URL', mig_url)
    command.upgrade(_alembic_cfg(mig_url), 'head')

    eng_mig = make_engine(mig_url)
    eng_orm = make_engine(f'sqlite:///{orm_db.as_posix()}')
    Base.metadata.create_all(eng_orm)
    try:
        insp_mig = inspect(eng_mig)
        insp_orm = inspect(eng_orm)

        mig_tables = set(insp_mig.get_table_names()) - {'alembic_version'}
        orm_tables = set(insp_orm.get_table_names())
        assert mig_tables == orm_tables

        for tbl in sorted(orm_tables):
            mig_cols = {c['name']: c['nullable'] for c in insp_mig.get_columns(tbl)}
            orm_cols = {c['name']: c['nullable'] for c in insp_orm.get_columns(tbl)}
            assert mig_cols == orm_cols, f'Column diff on {tbl}'

            mig_fks = {(tuple(f['constrained_columns']), f['referred_table'], tuple(f['referred_columns'])) for f in insp_mig.get_foreign_keys(tbl)}
            orm_fks = {(tuple(f['constrained_columns']), f['referred_table'], tuple(f['referred_columns'])) for f in insp_orm.get_foreign_keys(tbl)}
            assert mig_fks == orm_fks, f'FK diff on {tbl}'

            mig_chks = {c.get('sqltext') for c in insp_mig.get_check_constraints(tbl)}
            orm_chks = {c.get('sqltext') for c in insp_orm.get_check_constraints(tbl)}
            assert mig_chks == orm_chks, f'CHECK diff on {tbl}'

            mig_idxs = {(i['name'], tuple(i['column_names']), i['unique']) for i in insp_mig.get_indexes(tbl)}
            orm_idxs = {(i['name'], tuple(i['column_names']), i['unique']) for i in insp_orm.get_indexes(tbl)}
            assert mig_idxs == orm_idxs, f'Index diff on {tbl}'

        assert _all_sqlite_indexes(mig_db) == _all_sqlite_indexes(orm_db)
    finally:
        eng_mig.dispose()
        eng_orm.dispose()


def test_dev_data_helper_rules(tmp_path, monkeypatch):
    scripts_dev = str(REPO_ROOT / 'scripts')
    if scripts_dev not in sys.path:
        sys.path.insert(0, scripts_dev)
    from dev_data import helper as dev_helper

    assert dev_helper.dev_name('Sample Ward') == 'DEV Sample Ward'
    assert dev_helper.dev_name('DEV Already') == 'DEV Already'

    monkeypatch.setenv('APP_ENV', 'prod')
    with pytest.raises(RuntimeError, match='APP_ENV=dev'):
        dev_helper.require_dev_env()

    monkeypatch.setenv('APP_ENV', 'dev')
    dev_helper.require_dev_env()
    runner = dev_helper.DevDataRunner('unit_test', manifest_path=tmp_path / 'm.json')
    with pytest.raises(RuntimeError, match='restore.db'):
        runner.run(db_url='sqlite:///c:/tmp/restore.db', loader=lambda _db: [])


def _load_script(module_name: str):
    scripts_dir = str(REPO_ROOT / 'scripts')
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    return __import__(module_name)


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

EXPECTED_P1B_INDEXES = {
    'uq_pharmacy_suppliers_name_ci',
    'uq_pharmacy_medicines_name_batch_ci',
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
    migrate_db = _load_script('migrate_db')
    db_path = tmp_path / 'dummy.sqlite'
    sqlite3.connect(db_path).close()

    rc = migrate_db.main(['--db', str(db_path)])
    err = capsys.readouterr().err
    assert rc != 0
    assert '--backup-dir' in err


def test_cleanup_apply_refuses_without_backup_dir(tmp_path, capsys):
    cleanup = _load_script('cleanup_dummy_data')
    db_path = tmp_path / 'dummy.sqlite'
    sqlite3.connect(db_path).close()

    rc = cleanup.main(['--db', str(db_path), '--apply'])
    err = capsys.readouterr().err
    assert rc != 0
    assert '--backup-dir' in err


def test_migrate_db_refuses_when_preflight_has_violations(tmp_path, capsys):
    if not RESTORE_DB.exists():
        pytest.skip('restore.db not present')

    migrate_db = _load_script('migrate_db')
    copy_path = tmp_path / 'uncleaned_restore.sqlite'
    backup_dir = tmp_path / 'backups'
    shutil.copy2(RESTORE_DB, copy_path)

    rc = migrate_db.main(['--db', str(copy_path), '--backup-dir', str(backup_dir)])
    err = capsys.readouterr().err
    assert rc != 0
    assert 'Preflight found constraint violations' in err
    assert not (EXPECTED_ZERO_VIOLATION_INDEXES & _all_sqlite_indexes(copy_path))


def test_full_startup_cleanup_migrate_and_idempotency_on_restore_copy(tmp_path, monkeypatch, capsys):
    if not RESTORE_DB.exists():
        pytest.skip('restore.db not present')

    cleanup = _load_script('cleanup_dummy_data')
    migrate_db = _load_script('migrate_db')
    preflight = _load_script('preflight_constraints')

    monkeypatch.setenv('APP_ENV', 'test')
    monkeypatch.delenv('SQLITE_FOREIGN_KEYS', raising=False)

    copy_path = tmp_path / 'restore_full_flow.sqlite'
    cleanup_backups = tmp_path / 'cleanup_backups'
    mig_backups = tmp_path / 'mig_backups'
    shutil.copy2(RESTORE_DB, copy_path)

    pre_counts = _all_table_counts(copy_path)
    assert len(pre_counts) == 55
    assert 'alembic_version' not in pre_counts

    # 1. Simulate pre-P1c DDL (create_all + missing P1 columns) before cleanup and migrate_db.py.
    engine = make_engine('sqlite:///' + copy_path.as_posix(), foreign_keys=False)
    try:
        Base.metadata.create_all(engine)
        with engine.connect() as conn:
            for tbl in Base.metadata.sorted_tables:
                existing_cols = {row[1] for row in conn.exec_driver_sql(f'PRAGMA table_info({tbl.name})').fetchall()}
                for col in tbl.columns:
                    if col.name not in existing_cols:
                        conn.exec_driver_sql(f'ALTER TABLE {tbl.name} ADD COLUMN {col.name} {col.type.compile(engine.dialect)}')
            conn.commit()
    finally:
        engine.dispose()

    post_startup_counts = _all_table_counts(copy_path)
    assert {'quotations', 'invoice_lines', 'payment_allocations'} <= set(post_startup_counts)
    assert 'alembic_version' not in post_startup_counts
    assert not (EXPECTED_ZERO_VIOLATION_INDEXES & _all_sqlite_indexes(copy_path))

    # 2. Cleanup dry-run by default: reports planned changes and leaves DB untouched.
    pf_before = {r['check']: r['violations'] for r in preflight.run_preflight(copy_path)}
    rc_dry = cleanup.main(['--db', str(copy_path)])
    dry_out = capsys.readouterr().out
    assert rc_dry == 0
    assert '[DRY-RUN]' in dry_out
    assert f"orphan_payroll_deleted={pf_before['fk_hrms_payroll']}" in dry_out
    assert f"supplier_groups_merged={pf_before['uq_pharmacy_suppliers_name_ci']}" in dry_out
    assert 'supplier_rows_deleted=6' in dry_out
    assert f"medicine_groups_merged={pf_before['uq_pharmacy_medicines_name_batch_ci']}" in dry_out
    assert 'medicine_rows_deleted=23' in dry_out
    assert f"episode_care_settings_converted={pf_before['chk_episodes_recommended_cs_canonical']}" in dry_out
    assert _all_table_counts(copy_path) == post_startup_counts

    # 3. Apply cleanup with mandatory --backup-dir.
    rc_apply = cleanup.main(['--db', str(copy_path), '--apply', '--backup-dir', str(cleanup_backups)])
    apply_out = capsys.readouterr().out
    assert rc_apply == 0
    assert '[APPLIED]' in apply_out
    assert len(list(cleanup_backups.glob('restore_full_flow.pre-cleanup-*.sqlite'))) == 1

    post_cleanup_counts = _all_table_counts(copy_path)
    expected_deltas = {
        'hrms_payroll': -5,
        'pharmacy_suppliers': -6,
        'pharmacy_medicines': -23,
    }
    for tbl, cnt in post_startup_counts.items():
        delta = expected_deltas.get(tbl, 0)
        assert post_cleanup_counts[tbl] == cnt + delta, (
            f'Unexpected count for {tbl}: before={cnt}, after={post_cleanup_counts[tbl]}, expected_delta={delta}'
        )

    # Second cleanup apply is a complete no-op.
    res_clean_2 = cleanup.cleanup_database(copy_path, apply=True, backup_dir=cleanup_backups)
    assert res_clean_2['changes'] == []
    assert res_clean_2['orphan_payroll_deleted'] == 0
    assert res_clean_2['supplier_rows_deleted'] == 0
    assert res_clean_2['medicine_rows_deleted'] == 0
    assert res_clean_2['episode_care_settings_converted'] == 0

    # 4. Run migrate_db.py: preflight passes with 0 violations, upgrades cleanly to head (0003).
    rc_mig1 = migrate_db.main(['--db', str(copy_path), '--backup-dir', str(mig_backups)])
    mig_out1 = capsys.readouterr().out
    assert rc_mig1 == 0
    assert 'Baseline stamped: yes (0001_baseline_55_tables)' in mig_out1
    assert 'Preflight checks with violations: 0' in mig_out1
    assert 'Final revision: 0003_p1b_deferred_constraints' in mig_out1
    assert len(list(mig_backups.glob('restore_full_flow.*.sqlite'))) == 1

    post_migrate_counts = _all_table_counts(copy_path)
    for tbl, cnt in post_cleanup_counts.items():
        assert post_migrate_counts[tbl] == cnt
    assert (EXPECTED_ZERO_VIOLATION_INDEXES | EXPECTED_P1B_INDEXES) <= _all_sqlite_indexes(copy_path)

    pf_after = preflight.run_preflight(copy_path)
    assert sum(r['violations'] for r in pf_after) == 0

    # Second migrate_db.py run is a clean no-op.
    res_mig2 = migrate_db.migrate_database(copy_path, mig_backups)
    assert res_mig2['stamped_baseline'] is False
    assert res_mig2['upgraded'] is False
    assert res_mig2['preflight_violations'] == 0
    assert res_mig2['final_revision'] == '0003_p1b_deferred_constraints'
    assert res_mig2['after_counts'] == post_migrate_counts

    # 5. SQLITE_FOREIGN_KEYS=1 works, constraints enforce, and app starts cleanly.
    monkeypatch.setenv('SQLITE_FOREIGN_KEYS', '1')
    fk_engine = make_engine('sqlite:///' + copy_path.as_posix())
    try:
        with fk_engine.connect() as conn:
            assert conn.exec_driver_sql('PRAGMA foreign_keys').fetchone()[0] == 1
            assert conn.exec_driver_sql('PRAGMA foreign_key_check').fetchall() == []
            # Verify 0003 FK, CHECK, and unique constraints reject bad rows.
            with pytest.raises(Exception):
                conn.exec_driver_sql(
                    "INSERT INTO hrms_payroll (id, employee_id, month, working_days, present_days, leave_days, "
                    "absent_days, late_days, basic_salary, allowances, gross_salary, attendance_deduction, "
                    "deductions, net_salary, components, status, notes, created_at) "
                    "VALUES ('bad-pay','missing-emp','2026-12',26,0,0,0,0,0,0,0,0,0,0,'{}','Pending','',CURRENT_TIMESTAMP)"
                )
            with pytest.raises(Exception):
                conn.exec_driver_sql(
                    "UPDATE rehabilitation_episodes SET recommended_care_setting = 'OP' WHERE episode_code = 'EP-0001'"
                )
        with TestClient(create_app(fk_engine)) as client:
            assert client.get('/api/health').status_code == 200
    finally:
        fk_engine.dispose()


def test_migrate_db_empty_database_upgrades_to_head(tmp_path, capsys):
    migrate_db = _load_script('migrate_db')
    empty_db = tmp_path / 'empty_new.sqlite'
    backup_dir = tmp_path / 'empty_backups'
    sqlite3.connect(empty_db).close()

    rc = migrate_db.main(['--db', str(empty_db), '--backup-dir', str(backup_dir)])
    out = capsys.readouterr().out
    assert rc == 0
    assert 'Backup skipped (fresh/empty database).' in out
    assert 'Baseline stamped: no' in out
    assert 'Preflight checks with violations: 0' in out
    assert 'Final revision: 0003_p1b_deferred_constraints' in out
    assert not backup_dir.exists() or list(backup_dir.glob('*')) == []

    counts = _all_table_counts(empty_db)
    assert len(counts) == 59
    assert {'quotations', 'invoice_lines', 'payment_allocations', 'alembic_version'} <= set(counts)
    assert (EXPECTED_ZERO_VIOLATION_INDEXES | EXPECTED_P1B_INDEXES) <= _all_sqlite_indexes(empty_db)
