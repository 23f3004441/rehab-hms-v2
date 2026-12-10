"""FastAPI routers for HosPAI Rehab v2 with deterministic auto-discovery."""
from __future__ import annotations

import importlib
import pkgutil
from collections.abc import Iterable

from fastapi import APIRouter, FastAPI


def discover_routers(
    package_name: str = __name__,
    package_path: Iterable[str] | None = None,
) -> list[tuple[str, APIRouter]]:
    """Discover every module in `package_name` exposing a FastAPI `router` in sorted order."""
    if package_path is None:
        package = importlib.import_module(package_name)
        search_paths = list(getattr(package, "__path__", []))
    else:
        search_paths = list(package_path)

    modules = sorted(
        (info for info in pkgutil.iter_modules(search_paths) if not info.name.startswith("_")),
        key=lambda info: info.name,
    )
    found: list[tuple[str, APIRouter]] = []
    for info in modules:
        mod = importlib.import_module(f"{package_name}.{info.name}")
        router = getattr(mod, "router", None)
        if isinstance(router, APIRouter):
            found.append((info.name, router))
    return found


def register_routers(
    application: FastAPI,
    *,
    package_name: str = __name__,
    package_path: Iterable[str] | None = None,
) -> list[str]:
    """Register all discovered routers on `application` in sorted module order."""
    registered: list[str] = []
    for mod_name, router in discover_routers(package_name=package_name, package_path=package_path):
        application.include_router(router)
        registered.append(mod_name)
    return registered
