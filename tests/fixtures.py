"""Builds a small project with the team in it, fresh in a temporary folder, for the tests of the hooks and tools.

The project is a git repository with a default branch and a second repository as its
remote. It holds the project's team files, written from the templates, and a copy of
the deployed files, taken from this repository as it is.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROLES = ("coordinator", "developer", "experimenter", "reviewer", "mathematician", "librarian", "analyst")


def clean_environment():
    """This process's environment without what a CI machine or a git hook sets for itself."""
    return {key: value for key, value in os.environ.items()
            if not key.startswith(("GITHUB_", "RUNNER_", "GIT_")) and key not in ("CI", "CLAUDE_PROJECT_DIR")}


def run(args, cwd, check=True, input=None, env=None):
    done = subprocess.run([str(arg) for arg in args], cwd=str(cwd), capture_output=True, text=True,
                          input=input, env=env or clean_environment())
    if check and done.returncode != 0:
        raise AssertionError("%s failed in %s:\n%s\n%s" % (args, cwd, done.stdout, done.stderr))
    return done


def hold(folder, session, role, task):
    """Make a session what a role's session is after `role.py set`: it has the marker, and it holds the slot.

    A test that begins in the middle of the work uses this. Whoever held the slot before is released, as after a rotation.
    """
    sys.path.insert(0, str(ROOT / "tools"))
    import slots
    import teamlib
    with slots.change(folder) as registry:
        registry["released"].pop(session, None)
        other, mine = slots.holder(registry, role, task), slots.of_session(registry, session)
        if other is not None and other is not mine:
            slots.let_go(registry, other, "a test put another session there")
        if mine is None:
            name = slots.free_name(registry, role)
            mine = registry["slots"][name] = {"slot": name, "status": slots.ACTIVE, "host": "desktop", "created_at": 1.0, "turns": 0}
        mine.update(session_id=session, role=role, task=task, worktree=str(folder))
    teamlib.write_marker(folder, session, role, task)


BRIEF = """---
type: brief
id: {id}
title: {title}
role: coordinator
owner: {owner}
kind: {kind}
stage: {stage}
branch: {branch}
date: 2026-12-01
status: submitted
plan: version 1.0, Section 4, stage {stage}
may_write: [{may_write}]
inputs: []
ai-drafted: true
---

Objective:  build it
Kind:       {kind}
Plan:       version 1.0, Section 4, stage {stage}
Read first: nothing
Inputs:     none
May write:  {may_write}
Must not:   nothing special
Done when:
  - `python -m pytest tests` passes
Reviewer's checks:
  - I will run it twice with one seed
Decisions:  class 1: go on. Class 2: send the entry text, wait for its number, go on.
            Class 3 or a hard limit: stop and send the question.
Hand over:  at the end; a pull request, and report-1.md in this folder
"""

INNER = """---
type: inner
id: {id}
round: {round}
role: {owner}
date: 2026-12-03
status: submitted
inputs: [commit 0000000]
ai-drafted: true
---

{id} · inner check · round {round}

{findings}
Questions: none
"""

REPORT = """---
type: report
id: {id}
round: {round}
role: {owner}
date: 2026-12-04
status: submitted
inputs: [commit 0000000]
ai-drafted: true
---

{id} · handed over · https://github.com/owner/project/pull/7

Done when:
  $ python -m pytest tests
  3 passed
Changed:     src/
Decisions:   {decisions}
Not done:    none
Inner check: inner-{round}.md
{inner_answers}{review_answers}Models:      build opus/high · inner check opus/high
"""

REVIEW = """---
type: review
id: {id}
round: {round}
role: reviewer
date: 2026-12-05
status: submitted
verdict: {verdict}
commit: {commit}
inputs: [report-{round}.md, inner-{round}.md]
ai-drafted: true
---

{id} · {verdict}

Checks run:
  [x] python -m pytest tests
      3 passed
{findings}{earlier}Not checked: none
Models:      outer check opus/high
"""


class Project:
    """A project with the team deployed, in a temporary folder."""

    def __init__(self, base, **fields):
        self.base = Path(base)
        self.remote = self.base / "remote.git"
        self.root = self.base / "main"
        self.bin = self.base / "bin"
        self._repositories()
        self._write_project_files(fields)
        self.copy_deployed_files()
        self.commit("start")
        self.git("push", "-q", "-u", "origin", "main")

    def _repositories(self):
        run(["git", "init", "-q", "--bare", "-b", "main", self.remote], self.base)
        run(["git", "init", "-q", "-b", "main", self.root], self.base)
        for key, value in (("user.email", "team@example.invalid"), ("user.name", "Team Test"),
                           ("commit.gpgsign", "false")):
            self.git("config", key, value)
        self.git("remote", "add", "origin", self.remote)

    # --- building blocks ---

    def git(self, *args, cwd=None, check=True):
        return run(["git"] + list(args), cwd or self.root, check=check).stdout.rstrip("\n")

    def write(self, path, text, cwd=None):
        target = Path(cwd or self.root) / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        return target

    def read(self, path, cwd=None):
        return (Path(cwd or self.root) / path).read_text(encoding="utf-8")

    def commit(self, message, cwd=None):
        self.git("add", "-A", cwd=cwd)
        self.git("commit", "-q", "-m", message, cwd=cwd)
        return self.git("rev-parse", "HEAD", cwd=cwd)

    def head(self, cwd=None, short=True):
        return self.git("rev-parse", "--short" if short else "--verify", "HEAD", cwd=cwd)

    def map(self, cwd=None):
        return json.loads(self.read("team/project.json", cwd))

    def set_map(self, cwd=None, **fields):
        data = self.map(cwd)
        data.update(fields)
        self.write("team/project.json", json.dumps(data, indent=2) + "\n", cwd)
        return data

    def _write_project_files(self, fields):
        templates = ROOT / "templates"
        data = json.loads((templates / "project.json").read_text(encoding="utf-8"))
        data.update({"author_account": "author", "ci_tests": "python -m pytest tests",
                     "team_repository": "owner/team", "project_label": "p1"})
        data.update(fields)
        self.write("team/project.json", json.dumps(data, indent=2) + "\n")
        self.write("team/board.md", (templates / "board.md").read_text(encoding="utf-8"))
        self.write("team/delegations.md", (templates / "delegations.md").read_text(encoding="utf-8"))
        self.write("team/models.json", (templates / "models.json").read_text(encoding="utf-8"))
        self.write("plan/decision-log.md", (templates / "decision-log.md").read_text(encoding="utf-8"))
        self.write("plan/experiment-log.md", (templates / "experiment-log.md").read_text(encoding="utf-8"))
        plan = (templates / "research-plan.md").read_text(encoding="utf-8")
        self.write("plan/research-plan.md", plan.replace("Status:  draft", "Status:  published").replace("0.1", "1.0", 1))
        lessons = (templates / "lessons.md").read_text(encoding="utf-8")
        for role in ROLES + ("all",):
            title = "every role" if role == "all" else role.capitalize()
            self.write("team/lessons/%s.md" % role,
                       lessons.replace("{role}", role).replace("{date}", "2026-12-01").replace("{title}", title))
        self.write("src/model.py", "VALUE = 1\n")
        self.write("tests/test_model.py", "def test_value():\n    assert True\n")
        self.write("configs/e1.toml", "seed = 1\n")
        self.write(".gitignore", ".scratch/\nruns/*.json\n__pycache__/\n")

    def copy_deployed_files(self, cwd=None):
        """The team's files, as a deployment puts them into a project, with the lock."""
        for name in ("authorlib.py", "bus.py", "installed.py", "check.py", "deliver.py", "delivery.py", "role.py", "slots.py", "teamlib.py"):
            if (ROOT / "tools" / name).exists():
                self.write(".claude/team/" + name, (ROOT / "tools" / name).read_text(encoding="utf-8"), cwd)
        self.write(".claude/team/VERSION", (ROOT / "VERSION").read_text(encoding="utf-8"), cwd)
        for path in sorted((ROOT / "hooks").glob("*.py")):
            self.write(".claude/hooks/team/" + path.name, path.read_text(encoding="utf-8"), cwd)
        sys.path.insert(0, str(ROOT / "tools"))
        from deploy import as_tracked
        for path in sorted((ROOT / "agents").glob("*.md")):
            self.write(".claude/agents/" + path.name, as_tracked(path.read_text(encoding="utf-8")), cwd)
        for path in sorted((ROOT / "skills").rglob("*")):
            if path.is_file() and path.name != ".gitkeep" and "__pycache__" not in path.parts:
                self.write(".claude/skills/" + path.relative_to(ROOT / "skills").as_posix(),
                           as_tracked(path.read_text(encoding="utf-8")), cwd)
        for source in sorted((ROOT / "ci").glob("team-ci*.yml")):
            self.write(".github/workflows/" + source.name, source.read_text(encoding="utf-8"), cwd)
        self.write_lock(cwd)

    def write_lock(self, cwd=None):
        """The deployment lock: a checksum for each of the team's files, as deploy.py writes it."""
        import hashlib
        folder = Path(cwd or self.root)
        files = {}
        for start in (".claude", ".github/workflows"):
            for path in sorted((folder / start).rglob("*")):
                if path.is_file():
                    files[path.relative_to(folder).as_posix()] = "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()
        lock = {"team_version": "0.1.0", "source_tag": "v0.1.0", "source_commit": "0000000",
                "deployed_on": "2026-12-01", "files": files, "settings_entries": {}, "claude_md_block": ""}
        self.write("team/deploy-lock.json", json.dumps(lock, indent=2) + "\n", cwd)

    # --- the board and the tasks ---

    def add_task(self, task_id, kind="code", owner="developer", state="approved", title="a task",
                 branch=None, cwd=None):
        branch = branch or self.branch_of(task_id)
        stage = task_id.split("-")[0][1:]
        row = "| %s %s | %s | %s | %s | %s | — | %s | — | 1 | — |\n" % (
            task_id, title, stage, kind, owner.capitalize(), branch, state)
        board = self.read("team/board.md", cwd)
        tasks, mark, rest = board.partition("\n## For the author")
        self.write("team/board.md", tasks + row + mark + rest, cwd)
        return branch

    def set_state(self, task_id, state, cwd=None):
        lines = self.read("team/board.md", cwd).split("\n")
        for number, line in enumerate(lines):
            if line.startswith("| " + task_id + " "):
                cells = line.split(" | ")
                cells[6] = state
                lines[number] = " | ".join(cells)
        self.write("team/board.md", "\n".join(lines), cwd)

    @staticmethod
    def branch_of(task_id):
        stage, number = task_id.split("-")
        return "s%s/%s-work" % (stage[1:], number.lower())

    def brief(self, task_id, kind="code", owner="developer", may_write=("src/**", "tests/**"), title="a task"):
        return BRIEF.format(id=task_id, title=title, owner=owner, kind=kind, stage=task_id.split("-")[0][1:],
                            branch=self.branch_of(task_id), may_write=", ".join(may_write))

    def worktree(self, name, branch=None, start="origin/main", detach=False):
        """A new worktree beside the main folder, on a new branch or detached."""
        path = self.base / name
        if detach:
            self.git("worktree", "add", "-q", "--detach", path, start)
        else:
            self.git("worktree", "add", "-q", "-b", branch, path, start)
        return path

    def start_task(self, task_id, **brief):
        """The owner's first steps: a worktree on the task's branch, with the brief committed alone and pushed."""
        tree = self.worktree("wt-" + task_id.lower(), self.branch_of(task_id))
        self.write("team/tasks/%s/brief.md" % task_id, self.brief(task_id, **brief), tree)
        self.commit("%s: brief" % task_id, tree)
        self.git("push", "-q", "-u", "origin", self.branch_of(task_id), cwd=tree)
        return tree

    def inner(self, task_id, round_number, tree, findings="Findings: none", owner="developer"):
        self.write("team/tasks/%s/inner-%d.md" % (task_id, round_number),
                   INNER.format(id=task_id, round=round_number, owner=owner, findings=findings), tree)
        return self.commit("%s: inner check %d" % (task_id, round_number), tree)

    def report(self, task_id, round_number, tree, owner="developer", decisions="none",
               inner_answers="", review_answers=""):
        text = REPORT.format(id=task_id, round=round_number, owner=owner, decisions=decisions,
                             inner_answers=inner_answers, review_answers=review_answers)
        if not inner_answers and not (Path(tree or self.root) / ("team/tasks/%s/inner-%d.md" % (task_id, round_number))).is_file():
            text = text.replace("Inner check: inner-%d.md\n" % round_number, "").replace(" · inner check opus/high", "")
        self.write("team/tasks/%s/report-%d.md" % (task_id, round_number), text, tree)
        return self.commit("%s: report %d" % (task_id, round_number), tree)

    def review(self, task_id, round_number, tree, verdict="pass", findings="Findings: none\n", earlier="",
               commit=None):
        commit = commit or self.head(tree)
        text = REVIEW.format(id=task_id, round=round_number, verdict=verdict, commit=commit,
                             findings=findings, earlier=earlier)
        if not (Path(tree or self.root) / ("team/tasks/%s/inner-%d.md" % (task_id, round_number))).is_file():
            text = text.replace(", inner-%d.md" % round_number, "")
        self.write("team/tasks/%s/review-%d.md" % (task_id, round_number), text, tree)
        return self.commit("%s: review %d, %s" % (task_id, round_number, verdict), tree)

    def work(self, task_id, tree, path="src/model.py", text="VALUE = 2\n"):
        self.write(path, text, tree)
        return self.commit("%s: the work" % task_id, tree)

    def passed_task(self, task_id, **brief):
        """A task carried through one round to a pass, pushed; returns its worktree."""
        tree = self.start_task(task_id, **brief)
        self.work(task_id, tree)
        self.inner(task_id, 1, tree)
        self.report(task_id, 1, tree)
        self.review(task_id, 1, tree)
        self.git("push", "-q", cwd=tree)
        return tree

    def merge(self, task_id, tree, title=None):
        """What GitHub's squash merge does: one commit on the default branch, titled with the task id."""
        branch = self.git("rev-parse", "--abbrev-ref", "HEAD", cwd=tree)
        self.git("fetch", "-q", "origin")
        self.git("merge", "-q", "--squash", branch)
        self.git("commit", "-q", "-m", title or "%s: a task (#7)" % task_id)
        self.git("push", "-q", "origin", "main")
        return self.git("rev-parse", "HEAD")

    # --- running the hooks and the tools ---

    def hook(self, name, payload, cwd=None, env=None, deployed=False, python=None):
        """Run a hook with its input; returns the finished process."""
        folder = Path(cwd or self.root)
        script = (folder / ".claude/hooks/team" / name) if deployed else (ROOT / "hooks" / name)
        data = {"session_id": "session-1", "cwd": str(folder), "hook_event_name": "PreToolUse",
                "transcript_path": "", "permission_mode": "default"}
        data.update(payload)
        return run([python or sys.executable, script], folder, check=False, input=json.dumps(data),
                   env=self.env(env))

    def tool(self, name, *args, cwd=None, env=None, deployed=False):
        folder = Path(cwd or self.root)
        script = (folder / ".claude/team" / name) if deployed else (ROOT / "tools" / name)
        return run([sys.executable, script] + list(args), folder, check=False, env=self.env(env))

    def env(self, extra=None):
        """The environment of a hook or a tool under test.

        What the machine that runs the tests sets for itself is taken out: on GitHub, the
        tests run inside a workflow, and the check tool reads GITHUB_HEAD_REF and
        GITHUB_EVENT_PATH. A test that needs such a variable names it in `extra`.
        """
        env = clean_environment()
        env["PATH"] = str(self.bin) + os.pathsep + env["PATH"]
        env.update(extra or {})
        return env

    def fake_gh(self, answers):
        """Put a `gh` first in the path that answers from a table: the words of a command mapped to its output.

        A value that is a list is [exit code, output]. Every call is written to `gh.log`.
        """
        self.bin.mkdir(exist_ok=True)
        (self.base / "gh.json").write_text(json.dumps(answers), encoding="utf-8")
        script = self.bin / "gh"
        script.write_text(
            "#!%s\n" % sys.executable
            + "import json, sys\n"
            + "base = %r\n" % str(self.base)
            + "answers = json.load(open(base + '/gh.json'))\n"
            + "call = ' '.join(sys.argv[1:])\n"
            + "open(base + '/gh.log', 'a').write(call + '\\n')\n"
            + "for words, answer in answers.items():\n"
            + "    if call.startswith(words):\n"
            + "        code, text = answer if isinstance(answer, list) else (0, answer)\n"
            + "        sys.stdout.write(text)\n"
            + "        sys.exit(code)\n"
            + "sys.stderr.write('gh: no answer for: ' + call + '\\n')\n"
            + "sys.exit(1)\n", encoding="utf-8")
        script.chmod(0o755)

    def gh_calls(self):
        log = self.base / "gh.log"
        return log.read_text(encoding="utf-8").splitlines() if log.exists() else []
