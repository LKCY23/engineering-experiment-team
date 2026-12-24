import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))


@pytest.fixture
def loaded(tmp_path):
    """A small project without the team's files, one task listed, and a worktree of the Developer's and the Coordinator's."""
    from _plugin import Loaded
    project = Loaded(tmp_path)
    project.add_task("S1-T3")
    project.commit("board")
    project.git("push", "-q", "origin", "main")
    project.own = project.worktree("own", "s1/t3-work")
    project.records = project.worktree("records", "records")
    return project
