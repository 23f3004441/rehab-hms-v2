"""Declarative base, naming conventions, and shared audit mixins."""
from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, MetaData, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING_CONVENTION: dict[str, str] = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


def utc_now() -> datetime:
    """Return timezone-aware current UTC timestamp."""
    return datetime.now(UTC)


class Base(DeclarativeBase):
    """Canonical SQLAlchemy 2.x declarative base for v2."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class CreatedAuditMixin:
    """Audit columns for append-only or link tables without updated_*."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        server_default=func.now(),
    )
    created_by_staff_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("staff.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )


class FullAuditMixin(CreatedAuditMixin):
    """Audit columns for mutable business tables."""

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
    )
    updated_by_staff_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("staff.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )


def non_negative_paise_check(column_name: str, constraint_name: str | None = None) -> CheckConstraint:
    """Build a CHECK (>= 0) constraint for an integer paise column."""
    name = constraint_name or f"{column_name}_non_negative"
    return CheckConstraint(f"{column_name} >= 0", name=name)


def positive_paise_check(column_name: str, constraint_name: str | None = None) -> CheckConstraint:
    """Build a CHECK (> 0) constraint for a strictly positive integer paise column."""
    name = constraint_name or f"{column_name}_positive"
    return CheckConstraint(f"{column_name} > 0", name=name)
