"""Makes `tests/spec.py` importable from every test folder and enforces the MacBook offline boundary."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest


@pytest.fixture(autouse=True)
def _isolate_claude_and_status_env(tmp_path, monkeypatch):
    """Forbid invoking the live `claude` CLI and redirect status/Claude session paths to `tmp_path`."""
    monkeypatch.setenv("TEAM_FORBID_LIVE_CLAUDE", "1")
    monkeypatch.setenv("TEAM_SKIP_VENV_SYNC", "1")
    if "TEAM_CLAUDE_HOME" not in os.environ:
        monkeypatch.setenv("TEAM_CLAUDE_HOME", str(tmp_path / "_claude_home"))
    if "TEAM_DESKTOP_SESSIONS_DIR" not in os.environ:
        monkeypatch.setenv("TEAM_DESKTOP_SESSIONS_DIR", str(tmp_path / "_desktop_sessions"))
    if "TEAM_INSTALLED" not in os.environ:  # what a role of the plugin writes about its project goes there, never into the home folder
        monkeypatch.setenv("TEAM_INSTALLED", str(tmp_path / "_installed"))
    if "TEAM_STATUS_HOME" not in os.environ:
        monkeypatch.setenv("TEAM_STATUS_HOME", str(tmp_path / "_status_home"))


@pytest.fixture
def project(tmp_path):
    """A small project with the team in it, built fresh for the test."""
    from fixtures import Project
    return Project(tmp_path)
