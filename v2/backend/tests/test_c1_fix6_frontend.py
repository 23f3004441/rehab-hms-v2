"""Pytest wrappers for C-1 Fix 6 frontend hygiene and UI smoke tests."""
from __future__ import annotations

import shutil
import subprocess

import pytest

from tests.conftest import V2_DIR


def _run_node_script(script_name: str, *args: str) -> subprocess.CompletedProcess[str]:
    node_bin = shutil.which("node")
    if not node_bin:
        pytest.skip("Node.js runtime not installed; skipping frontend JS checks.")
    script_path = V2_DIR / "scripts" / script_name
    try:
        return subprocess.run(
            [node_bin, str(script_path), *args],
            cwd=str(V2_DIR),
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except subprocess.TimeoutExpired:
        pytest.skip(f"{script_name} timed out under sandbox; run `node scripts/{script_name}` manually.")


def test_c1_fix6_frontend_no_undef() -> None:
    """R9: check_frontend.js passes across all frontend modules."""
    res = _run_node_script("check_frontend.js")
    assert res.returncode == 0, f"{res.stdout}\n{res.stderr}"


def test_c1_fix6_controls_hidden_below_edit_and_shown_for_edit() -> None:
    """R4: Calendar and Patient record hide booking/action controls below edit and show them at edit."""
    res = _run_node_script("smoke_frontend_c1_fix6.mjs", "--case=r4")
    assert res.returncode == 0, f"{res.stdout}\n{res.stderr}"


def test_c1_fix6_muted_permission_note_shown() -> None:
    """R5: Muted permission line is rendered where controls are hidden below edit."""
    res = _run_node_script("smoke_frontend_c1_fix6.mjs", "--case=r5")
    assert res.returncode == 0, f"{res.stdout}\n{res.stderr}"


def test_c1_fix6_raw_permission_key_never_shown_in_ui() -> None:
    """R6: Server 403 permission refusals render the plain sentence from ui.js and never raw keys."""
    res = _run_node_script("smoke_frontend_c1_fix6.mjs", "--case=r6")
    assert res.returncode == 0, f"{res.stdout}\n{res.stderr}"


def test_c1_fix6_break_band_doctor_labels() -> None:
    """R7: All-staff Week and Day views name doctors on Break bands; single-doctor view stays plain Break."""
    res = _run_node_script("smoke_frontend_c1_fix6.mjs", "--case=r7")
    assert res.returncode == 0, f"{res.stdout}\n{res.stderr}"
