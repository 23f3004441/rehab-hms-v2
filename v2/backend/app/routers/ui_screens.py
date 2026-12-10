"""Auto-discovery manifest endpoint for frontend screen modules."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends

from app.core.config import FRONTEND_ROOT
from app.core.permissions import CurrentUser, get_current_user_allow_pw_change

router = APIRouter()

_SCREEN_META_RE = re.compile(r"export\s+const\s+screenMeta\s*=\s*(\{[\s\S]*?\n\});")


def _parse_screen_meta(js_text: str) -> dict[str, Any] | None:
    match = _SCREEN_META_RE.search(js_text)
    if not match:
        return None
    raw_obj = match.group(1)
    json_like = re.sub(r"(\{|,|\n)\s*([A-Za-z_][A-Za-z0-9_]*)\s*:", r'\1 "\2":', raw_obj)
    json_like = re.sub(r",\s*(\}|\])", r"\1", json_like)
    data = json.loads(json_like)
    if not isinstance(data, dict) or not data.get("id") or not data.get("sidebarGroup"):
        return None
    return data


def discover_screen_manifests(screens_dir: Path | None = None) -> list[dict[str, Any]]:
    """Scan `screens_dir` for JS files exporting `screenMeta` in sorted filename order."""
    target_dir = screens_dir or (FRONTEND_ROOT / "js" / "screens")
    if not target_dir.exists():
        return []
    entries: list[dict[str, Any]] = []
    for js_file in sorted(target_dir.glob("*.js")):
        meta = _parse_screen_meta(js_file.read_text(encoding="utf-8"))
        if meta is None:
            continue
        entries.append(
            {
                "id": str(meta["id"]),
                "sidebarGroup": str(meta["sidebarGroup"]),
                "label": str(meta.get("label") or meta["sidebarGroup"]),
                "route": meta.get("route"),
                "permission": meta.get("permission"),
                "isDefaultForGroup": bool(meta.get("isDefaultForGroup", False)),
                "modulePath": f"/js/screens/{js_file.name}",
            }
        )
    return entries


@router.get("/api/ui/screens")
def list_ui_screens(
    _ctx: CurrentUser = Depends(get_current_user_allow_pw_change),
) -> dict[str, list[dict[str, Any]]]:
    """Return discovered frontend screen declarations for shell.js dynamic loading."""
    return {"screens": discover_screen_manifests()}
