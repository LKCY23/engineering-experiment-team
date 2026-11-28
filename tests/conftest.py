"""Makes `tests/spec.py` importable from every test folder."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest


@pytest.fixture
def project(tmp_path):
    """A small project with the team in it, built fresh for the test."""
    from fixtures import Project
    return Project(tmp_path)
