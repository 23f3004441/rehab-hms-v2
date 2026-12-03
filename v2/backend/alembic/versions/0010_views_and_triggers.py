"""0010 SQL views and audit_log append-only triggers.

Revision ID: 0010_views_and_triggers
Revises: 0009_staff_operations
Create Date: 2026-12-03
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0010_views_and_triggers"
down_revision = "0009_staff_operations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        sa.text(
            """
            CREATE VIEW v_invoice_balance AS
            SELECT
                i.id AS invoice_id,
                COALESCE((
                    SELECT SUM(il.line_total_paise)
                    FROM invoice_line il
                    WHERE il.invoice_id = i.id
                ), 0) AS total_paise,
                (
                    COALESCE((
                        SELECT SUM(pa.amount_paise)
                        FROM payment_allocation pa
                        JOIN payment p ON p.id = pa.payment_id
                        WHERE pa.invoice_id = i.id AND p.status = 'valid'
                    ), 0)
                    + COALESCE((
                        SELECT SUM(ca.amount_paise)
                        FROM credit_application ca
                        JOIN payment p ON p.id = ca.payment_id
                        WHERE ca.invoice_id = i.id AND p.status = 'valid'
                    ), 0)
                ) AS paid_paise,
                (
                    COALESCE((
                        SELECT SUM(il.line_total_paise)
                        FROM invoice_line il
                        WHERE il.invoice_id = i.id
                    ), 0)
                    - (
                        COALESCE((
                            SELECT SUM(pa.amount_paise)
                            FROM payment_allocation pa
                            JOIN payment p ON p.id = pa.payment_id
                            WHERE pa.invoice_id = i.id AND p.status = 'valid'
                        ), 0)
                        + COALESCE((
                            SELECT SUM(ca.amount_paise)
                            FROM credit_application ca
                            JOIN payment p ON p.id = ca.payment_id
                            WHERE ca.invoice_id = i.id AND p.status = 'valid'
                        ), 0)
                    )
                ) AS balance_paise
            FROM invoice i
            """
        )
    )

    op.execute(
        sa.text(
            """
            CREATE VIEW v_patient_balance AS
            SELECT
                pt.id AS patient_id,
                COALESCE((
                    SELECT SUM(vib.balance_paise)
                    FROM v_invoice_balance vib
                    JOIN invoice i ON i.id = vib.invoice_id
                    WHERE i.patient_id = pt.id AND i.status = 'issued'
                ), 0) AS dues_paise,
                (
                    COALESCE((
                        SELECT SUM(p.amount_paise)
                        FROM payment p
                        WHERE p.patient_id = pt.id AND p.kind = 'advance_deposit' AND p.status = 'valid'
                    ), 0)
                    - COALESCE((
                        SELECT SUM(ca.amount_paise)
                        FROM credit_application ca
                        JOIN payment p ON p.id = ca.payment_id
                        WHERE p.patient_id = pt.id AND p.kind = 'advance_deposit' AND p.status = 'valid'
                    ), 0)
                    - COALESCE((
                        SELECT SUM(r.amount_paise)
                        FROM refund r
                        JOIN payment p ON p.id = r.payment_id
                        WHERE p.patient_id = pt.id AND p.kind = 'advance_deposit' AND p.status = 'valid'
                    ), 0)
                ) AS advance_held_paise
            FROM patient pt
            """
        )
    )

    op.execute(
        sa.text(
            """
            CREATE VIEW v_payment_unallocated AS
            SELECT
                p.id AS payment_id,
                CASE
                    WHEN p.status != 'valid' THEN 0
                    ELSE (
                        p.amount_paise
                        - COALESCE((
                            SELECT SUM(pa.amount_paise)
                            FROM payment_allocation pa
                            WHERE pa.payment_id = p.id
                        ), 0)
                        - COALESCE((
                            SELECT SUM(ca.amount_paise)
                            FROM credit_application ca
                            WHERE ca.payment_id = p.id
                        ), 0)
                        - COALESCE((
                            SELECT SUM(r.amount_paise)
                            FROM refund r
                            WHERE r.payment_id = p.id
                        ), 0)
                    )
                END AS unallocated_paise
            FROM payment p
            """
        )
    )

    op.execute(
        sa.text(
            """
            CREATE VIEW v_stock_on_hand AS
            SELECT
                sb.item_id AS item_id,
                sb.id AS batch_id,
                COALESCE(SUM(sm.qty_delta), 0) AS qty_on_hand
            FROM stock_batch sb
            LEFT JOIN stock_movement sm ON sm.batch_id = sb.id
            GROUP BY sb.item_id, sb.id
            """
        )
    )

    op.execute(
        sa.text(
            """
            CREATE VIEW v_bed_state AS
            SELECT
                b.id AS bed_id,
                CASE WHEN ba.id IS NOT NULL THEN 1 ELSE 0 END AS is_occupied,
                ba.admission_id AS admission_id,
                a.patient_id AS patient_id
            FROM bed b
            LEFT JOIN bed_assignment ba ON ba.bed_id = b.id AND ba.to_at IS NULL
            LEFT JOIN admission a ON a.id = ba.admission_id
            """
        )
    )

    op.execute(
        sa.text(
            """
            CREATE VIEW v_plan_progress AS
            SELECT
                cp.id AS care_plan_id,
                COALESCE(cpv.sessions_total, 0) AS sessions_total,
                COALESCE((
                    SELECT COUNT(*)
                    FROM session s
                    WHERE s.care_plan_id = cp.id AND s.status = 'signed'
                ), 0) AS sessions_done,
                CASE
                    WHEN COALESCE(cpv.sessions_total, 0) > COALESCE((
                        SELECT COUNT(*)
                        FROM session s
                        WHERE s.care_plan_id = cp.id AND s.status = 'signed'
                    ), 0)
                    THEN COALESCE(cpv.sessions_total, 0) - COALESCE((
                        SELECT COUNT(*)
                        FROM session s
                        WHERE s.care_plan_id = cp.id AND s.status = 'signed'
                    ), 0)
                    ELSE 0
                END AS sessions_remaining
            FROM care_plan cp
            LEFT JOIN care_plan_version cpv
                ON cpv.care_plan_id = cp.id AND cpv.is_current = TRUE
            """
        )
    )

    op.execute(
        sa.text(
            """
            CREATE VIEW v_goal_summary AS
            SELECT
                e.id AS episode_id,
                COUNT(g.id) AS goals_total,
                COALESCE(SUM(CASE WHEN g.status = 'met' THEN 1 ELSE 0 END), 0) AS goals_met
            FROM episode e
            LEFT JOIN goal g ON g.episode_id = e.id
            GROUP BY e.id
            """
        )
    )

    dialect = op.get_bind().dialect.name
    if dialect == "sqlite":
        op.execute(
            sa.text(
                """
                CREATE TRIGGER tr_audit_log_no_update
                BEFORE UPDATE ON audit_log
                BEGIN
                    SELECT RAISE(ABORT, 'audit_log is append-only: UPDATE is forbidden');
                END
                """
            )
        )
        op.execute(
            sa.text(
                """
                CREATE TRIGGER tr_audit_log_no_delete
                BEFORE DELETE ON audit_log
                BEGIN
                    SELECT RAISE(ABORT, 'audit_log is append-only: DELETE is forbidden');
                END
                """
            )
        )
    elif dialect == "postgresql":
        op.execute(
            sa.text(
                """
                CREATE OR REPLACE FUNCTION fn_audit_log_immutable()
                RETURNS TRIGGER AS $$
                BEGIN
                    RAISE EXCEPTION 'audit_log is append-only: % is forbidden', TG_OP;
                END;
                $$ LANGUAGE plpgsql
                """
            )
        )
        op.execute(
            sa.text(
                """
                CREATE TRIGGER tr_audit_log_no_update
                BEFORE UPDATE ON audit_log
                FOR EACH ROW EXECUTE FUNCTION fn_audit_log_immutable()
                """
            )
        )
        op.execute(
            sa.text(
                """
                CREATE TRIGGER tr_audit_log_no_delete
                BEFORE DELETE ON audit_log
                FOR EACH ROW EXECUTE FUNCTION fn_audit_log_immutable()
                """
            )
        )
    else:
        raise NotImplementedError(f"Unsupported dialect for audit_log triggers: {dialect}")


def downgrade() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "sqlite":
        op.execute(sa.text("DROP TRIGGER IF EXISTS tr_audit_log_no_delete"))
        op.execute(sa.text("DROP TRIGGER IF EXISTS tr_audit_log_no_update"))
    elif dialect == "postgresql":
        op.execute(sa.text("DROP TRIGGER IF EXISTS tr_audit_log_no_delete ON audit_log"))
        op.execute(sa.text("DROP TRIGGER IF EXISTS tr_audit_log_no_update ON audit_log"))
        op.execute(sa.text("DROP FUNCTION IF EXISTS fn_audit_log_immutable()"))

    op.execute(sa.text("DROP VIEW IF EXISTS v_goal_summary"))
    op.execute(sa.text("DROP VIEW IF EXISTS v_plan_progress"))
    op.execute(sa.text("DROP VIEW IF EXISTS v_bed_state"))
    op.execute(sa.text("DROP VIEW IF EXISTS v_stock_on_hand"))
    op.execute(sa.text("DROP VIEW IF EXISTS v_payment_unallocated"))
    op.execute(sa.text("DROP VIEW IF EXISTS v_patient_balance"))
    op.execute(sa.text("DROP VIEW IF EXISTS v_invoice_balance"))
