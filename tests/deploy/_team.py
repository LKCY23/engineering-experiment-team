"""Builds what the deployment script works on, fresh in a temporary folder: a team repository
with release tags, made from this repository's files as they are, and an empty project.
"""
from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))
from fixtures import clean_environment  # noqa: E402
SOURCES = ("agents", "skills", "hooks", "ci", "tools", "templates")
ROLES = ("coordinator", "developer", "experimenter", "reviewer", "mathematician", "librarian", "analyst")


def git(folder, *args, check=True):
    done = subprocess.run(["git", "-C", str(folder)] + [str(arg) for arg in args], capture_output=True, text=True,
                          env=clean_environment())
    if check and done.returncode != 0:
        raise AssertionError("git %s failed in %s:\n%s" % (args, folder, done.stderr))
    return done.stdout.rstrip("\n")


def new_repository(folder):
    folder.mkdir(parents=True)
    git(folder, "init", "-q", "-b", "main")
    for key, value in (("user.email", "team@example.invalid"), ("user.name", "Team Test"), ("commit.gpgsign", "false"),
                       ("tag.gpgsign", "false")):
        git(folder, "config", key, value)


class Team:
    """A copy of the team repository with its first release tagged."""

    def __init__(self, base):
        self.root = Path(base) / "team"
        new_repository(self.root)
        for name in SOURCES:
            shutil.copytree(ROOT / name, self.root / name, ignore=shutil.ignore_patterns("__pycache__", ".gitkeep"))
        shutil.copy(ROOT / "CHANGELOG.md", self.root / "CHANGELOG.md")
        shutil.copy(ROOT / ".gitignore", self.root / ".gitignore")  # else a release holds what Python compiled, and a copy of it looks changed
        self.release("0.1.0")

    def write(self, path, text):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")

    def read(self, path):
        return (self.root / path).read_text(encoding="utf-8")

    def release(self, version, changes=None, tag=True):
        """Commit a release: `changes` maps a path to its new text, or to None to drop the file."""
        for path, text in (changes or {}).items():
            if text is None:
                (self.root / path).unlink()
            else:
                self.write(path, text)
        self.write("VERSION", version + "\n")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "Release " + version)
        if tag:
            git(self.root, "tag", "v" + version)
        return git(self.root, "rev-parse", "HEAD")

    def deploy(self, command, project, *args):
        """Run the deployment script of this team repository; returns the finished process."""
        return subprocess.run([sys.executable, str(self.root / "tools" / "deploy.py"), command, "--project", str(project)]
                              + list(args), capture_output=True, text=True, env=clean_environment())


def new_project(base, name="project", files=None):
    """A project that has no team yet: a repository with one commit."""
    folder = Path(base) / name
    new_repository(folder)
    for path, text in dict({"README.md": "A project.\n", ".gitignore": ".scratch/\n.claude/worktrees/\n"}, **(files or {})).items():
        target = folder / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    commit(folder, "start")
    return folder


def commit(folder, message="a commit"):
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "--allow-empty", "-m", message)
    return git(folder, "rev-parse", "HEAD")


def snapshot(folder):
    """Every file of a folder outside `.git`, with the checksum of its content."""
    found = {}
    for path in sorted(Path(folder).rglob("*")):
        if path.is_file() and ".git" not in path.relative_to(folder).parts[:1]:
            found[path.relative_to(folder).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return found
