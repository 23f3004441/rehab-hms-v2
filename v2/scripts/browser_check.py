"""Headless Edge walk-through with console error capture (Chrome DevTools Protocol over websockets).

Usage (from v2): ..\\.venv\\Scripts\\python.exe scripts\\browser_check.py --base http://127.0.0.1:8011 --user admin --password PASS --phase db2b

Each phase is a list of steps. A step is (label, action, expected_text). Actions:
  ("goto", "#/route")            open a hash route
  ("click", "visible text")      click the first button or link whose text equals the value
  ("clicktext", "partial text")  click the first table row or element containing the text
The only console error that is allowed is the favicon 404.
"""
from __future__ import annotations

import argparse
import warnings
import json
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from websockets.sync.client import connect

warnings.filterwarnings("ignore", category=DeprecationWarning)
EDGE = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"

PHASES: dict[str, list[tuple[str, tuple[str, str], str]]] = {
    "db2b": [
        ("register screen has the optional details card", ("goto", "#/patients/register"), "More details (optional)"),
        ("admin area opens from the sidebar", ("click", "Admin"), "Administration"),
        ("catalogues tab", ("click", "Catalogues"), "Services and prices"),
        ("exercise catalogue shows default sets", ("click", "Exercises"), "Default sets"),
        ("inventory catalogue shows serial number", ("click", "Inventory items"), "Serial number"),
        ("lab catalogue shows fasting", ("click", "Lab tests"), "Turnaround"),
        ("measures catalogue lists the starter measures", ("click", "Outcome measures"), "Numeric Pain Rating Scale"),
        ("diagnostic centres screen", ("click", "Diagnostic centres"), "Demo Metro Diagnostics"),
        ("therapy templates screen", ("click", "Therapy templates"), "Post knee replacement week 2"),
        ("template editor opens", ("clicktext", "Post knee replacement week 2"), "Exercises in this template"),
        ("equipment due list", ("click", "Equipment service due"), "Ultrasound therapy unit"),
        ("staff tab", ("click", "Staff"), "Add staff"),
        ("staff editor shows HR fields and pay components", ("clicktext", "therapist1"), "Allowances and default deductions"),
    ],
}


class Cdp:
    def __init__(self, ws_url: str) -> None:
        self.ws = connect(ws_url, max_size=None)
        self.next_id = 0
        self.errors: list[str] = []

    def send(self, method: str, **params):
        self.next_id += 1
        mid = self.next_id
        self.ws.send(json.dumps({"id": mid, "method": method, "params": params}))
        while True:
            msg = json.loads(self.ws.recv())
            self._note(msg)
            if msg.get("id") == mid:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error']}")
                return msg.get("result", {})

    def _note(self, msg: dict) -> None:
        method = msg.get("method")
        p = msg.get("params", {})
        if method == "Runtime.exceptionThrown":
            d = p.get("exceptionDetails", {})
            self.errors.append("exception: " + str(d.get("exception", {}).get("description") or d.get("text")))
        elif method == "Runtime.consoleAPICalled" and p.get("type") in ("error", "assert"):
            self.errors.append("console.error: " + " ".join(str(a.get("value", a.get("description", ""))) for a in p.get("args", [])))
        elif method == "Log.entryAdded":
            e = p.get("entry", {})
            if e.get("level") == "error" and "favicon" not in (e.get("url") or "") + (e.get("text") or ""):
                self.errors.append(f"log: {e.get('text')} {e.get('url') or ''}")

    def pump(self, seconds: float) -> None:
        end = time.time() + seconds
        self.ws.socket.settimeout(0.2) if hasattr(self.ws, "socket") else None
        while time.time() < end:
            try:
                self._note(json.loads(self.ws.recv(timeout=0.2)))
            except TimeoutError:
                continue

    def js(self, expression: str):
        res = self.send("Runtime.evaluate", expression=expression, returnByValue=True, awaitPromise=True)
        return res.get("result", {}).get("value")


def page_text(c: Cdp) -> str:
    return c.js("document.body ? document.body.innerText : ''") or ""


def wait_text(c: Cdp, needle: str, seconds: float = 8.0) -> bool:
    end = time.time() + seconds
    while time.time() < end:
        c.pump(0.3)
        if needle in page_text(c):
            return True
    return False


CLICK_JS = """(label) => {
  const all = Array.from(document.querySelectorAll('button, a, .split-list-btn'));
  const el = all.find((e) => e.textContent.trim() === label) || all.find((e) => e.textContent.trim().startsWith(label));
  if (!el) return false; el.click(); return true; }"""
CLICKTEXT_JS = """(label) => {
  const rows = Array.from(document.querySelectorAll('tr, li, .card'));
  const el = rows.find((e) => e.textContent.includes(label));
  if (!el) return false; el.click(); return true; }"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--user", default="admin")
    ap.add_argument("--password", required=True)
    ap.add_argument("--phase", default="db2b")
    ap.add_argument("--port", type=int, default=9333)
    args = ap.parse_args()
    profile = tempfile.mkdtemp(prefix="edge_profile_")
    proc = subprocess.Popen([EDGE, "--headless=new", f"--remote-debugging-port={args.port}", f"--user-data-dir={profile}", "--no-first-run", "--disable-gpu", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    failures = 0
    try:
        ws_url = None
        for _ in range(60):
            try:
                tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{args.port}/json"))
                ws_url = next(t["webSocketDebuggerUrl"] for t in tabs if t.get("type") == "page")
                break
            except Exception:
                time.sleep(0.5)
        if not ws_url:
            print("FAIL could not reach Edge")
            return 2
        c = Cdp(ws_url)
        for domain in ("Page", "Runtime", "Log"):
            c.send(f"{domain}.enable")
        c.send("Emulation.setDeviceMetricsOverride", width=1440, height=900, deviceScaleFactor=1, mobile=False)
        c.send("Page.navigate", url=f"{args.base}/login.html")
        wait_text(c, "Sign in", 8) or wait_text(c, "Username", 4)
        c.js(f"document.getElementById('username').value = {json.dumps(args.user)}; document.getElementById('password').value = {json.dumps(args.password)}; document.getElementById('login-form').requestSubmit();")
        if not wait_text(c, "Home", 10):
            print("FAIL login did not reach the app")
            return 1
        print("ok   login")
        for label, (kind, arg), expected in PHASES[args.phase]:
            before = len(c.errors)
            if kind == "goto":
                c.js(f"window.location.hash = {json.dumps(arg)}")
            elif kind == "click":
                if not c.js(f"({CLICK_JS})({json.dumps(arg)})"):
                    print(f"FAIL {label}: no button {arg!r}")
                    failures += 1
                    continue
            elif kind == "clicktext":
                if not c.js(f"({CLICKTEXT_JS})({json.dumps(arg)})"):
                    print(f"FAIL {label}: nothing contains {arg!r}")
                    failures += 1
                    continue
            found = wait_text(c, expected, 8)
            c.pump(0.5)
            new_errors = c.errors[before:]
            if not found or new_errors:
                failures += 1
                print(f"FAIL {label}: expected text {expected!r} {'found' if found else 'NOT found'}; console errors: {new_errors}")
            else:
                print(f"ok   {label}")
        print(f"console errors total: {len(c.errors)}")
        for e in c.errors:
            print("  ", e[:200])
        failures += len(c.errors) and 0
        return 1 if failures or c.errors else 0
    finally:
        proc.terminate()


if __name__ == "__main__":
    sys.exit(main())
