"""Idempotent backfill script to add missing active owner_doctor rows from assessing_doctor."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from sqlalchemy import exists, select
from sqlalchemy.orm import Session

V2_BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(V2_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(V2_BACKEND_DIR))

import app.models  # noqa: E402, F401
from app.db.session import create_db_engine, create_session_factory  # noqa: E402
from app.models.clinical import Episode, EpisodeClinician  # noqa: E402
from app.models.enums import EpisodeClinicianRole  # noqa: E402


def backfill_owner_doctor(session: Session) -> int:
    """Insert an active owner_doctor copy of active assessing_doctor for episodes lacking one."""
    has_active_owner = exists(
        select(EpisodeClinician.id).where(
            EpisodeClinician.episode_id == Episode.id,
            EpisodeClinician.role == EpisodeClinicianRole.OWNER_DOCTOR.value,
            EpisodeClinician.to_at.is_(None),
        )
    )
    episode_ids = session.scalars(
        select(Episode.id).where(~has_active_owner).order_by(Episode.id.asc())
    ).all()

    changed = 0
    for ep_id in episode_ids:
        assessing = session.scalar(
            select(EpisodeClinician)
            .where(
                EpisodeClinician.episode_id == ep_id,
                EpisodeClinician.role == EpisodeClinicianRole.ASSESSING_DOCTOR.value,
                EpisodeClinician.to_at.is_(None),
            )
            .order_by(EpisodeClinician.id.asc())
        )
        if assessing is None:
            continue
        session.add(
            EpisodeClinician(
                episode_id=ep_id,
                staff_id=assessing.staff_id,
                role=EpisodeClinicianRole.OWNER_DOCTOR.value,
                from_at=assessing.from_at,
                to_at=None,
                created_by_staff_id=assessing.created_by_staff_id,
                updated_by_staff_id=assessing.updated_by_staff_id,
            )
        )
        changed += 1

    session.flush()
    return changed


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for idempotent owner_doctor backfill."""
    parser = argparse.ArgumentParser(description="Backfill missing owner_doctor episode_clinician rows.")
    parser.add_argument("--database-url", default=None, help="Optional SQLAlchemy database URL override.")
    args = parser.parse_args(argv)

    engine = create_db_engine(args.database_url)
    session_factory = create_session_factory(engine)
    try:
        with session_factory() as session:
            with session.begin():
                changed = backfill_owner_doctor(session)
        print(f"Backfill complete. Added owner_doctor for {changed} episode(s).")
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
