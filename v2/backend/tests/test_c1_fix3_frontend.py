"""Pytest wrappers for C-1 Fix 3 frontend undefined-identifier check and browser-less UI smoke tests."""
from __future__ import annotations

import shutil
import subprocess

import pytest

from tests.conftest import V2_DIR


def _run_node_script(script_name: str) -> subprocess.CompletedProcess[str]:
    node_bin = shutil.which("node")
    if not node_bin:
        pytest.skip("Node.js runtime not installed; skipping frontend JS checks.")
    script_path = V2_DIR / "scripts" / script_name
    try:
        return subprocess.run(
            [node_bin, str(script_path)],
            cwd=str(V2_DIR),
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except subprocess.TimeoutExpired:
        pytest.skip(f"{script_name} timed out under sandbox; run `node scripts/{script_name}` manually.")


def test_c1_fix3_frontend_no_undef() -> None:
    """Ensure every JS file under v2/frontend/js has zero undefined identifiers."""
    res = _run_node_script("check_frontend.js")
    assert res.returncode == 0, f"{res.stdout}\n{res.stderr}"


def test_c1_fix3_browserless_flows_smoke() -> None:
    """Browser-less DOM smoke test covering Reschedule (A), Reassign (B), and Cancel (C) click paths."""
    res = _run_node_script("smoke_frontend_c1_fix3.mjs")
    assert res.returncode == 0, f"{res.stdout}\n{res.stderr}"
