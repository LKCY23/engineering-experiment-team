"""A project that `deploy.py install` wrote, with a remote: what the hooks and tools really meet in a project.

The other tests of the hooks and tools build their project by hand (`tests/fixtures.py`). This one
is built by the deployment script itself, from a team repository with its release tagged, and
its hooks and tools are run from the copies that the install put into the project.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "tests" / "deploy"))
from fixtures import Project  # noqa: E402

PLAN = "# The plan of the project\n\nVersion: 1.0\nStatus:  published\n"
MAP_FIELDS = {"author_account": "author", "ci_tests": "python -m pytest tests", "team_repository": "owner/team",
              "project_label": "p1"}


class Installed(Project):
    """A project into which the team was installed by the script, on its default branch or on a branch."""

    def __init__(self, base, team, own=None, branch=None, complete=True, commit=True,
                 first_title="the project before the team"):
        self.base = Path(base)
        self.base.mkdir(parents=True, exist_ok=True)
        self.remote = self.base / "remote.git"
        self.root = self.base / "main"
        self.bin = self.base / "bin"
        self.team = team
        self._repositories()
        files = {"README.md": "A project.\n", ".gitignore": ".scratch/\n", "src/model.py": "VALUE = 1\n",
                 "tests/test_model.py": "def test_value():\n    assert True\n"}
        files.update(own or {})
        for path, text in files.items():
            self.write(path, text)
        self.commit(first_title)
        self.git("push", "-q", "-u", "origin", "main")
        if branch:
            self.git("switch", "-q", "-c", branch)
        done = team.deploy("install", self.root)
        assert done.returncode == 0, done.stdout + done.stderr
        self.install_output = done.stdout
        if complete:
            self.set_map(**MAP_FIELDS)
        if commit:
            self.commit("start")
            self.git("push", "-q", "-u", "origin", branch or "main")

    # the hooks and tools of this project are the copies that the install wrote
    def tool(self, name, *args, cwd=None, env=None, deployed=True):
        return super().tool(name, *args, cwd=cwd, env=env, deployed=deployed)

    def hook(self, name, payload, cwd=None, env=None, deployed=True, python=None):
        return super().hook(name, payload, cwd=cwd, env=env, deployed=deployed, python=python)

    def deploy(self, command, *args):
        return self.team.deploy(command, self.root, *args)

    def ci(self, branch, title, cwd=None, tool=None):
        """What the team-check job runs on a pull request: (exit code, output)."""
        event = self.base / "event.json"
        event.write_text(json.dumps({"pull_request": {"title": title, "body": ""}}), encoding="utf-8")
        env = {"GITHUB_EVENT_NAME": "pull_request", "GITHUB_EVENT_PATH": str(event), "GITHUB_HEAD_REF": branch}
        self.fake_gh({})
        if tool is None:
            done = self.tool("check.py", "--ci", cwd=cwd, env=env)
        else:
            from fixtures import run
            done = run([sys.executable, tool, "--ci"], cwd or self.root, check=False, env=self.env(env))
        return done.returncode, done.stdout + done.stderr

    def squash(self, branch, title):
        """What GitHub's squash merge does with a branch of this checkout."""
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--squash", branch)
        self.git("commit", "-q", "-m", title)
        self.git("push", "-q", "origin", "main")
