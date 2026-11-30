"""The hooks and tools on a project that the deployment script itself wrote.

Every other test of a hook or a tool starts from a project built by hand. These start from
`deploy.py install`, and run the copies it put into the project: the first deployment's own pull
request, the steps of Section 9 of the deployment design in their order, an update, a removal,
and one task written with the forms exactly as the skill shows them.
"""
from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _installed import PLAN, Installed, ROOT  # noqa: E402
from _team import Team  # noqa: E402
from fixtures import Project, run  # noqa: E402

LOGS = {"plan/research-plan.md": PLAN, "plan/decision-log.md": "# Decisions\n", "plan/experiment-log.md": "# Experiments\n"}


@pytest.fixture
def team(tmp_path):
    return Team(tmp_path)


def failed(output):
    return [int(number) for number in re.findall(r"^  \[ \] +(\d+)  ", output, re.M)]


# --- the project built by hand, against what an install writes ---

def test_the_project_built_by_hand_holds_the_team_s_files_as_an_install_writes_them(team, tmp_path):
    real = Installed(tmp_path / "real", team)
    (tmp_path / "built").mkdir()
    built = Project(tmp_path / "built")
    lock = json.loads(real.read("team/deploy-lock.json"))["files"]
    assert sorted(json.loads(built.read("team/deploy-lock.json"))["files"]) == sorted(lock)
    for name in lock:
        if name != ".claude/team/VERSION":  # the test's team repository numbers its own releases
            assert built.read(name) == real.read(name), name
    for name in ("team/board.md", "team/delegations.md", "team/models.json", "plan/decision-log.md",
                 "plan/experiment-log.md"):
        assert built.read(name) == real.read(name), name
    assert sorted(path.name for path in (built.root / "team/lessons").iterdir()) == \
        sorted(path.name for path in (real.root / "team/lessons").iterdir())
    assert sorted(built.map()) == sorted(real.map())


def test_on_a_fresh_install_every_check_of_the_project_passes(team, tmp_path):
    project = Installed(tmp_path / "p", team)
    done = project.tool("check.py")
    assert done.returncode == 0 and "11 of 11 passed" in done.stdout, done.stdout + done.stderr


# --- F1: the pull request of the first deployment ---

def test_the_first_deployment_s_pull_request_passes_where_the_install_created_the_plan_and_the_logs(team, tmp_path):
    project = Installed(tmp_path / "p", team, branch="deploy/team")
    assert all(not project.git("ls-tree", "origin/main", "--", name)
               for name in ("plan/research-plan.md", "plan/decision-log.md", "plan/experiment-log.md"))
    code, output = project.ci("deploy/team", "Team: deploy 0.1.0")
    assert code == 0, output
    assert "the deployment pull request of the branch deploy/team" in output and "2 of 2 passed" in output
    assert "11 of 11 passed" in output


def test_the_first_deployment_s_pull_request_passes_in_a_project_with_its_own_plan_and_logs(team, tmp_path):
    project = Installed(tmp_path / "p", team, own=LOGS, branch="deploy/team")
    assert project.map()["paths"]["decision_log"] == "plan/decision-log.md"
    code, output = project.ci("deploy/team", "Team: deploy 0.1.0")
    assert code == 0, output


def test_a_deployment_does_not_change_a_log_that_the_default_branch_already_holds(team, tmp_path):
    project = Installed(tmp_path / "p", team, own=LOGS, branch="deploy/team")
    project.write("plan/experiment-log.md", project.read("plan/experiment-log.md") + "\nA line.\n")
    project.commit("Team: and a line in the log")
    code, output = project.ci("deploy/team", "Team: deploy 0.1.0")
    assert code == 2
    assert "plan/experiment-log.md is not a file that a deployment changes" in output


# --- F2: Section 9 in its order: install, complete the map, status, commit ---

def test_the_map_s_sandbox_fields_can_be_filled_and_applied_before_the_first_commit(team, tmp_path):
    project = Installed(tmp_path / "p", team, branch="deploy/team", commit=False)
    project.set_map(sealed=["data/test/**"])
    status = project.deploy("status")
    assert status.returncode == 2 and "run `update`" in status.stdout
    update = project.deploy("update")
    assert update.returncode == 0, update.stdout + update.stderr
    assert "never committed" in update.stdout
    assert "Read(./data/test/**)" in json.loads(project.read(".claude/settings.json"))["permissions"]["deny"]
    status = project.deploy("status")
    assert status.returncode == 0 and "no difference" in status.stdout, status.stdout


def test_an_install_that_was_never_committed_can_be_removed(team, tmp_path):
    project = Installed(tmp_path / "p", team, commit=False)
    done = project.deploy("remove")
    assert done.returncode == 0, done.stdout + done.stderr
    assert not (project.root / ".claude").exists() and not (project.root / "team/deploy-lock.json").exists()


def test_once_the_deployment_is_committed_an_unsaved_change_stops_the_update_again(team, tmp_path):
    project = Installed(tmp_path / "p", team)
    project.set_map(sealed=["data/test/**"])
    settings = json.loads(project.read(".claude/settings.json"))
    settings["env"] = {"MINE": "1"}
    project.write(".claude/settings.json", json.dumps(settings, indent=2) + "\n")
    done = project.deploy("update")
    assert done.returncode == 2 and "changes that are not committed" in done.stderr, done.stdout + done.stderr


# --- an update and a removal, as pull requests ---

def test_the_pull_request_of_an_update_passes(team, tmp_path):
    project = Installed(tmp_path / "p", team)
    team.release("0.2.0", {"tools/check.py": team.read("tools/check.py") + "\n# the next release\n"})
    project.git("switch", "-q", "-c", "deploy/update")
    assert project.deploy("update", "--to", "v0.2.0").returncode == 0
    project.commit("Team: update 0.1.0 to 0.2.0")
    code, output = project.ci("deploy/update", "Team: update 0.1.0 to 0.2.0")
    assert code == 0, output


def test_the_pull_request_of_a_removal_passes_with_the_tool_of_the_default_branch(team, tmp_path):
    project = Installed(tmp_path / "p", team)
    kept = tmp_path / "tool"
    shutil.copytree(project.root / ".claude/team", kept)  # CI takes the tool from the default branch
    project.git("switch", "-q", "-c", "deploy/remove")
    assert project.deploy("remove").returncode == 0
    project.commit("Team: remove")
    code, output = project.ci("deploy/remove", "Team: remove", tool=kept / "check.py")
    assert code == 0, output
    assert "the team is removed in this checkout" in output


def test_a_lock_deleted_by_hand_is_not_taken_for_a_removal(team, tmp_path):
    project = Installed(tmp_path / "p", team)
    (project.root / "team/deploy-lock.json").unlink()
    done = project.tool("check.py")
    assert done.returncode == 2 and failed(done.stdout) == [8]
    assert "a removal is not complete" in done.stdout


# --- one task, written with the forms exactly as the skill shows them ---

def test_a_task_written_from_the_skill_s_forms_passes_every_check(team, tmp_path):
    project = Installed(tmp_path / "p", team)
    skill = project.read(".claude/skills/team-protocol/reference/handover.md")
    forms = {re.search(r"^type: (\w+)", block, re.M).group(1): block
             for block in re.findall(r"```\n(---\n.*?)\n```", skill, re.S)}
    assert sorted(forms) == ["brief", "inner", "report", "review"]
    project.add_task("S1-T3", title="loaders for the two data sources", branch="s1/t3-loaders")
    project.commit("Records: the task list of stage 1")
    project.git("push", "-q", "origin", "main")
    tree = project.worktree("wt", "s1/t3-loaders")
    task = "team/tasks/S1-T3/"

    # the only changes to the forms: what this small project does not have, and the round and commits of this task
    brief = forms["brief"].replace("inputs: [math/M-004-loader-spec, references/cards/smith2021.md]", "inputs: []")
    brief = brief.replace("  - `python -m loaders.build --all-training-days` ends with \"366 days built\"\n", "")
    project.write(task + "brief.md", brief + "\n", tree)
    project.commit("S1-T3: brief", tree)
    project.git("push", "-q", "-u", "origin", "s1/t3-loaders", cwd=tree)
    project.write("src/loaders/align.py", "TOLERANCE = 1e-6\n", tree)
    project.write("tests/loaders/test_align.py", "def test_it():\n    assert True\n", tree)
    work = project.commit("S1-T3: loaders", tree)[:7]
    project.write(task + "inner-1.md", forms["inner"].replace("4f2c9e1", work) + "\n", tree)
    project.commit("S1-T3: inner check 1", tree)
    project.write("src/loaders/align.py", "from configs import TOLERANCE\n", tree)
    fix = project.commit("S1-T3: the tolerance moves to the configuration", tree)[:7]
    report = forms["report"].replace("round: 2", "round: 1").replace("8a1b2c3", fix).replace("inner-2.md", "inner-1.md")
    report = re.sub(r"Review 1:\n(  .*\n)+", "", report).replace("\n             round 2: build opus/xhigh, raised by E1", "")
    report = report.replace("  $ python -m loaders.build --all-training-days\n  366 days built\n", "")
    report = report.replace("Decisions:   D-301, D-304", "Decisions:   none")
    project.write(task + "report-1.md", report + "\n", tree)
    handed = project.commit("S1-T3: report 1", tree)[:7]
    review = forms["review"].replace("round: 2", "round: 1").replace("8a1b2c3", handed)
    review = review.replace("[report-2.md, inner-2.md]", "[report-1.md, inner-1.md]")
    review = re.sub(r"Earlier findings:\n(  .*\n)+", "", review)
    review = review.replace("  [x] python -m loaders.build --all-training-days\n      366 days built\n", "")
    project.write(task + "review-1.md", review + "\n", tree)
    project.commit("S1-T3: review 1, pass", tree)
    project.git("push", "-q", cwd=tree)

    body = project.tool("check.py", "--task", "S1-T3", "--pr-body", cwd=tree)
    assert body.returncode == 0 and "team check:      8 of 8 passed" in body.stdout, body.stdout + body.stderr
    project.fake_gh({"pr view": json.dumps({"title": "S1-T3: loaders for the two data sources", "body": body.stdout})})
    done = project.tool("check.py", "--task", "S1-T3", cwd=tree)
    assert done.returncode == 0 and "8 of 8 passed" in done.stdout, done.stdout + done.stderr
    done = project.tool("check.py", cwd=tree)
    assert done.returncode == 0 and "11 of 11 passed" in done.stdout, done.stdout + done.stderr
    done = project.tool("check.py", "--leave", "--lessons-sent", cwd=tree)
    assert done.returncode == 0 and "7 of 7 passed" in done.stdout, done.stdout + done.stderr


# --- F5: a deployed file compiles nothing into the project ---

def test_the_deployed_hooks_and_tools_leave_no_compiled_file_in_the_project(team, tmp_path):
    project = Installed(tmp_path / "p", team)
    env = project.env()
    env.pop("PYTHONDONTWRITEBYTECODE", None)
    assert run([sys.executable, "-c", "import sys; print(sys.dont_write_bytecode)"], project.root, env=env).stdout.strip() == "False"
    common = {"session_id": "s1", "cwd": str(project.root), "hook_event_name": "PreToolUse"}
    calls = [(".claude/team/check.py", [], None),
             (".claude/team/role.py", ["set", "developer", "S1-T1"], None),
             (".claude/hooks/team/write_guard.py", [], dict(common, tool_name="Edit", tool_input={"file_path": str(project.root / "src/model.py")})),
             (".claude/hooks/team/sealed_guard.py", [], dict(common, tool_name="Read", tool_input={"file_path": str(project.root / "README.md")})),
             (".claude/hooks/team/command_guard.py", [], dict(common, tool_name="Bash", tool_input={"command": "git status"})),
             (".claude/hooks/team/worker_guard.py", [], dict(common, tool_name="Agent", tool_input={"subagent_type": "developer"})),
             (".claude/hooks/team/worker_life.py", [], dict(common, hook_event_name="SubagentStart", agent_id="a1", agent_type="developer")),
             (".claude/hooks/team/lessons.py", [], dict(common, hook_event_name="SessionStart", source="startup"))]
    for script, arguments, payload in calls:
        run([sys.executable, project.root / script] + arguments, project.root, check=False, env=env,
            input=None if payload is None else json.dumps(payload))
    assert [path.relative_to(project.root).as_posix() for path in project.root.rglob("__pycache__")] == []
    assert project.git("status", "--porcelain", "--untracked-files=all") == ""


# --- every command that the installed text names exists ---

def test_every_option_that_the_installed_text_gives_the_check_tool_exists(team, tmp_path):
    project = Installed(tmp_path / "p", team)
    known = set(re.findall(r"(--[a-z][a-z-]+)", project.tool("check.py", "--help").stdout))
    named = set()
    for start in (".claude/agents", ".claude/skills", ".github/workflows", "team"):
        for path in sorted((project.root / start).rglob("*")):
            if path.is_file() and path.suffix in (".md", ".yml"):
                for call in re.findall(r"check\.py\"?((?:[ \t]+[^\s`|)]+){0,6})", path.read_text(encoding="utf-8")):
                    named |= set(re.findall(r"(--[a-z][a-z-]+)", call))
    named |= set(re.findall(r"(--[a-z][a-z-]+)", " ".join(re.findall(r"check\.py((?:[ \t]+[^\s`|)]+){0,6})", project.read("CLAUDE.md")))))
    assert len(named) >= 8, named
    assert named <= known, named - known


# --- F6: the first stage begins at the deployment ---

def test_a_stage_holds_no_commit_from_before_the_team_was_deployed(team, tmp_path):
    project = Installed(tmp_path / "p", team, own={"plan/research-plan.md": PLAN}, first_title="Stage 3: the old plan")
    project.add_task("S1-T1")
    project.commit("Records: the task list of stage 1")
    project.git("push", "-q", "origin", "main")
    done = project.tool("check.py", "--reserved-merges", "1")
    assert done.returncode == 0, done.stdout + done.stderr
    assert "  start" in done.stdout and "the old plan" not in done.stdout, done.stdout
    assert "1 of the 2 merges of stage 1 touched a reserved path" in done.stdout, done.stdout
    done = project.tool("check.py", "--reserved-merges", "3")
    assert done.returncode != 0 and "no commit on" in done.stdout + done.stderr


# --- D-18: under the sandbox no session can write `.git/config`, so no branch has an upstream ---

def git_commands_of_the_installed_text(project):
    found = []
    texts = [project.root / "CLAUDE.md"] + sorted(p for start in (".claude/agents", ".claude/skills")
                                                  for p in (project.root / start).rglob("*.md"))
    for path in texts:
        for line in path.read_text(encoding="utf-8").split("\n"):
            if "never" in line.lower():
                continue  # a rule that says what is never run
            for command in re.findall(r"git (?:push|pull|switch|checkout|branch)\b[^`|&;\n]*", line):
                found.append((path.relative_to(project.root).as_posix(), command.strip()))
    return found


def test_every_push_and_pull_of_the_protocol_names_its_remote_and_its_branch(team, tmp_path):
    project = Installed(tmp_path / "p", team)
    commands = git_commands_of_the_installed_text(project)
    assert len([c for _, c in commands if c.startswith("git push")]) >= 4, commands
    wrong = []
    for source, command in commands:
        words = command.split()
        if words[1] in ("push", "pull"):
            named = [word for word in words[2:] if not word.startswith("-")]
            if "-u" in words or "--set-upstream" in words or len(named) < 2:
                wrong.append((source, command))
        if words[1] in ("switch", "checkout") and any(w.startswith("origin/") for w in words) \
                and ("-c" in words or "-b" in words) and "--no-track" not in words:
            wrong.append((source, command))
        if words[1] == "branch" and ("-m" in words or "-u" in words or "--set-upstream-to" in " ".join(words)):
            wrong.append((source, command))
    assert wrong == []


# --- issue 25: the branch `records` starts again once its pull request has merged ---

def test_two_records_pull_requests_in_a_row_with_the_installed_tools(team, tmp_path):
    project = Installed(tmp_path / "p", team)
    tree = project.worktree("records", "records")
    coordinator = {"tool_name": "Bash", "session_id": "session-C"}
    done = project.hook("command_guard.py", dict(coordinator, tool_input={
        "command": "python3 .claude/team/role.py set coordinator records"}), cwd=tree)
    assert done.returncode == 0, done.stderr

    def record(number, state):
        log = "plan/decision-log.md"
        project.write(log, project.read(log, tree) + (
            "\n### D-%d · 2026-12-01 · a choice · class 1 · decided\nTrigger:    the work\nDecision:   as it was\n"
            "Not taken:  none\nEvidence:   plan/research-plan.md\n" % number), tree)
        project.set_state("S1-T5", state, cwd=tree)
        project.commit("Records: D-%d" % number, tree)

    project.add_task("S1-T5", cwd=tree)
    project.commit("Records: S1-T5 added", tree)
    for round_number, (sent, newer) in enumerate((("in progress", "handed over"), ("in review", "changes requested"))):
        record(10 + 2 * round_number, sent)
        project.git("push", "-q", "origin", "records", cwd=tree)
        title = "Records: stage 1, round %d" % round_number
        code, output = project.ci("records", title, cwd=tree)
        assert code == 0, output
        project.git("fetch", "-q", "origin")
        project.squash("origin/records", title + " (#%d)" % round_number)
        project.git("push", "-q", "origin", "--delete", "records")
        record(11 + 2 * round_number, newer)
        project.git("fetch", "-q", "--prune", "origin", cwd=tree)
        done = project.tool("check.py", "--records", cwd=tree)
        assert done.returncode == 0, done.stderr
        steps = [line[2:] for line in done.stdout.split("\n") if line.startswith(("  git ", "  python3 "))]
        assert [step.split()[1] for step in steps] == ["switch", "cherry-pick", ".claude/team/check.py", "push"]
        for step in steps:
            guard = project.hook("command_guard.py", dict(coordinator, tool_input={"command": step}), cwd=tree)
            assert guard.returncode == 0, guard.stderr
            run(step.split() if step.startswith("git") else [sys.executable] + step.split()[1:], tree, env=project.env())
    log = project.read("plan/decision-log.md", tree)
    assert [log.count("### D-%d ·" % number) for number in (10, 11, 12, 13)] == [1, 1, 1, 1]
