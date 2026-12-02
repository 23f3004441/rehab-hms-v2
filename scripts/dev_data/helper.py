"""Shared helper for optional dev-only data seeding scripts (no data seeded here)."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
from typing import Callable


REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import models
from app.core.config import settings
from app.core.database import check_alembic_head, factory, make_engine
from app.services import apply as backend_apply


_MODEL_MAP: dict[str, type] = {
    cls.__tablename__: cls
    for cls in models.Base.__subclasses__()
    if hasattr(cls, "__tablename__")
}


def require_dev_env() -> None:
    """Refuse execution unless APP_ENV is explicitly set to 'dev'."""
    if os.getenv("APP_ENV", "").strip().lower() != "dev":
        raise RuntimeError("Refusing to run dev_data script unless APP_ENV=dev.")


def dev_name(label: str) -> str:
    """Prefix generated record names with 'DEV '."""
    cleaned = label.strip()
    return cleaned if cleaned.startswith("DEV ") else f"DEV {cleaned}"


def apply_backend_action(db, action: str, payload: dict, actor: models.User) -> dict:
    """Create or mutate records exclusively through the app's backend service layer."""
    return backend_apply(db, action, payload, actor)


class DevDataRunner:
    """Executes a dev data loader or removes exactly what it previously created."""

    def __init__(self, script_name: str, manifest_path: Path | None = None):
        self.script_name = script_name
        self.manifest_path = manifest_path or (Path(__file__).resolve().parent / f".{script_name}.manifest.json")

    def run(
        self,
        *,
        db_url: str | None = None,
        remove: bool = False,
        loader: Callable[[object], list[tuple[str, str]]] | None = None,
    ) -> dict:
        require_dev_env()
        target_url = db_url or settings.DATABASE_URL
        if "restore.db" in target_url.lower():
            raise RuntimeError("Refusing to run dev_data against restore.db archive.")

        engine = make_engine(target_url)
        try:
            check_alembic_head(engine)
            session_factory = factory(engine)
            if remove:
                return self._remove_tracked(session_factory)
            if loader is None:
                raise ValueError("A loader callable is required when not running with --remove.")
            with session_factory() as db, db.begin():
                created = loader(db)
            self.manifest_path.write_text(
                json.dumps([{"table": tbl, "id": rec_id} for tbl, rec_id in created], indent=2),
                encoding="utf-8",
            )
            return {"mode": "create", "created_count": len(created), "manifest": str(self.manifest_path)}
        finally:
            engine.dispose()

    def _remove_tracked(self, session_factory) -> dict:
        if not self.manifest_path.exists():
            return {"mode": "remove", "removed_count": 0}
        entries = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        removed = 0
        with session_factory() as db, db.begin():
            for item in reversed(entries):
                cls = _MODEL_MAP.get(item["table"])
                if cls is None:
                    continue
                obj = db.get(cls, item["id"])
                if obj is not None:
                    db.delete(obj)
                    removed += 1
        self.manifest_path.unlink(missing_ok=True)
        return {"mode": "remove", "removed_count": removed}

    @staticmethod
    def build_arg_parser(description: str) -> argparse.ArgumentParser:
        parser = argparse.ArgumentParser(description=description)
        parser.add_argument("--db", default=None, help="Optional SQLite DB path (defaults to DATABASE_URL / hospai.db)")
        parser.add_argument("--remove", action="store_true", help="Remove only the records created by this script")
        return parser
