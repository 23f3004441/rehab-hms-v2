"""Shared plumbing for the demo data generator: app, clients, clock, random source, request helper."""
from __future__ import annotations

import os
import random
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

V2_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = V2_DIR / "backend"
SCRIPTS_DIR = V2_DIR / "scripts"
for _p in (str(BACKEND_DIR), str(SCRIPTS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

IST = timezone(timedelta(hours=5, minutes=30))
HEADERS = {"X-Requested-With": "hospai", "Origin": "http://testserver"}
ADMIN_USER, ADMIN_PASSWORD = "admin", "DemoAdmin!2026"


class SeedError(RuntimeError):
    pass


class Clock:
    """Sets utc_now() everywhere in the app, so history is built by living through each day in order."""

    def __init__(self) -> None:
        self.now = datetime.now(timezone.utc)
        self._real = True

    def set_local(self, day: date, hour: int, minute: int = 0) -> None:
        self.now = datetime(day.year, day.month, day.day, hour, minute, tzinfo=IST).astimezone(timezone.utc)
        self._real = False
        self._patch()

    def set_real(self) -> None:
        self._real = True
        self.now = datetime.now(timezone.utc)
        self._patch()

    def _patch(self) -> None:
        import app.core.config as config_mod

        fn = (lambda: datetime.now(timezone.utc)) if self._real else (lambda t=self.now: t)
        for name, mod in list(sys.modules.items()):
            if name.startswith("app.") and mod is not None and getattr(mod, "utc_now", None) is not None:
                if getattr(mod, "utc_now") is not fn:
                    mod.utc_now = fn
        config_mod.utc_now = fn


@dataclass
class Ctx:
    app: object
    engine: object
    rng: random.Random
    clock: Clock
    today: date
    anon: TestClient
    clients: dict = field(default_factory=dict)
    logins: dict = field(default_factory=dict)  # role key -> (username, password)
    staff: dict = field(default_factory=dict)  # group -> list of staff dicts
    services: dict = field(default_factory=dict)
    packages: list = field(default_factory=list)
    corporates: list = field(default_factory=list)
    patients: list = field(default_factory=list)
    stats: dict = field(default_factory=dict)
    pending: list = field(default_factory=list)
    open_invoices: list = field(default_factory=list)
    advances: list = field(default_factory=list)
    options: dict = field(default_factory=dict)
    exp_categories: list = field(default_factory=list)
    exp_due: list = field(default_factory=list)

    def bump(self, key: str, n: int = 1) -> None:
        self.stats[key] = self.stats.get(key, 0) + n

    def client(self, role: str) -> TestClient:
        return self.clients[role]

    def login_all(self, roles: tuple = ()) -> None:
        """Sign in once per working role (called again after the clock moves to a new day)."""
        for role, (user, pw) in self.logins.items():
            if roles and role not in roles:
                continue
            c = self.clients.get(role) or TestClient(self.app)
            res = c.post("/api/auth/login", json={"username": user, "password": pw}, headers=HEADERS)
            if res.status_code != 200:
                raise SeedError(f"login {user}: {res.status_code} {res.text}")
            self.clients[role] = c


def call(c: TestClient, method: str, url: str, body: dict | None = None, ok: tuple = (200, 201)):
    """Call one real endpoint; raise with the server message when it is refused."""
    res = c.request(method, url, json=body, headers=HEADERS)
    if res.status_code not in ok:
        raise SeedError(f"{method} {url} -> {res.status_code} {res.text[:300]}")
    return res.json() if res.content else {}


def try_call(c: TestClient, method: str, url: str, body: dict | None = None):
    """Like call, but returns (ok, data) so the simulation can skip a refused step."""
    res = c.request(method, url, json=body, headers=HEADERS)
    data = res.json() if res.content else {}
    if res.status_code not in (200, 201) and os.environ.get("SEED_DEBUG"):
        print(f"  refused {method} {url} -> {res.status_code} {res.text[:160]}")
    return res.status_code in (200, 201), data


def rupees(paise: int) -> str:
    return f"{paise // 100}.{paise % 100:02d}"
