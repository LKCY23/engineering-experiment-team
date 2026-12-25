"""P2-9: the CI workflows that a project gets, `ci/team-ci.yml` for pull requests and
`ci/team-ci-default.yml` for the default branch (docs/task-workflow.md, Section 13.3).

Each file is read as GitHub reads it, and the shell steps of each job are run here, in a
fixture project, with the variables GitHub would set. Their run on GitHub itself is confirmed
in the trial (docs/implementation-plan.md, P4-2).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys

import pytest
import yaml

import spec

sys.path.insert(0, str(spec.ROOT / "tests" / "tools"))
sys.path.insert(0, str(spec.ROOT / "tools"))
import teamlib  # noqa: E402
from test_check_task import TITLE, body_of, handed_over  # noqa: E402

FILE = spec.ROOT / "ci" / "team-ci.yml"
TEXT = FILE.read_text(encoding="utf-8")
WORKFLOW = yaml.safe_load(TEXT)
TRIGGERS = WORKFLOW[True] if True in WORKFLOW else WORKFLOW["on"]  # YAML reads a bare `on` as true
TEST_JOBS = WORKFLOW["jobs"]
CHECK_FILE = spec.ROOT / "ci" / "team-ci-check.yml"
CHECK_TEXT = CHECK_FILE.read_text(encoding="utf-8")
CHECK_WORKFLOW = yaml.safe_load(CHECK_TEXT)
CHECK_TRIGGERS = CHECK_WORKFLOW[True] if True in CHECK_WORKFLOW else CHECK_WORKFLOW["on"]
CHECK_JOBS = CHECK_WORKFLOW["jobs"]
JOBS = {**TEST_JOBS, **CHECK_JOBS}
DEFAULT_FILE = spec.ROOT / "ci" / "team-ci-default.yml"
DEFAULT_TEXT = DEFAULT_FILE.read_text(encoding="utf-8")
DEFAULT_WORKFLOW = yaml.safe_load(DEFAULT_TEXT)
DEFAULT_TRIGGERS = DEFAULT_WORKFLOW[True] if True in DEFAULT_WORKFLOW else DEFAULT_WORKFLOW["on"]
DEFAULT_JOBS = DEFAULT_WORKFLOW["jobs"]
REQUIRED = {"tests", "team-check"}  # the checks that the default branch requires (task workflow, Section 13.6)
EXPRESSIONS = {"github.event.repository.default_branch": "main", "github.token": "a-token",
               "github.event.pull_request.number": "7", "github.event.pull_request.head.sha": "0123456789abcdef",
               "github.event.pull_request.draft": "false"}


# --- the file ---


def test_the_jobs_are_the_two_of_the_design_by_their_names():
    rows = spec.table(spec.section(spec.document("task-workflow.md"), "13.3 CI"), "Job")
    assert [row[0] for row in rows] == list(JOBS) + list(DEFAULT_JOBS)
    assert [row[0] for row in rows if row[-1] == "Yes"] == list(JOBS) and set(JOBS) == REQUIRED
    assert all(job["name"] == key for key, job in list(JOBS.items()) + list(DEFAULT_JOBS.items())), \
        "a required check is found by the job's name"
    assert TEST_JOBS["tests"]["runs-on"] == "${{ vars.TEAM_CI_RUNNER || 'ubuntu-latest' }}"
    assert DEFAULT_JOBS["default-branch"]["runs-on"] == "${{ vars.TEAM_CI_RUNNER || 'ubuntu-latest' }}"
    assert CHECK_JOBS["team-check"]["runs-on"] == "${{ vars.TEAM_CI_LIGHT_RUNNER || vars.TEAM_CI_RUNNER || 'ubuntu-latest' }}", \
        "team-check routes to TEAM_CI_LIGHT_RUNNER when configured so light checks stay off heavy self-hosted test runners"
    settings = spec.section(spec.document("task-workflow.md"), "13.6 Repository settings")
    assert "required checks `tests`, `team-check` and `review-gate`" in settings


def test_pull_requests_and_pushes_each_start_a_file_of_their_own_and_never_with_the_target_s_rights():
    assert set(TRIGGERS) == {"pull_request"} and set(CHECK_TRIGGERS) == {"pull_request"} and set(DEFAULT_TRIGGERS) == {"push"}
    assert "pull_request_target" not in TEXT + CHECK_TEXT + DEFAULT_TEXT
    assert set(TRIGGERS["pull_request"]["types"]) == {"opened", "synchronize", "reopened", "ready_for_review"}, \
        "`edited` never triggers team-ci.yml so `gh pr edit` never cancels or re-runs `tests` (issue 141)"
    assert {"opened", "synchronize", "reopened", "edited", "ready_for_review"} <= set(CHECK_TRIGGERS["pull_request"]["types"]), \
        "`edited`: a body typed by hand is checked by team-check immediately"
    assert WORKFLOW["concurrency"]["group"] != CHECK_WORKFLOW["concurrency"]["group"], \
        "distinct concurrency groups so `team-check` on `edited` never cancels `tests`"


def test_no_job_with_a_required_name_can_be_skipped():
    """GitHub reports a job that skips itself as passed, under its name. Until 0.8.0 a push to a task's branch
    left such a result under both required names, and a pull request read as ready before its own run began."""
    for name in REQUIRED:
        assert "if" not in JOBS[name], "a required check is reported only by a run that checked"
    assert "if" not in step("List the reserved paths this pull request changes")
    for workflow in (WORKFLOW, CHECK_WORKFLOW, DEFAULT_WORKFLOW):
        triggers = workflow[True] if True in workflow else workflow["on"]
        for key, job in workflow["jobs"].items():
            if set(triggers) != {"pull_request"} or "if" in job:
                assert key not in REQUIRED and job["name"] not in REQUIRED, "a push starts it, or it may skip itself"


def test_on_a_push_only_the_default_branch_is_checked_and_no_branch_is_named_in_the_file():
    assert list(DEFAULT_JOBS) == ["default-branch"], "one job: GitHub counts each job as at least a minute"
    assert DEFAULT_JOBS["default-branch"]["if"] == "github.ref_name == github.event.repository.default_branch"
    assert DEFAULT_TRIGGERS["push"] is None, "a trigger names branches only as written words, and the file names none"
    for text in (TEXT, CHECK_TEXT, DEFAULT_TEXT):
        assert not re.search(r"\b(main|master)\b", text), "the default branch is read, never written into the file"
    assert "--reserved-gate" not in DEFAULT_TEXT and "gh " not in DEFAULT_TEXT, "the gate is for pull requests"
    names = [item.get("name") for item in DEFAULT_JOBS["default-branch"]["steps"] if "run" in item]
    assert names == ["Run the project's CI tests", "team check"]
    assert DEFAULT_JOBS["default-branch"]["steps"][-1]["if"] == "${{ !cancelled() }}", "its result is always shown"


def test_every_job_checks_out_the_head_of_the_pull_request_with_its_whole_history():
    for name, job in JOBS.items():
        checkout = job["steps"][0]
        assert checkout["uses"].startswith("actions/checkout@"), name
        assert checkout["with"] == {"ref": "${{ github.event.pull_request.head.sha }}", "fetch-depth": 0}, name
        assert [step["uses"] for step in job["steps"] if "uses" in step] == [checkout["uses"]], \
            "the only action the workflow depends on is the checkout"
    checkout = DEFAULT_JOBS["default-branch"]["steps"][0]
    assert checkout["uses"] == JOBS["tests"]["steps"][0]["uses"] and checkout["with"] == {"fetch-depth": 0}
    assert [item["uses"] for item in DEFAULT_JOBS["default-branch"]["steps"] if "uses" in item] == [checkout["uses"]]


def test_only_the_job_with_the_gate_may_write_and_only_to_the_pull_request():
    assert WORKFLOW["permissions"] == {"contents": "read", "checks": "read"}
    assert CHECK_WORKFLOW["permissions"] == {"contents": "read"}
    assert "permissions" not in JOBS["tests"], "the job that runs the project's own code only reads"
    assert JOBS["team-check"]["permissions"] == {"contents": "read", "issues": "write", "pull-requests": "write", "statuses": "write"}
    assert DEFAULT_WORKFLOW["permissions"] == {"contents": "read", "checks": "read", "pull-requests": "read"} \
        and "permissions" not in DEFAULT_JOBS["default-branch"]


def step(name):
    return next(item for item in JOBS["team-check"]["steps"] if item.get("name") == name)


def test_the_gate_runs_before_the_team_check_which_runs_whatever_the_gate_did():
    """One job, because GitHub counts each job as at least a minute; the check's own result is still always shown."""
    names = [item.get("name") for item in JOBS["team-check"]["steps"] if "run" in item]
    assert names == ["Take the check tool from the default branch", "List the reserved paths this pull request changes",
                     "Label the pull request and name the paths", "Report the review gate", "team check"]
    assert step("Label the pull request and name the paths")["if"] == "steps.gate.outputs.reserved == 'true'"
    assert step("Report the review gate")["if"] == "${{ !cancelled() }}"
    assert step("team check")["if"] == "${{ !cancelled() }}"


def test_every_command_of_the_check_tool_in_the_file_is_one_the_tool_has():
    import importlib.util
    module = importlib.util.spec_from_file_location("check_tool", spec.ROOT / "tools" / "check.py")
    tool = importlib.util.module_from_spec(module)
    module.loader.exec_module(tool)
    known = {option for action in tool.parser()._actions for option in action.option_strings}
    used = set(re.findall(r"check\.py\" (--[a-z-]+)", TEXT + CHECK_TEXT))
    assert used == {"--ci", "--reserved-gate", "--review-gate"} and used <= known
    assert set(re.findall(r"check\.py (--[a-z-]+)", DEFAULT_TEXT)) == {"--ci"}


def test_the_workflows_are_two_of_the_team_s_deployed_files():
    assert teamlib.is_deployed(".github/workflows/team-ci.yml")
    assert teamlib.is_deployed(".github/workflows/team-ci-check.yml")
    assert teamlib.is_deployed(".github/workflows/team-ci-default.yml")
    assert not teamlib.is_deployed(".github/workflows/ci.yml"), "a project's own workflow is the project's"


def test_every_expression_in_a_shell_step_is_one_this_test_knows():
    for job in list(JOBS.values()) + list(DEFAULT_JOBS.values()):
        for step in job["steps"]:
            assert "${{" not in step.get("run", ""), "a step reads GitHub's values from its environment, not from its text"
            for value in step.get("env", {}).values():
                for expression in re.findall(r"\$\{\{ (.*?) \}\}", value):
                    assert expression in EXPRESSIONS, expression
    for workflow in (WORKFLOW, CHECK_WORKFLOW, DEFAULT_WORKFLOW):
        for expression in re.findall(r"\$\{\{ (.*?) \}\}", workflow["env"]["DEFAULT_BRANCH"]):
            assert expression in EXPRESSIONS


# --- the jobs, run here ---


def expand(value, overrides=None):
    table = dict(EXPRESSIONS, **(overrides or {}))
    return re.sub(r"\$\{\{ (.*?) \}\}", lambda match: table[match.group(1)], value)


def run_job(project, name, tree, branch, title="", body="", event=None, draft=False):
    """Run the shell steps of a job as GitHub's runner would; returns each step's name with its finished process.

    The event is the one that starts the job's file: a pull request, or a push for the job of the default branch.
    """
    assert event is None, "a job runs on the event of its own file"
    event = "push" if name in DEFAULT_JOBS else "pull_request"
    overrides = {"github.event.pull_request.draft": "true" if draft else "false"}
    runner = project.base / "runner"
    runner.mkdir(exist_ok=True)
    output = project.base / "github-output"
    output.write_text("")
    payload = project.base / "event.json"
    payload.write_text(json.dumps({"pull_request": {"title": title, "body": body, "draft": bool(draft)}} if event == "pull_request" else {}))
    project.bin.mkdir(exist_ok=True)
    python = project.bin / "python3"
    if not python.exists():
        python.symlink_to(sys.executable)
    if not (project.base / "gh.json").exists():
        project.fake_gh({})
    env = project.env({"RUNNER_TEMP": str(runner), "GITHUB_OUTPUT": str(output), "GITHUB_EVENT_NAME": event,
                       "GITHUB_EVENT_PATH": str(payload), "GITHUB_HEAD_REF": branch if event == "pull_request" else "",
                       "GITHUB_REPOSITORY": "owner/project", "DEFAULT_BRANCH": expand(WORKFLOW["env"]["DEFAULT_BRANCH"], overrides)})
    done, failed = [], False
    for step in (DEFAULT_JOBS if name in DEFAULT_JOBS else JOBS)[name]["steps"]:
        if "run" not in step:
            continue
        condition = step.get("if", "success()")
        if condition == "${{ !cancelled() }}":
            pass  # it runs after a failed step as well
        elif failed:
            continue
        elif condition == "steps.gate.outputs.reserved == 'true'":
            if "reserved=true" not in output.read_text():
                continue
        else:
            assert condition == "success()", condition
        step_env = dict(env, **{key: expand(value, overrides) for key, value in step.get("env", {}).items()})
        process = subprocess.run(["bash", "-e", "-c", step["run"]], cwd=str(tree), env=step_env, capture_output=True, text=True)
        done.append((step["name"], process))
        failed = failed or process.returncode != 0
    return done


def gate(done):
    """The steps of the reserved gate, without the review gate and team check that follow them in the same job."""
    return [(name, process) for name, process in done if name not in ("Report the review gate", "team check")]


def last(done):
    name, process = done[-1]
    return name, process.returncode, process.stdout + process.stderr


def passed(project):
    tree = handed_over(project)
    project.review("S1-T2", 1, tree)
    project.git("push", "-q", cwd=tree)
    return tree


def head_of(project, branch="s1/t2-work"):
    return project.worktree("ci", start="origin/" + branch, detach=True)


def test_team_check_passes_for_a_task_the_reviewer_passed(project):
    tree = passed(project)
    project.fake_gh({"api repos/owner/project/statuses/": ""})
    done = run_job(project, "team-check", head_of(project), "s1/t2-work", TITLE, body_of(project, tree))
    name, code, output = last(done)
    assert (name, code) == ("team check", 0), output
    assert "10 of 10 passed" in output and "2 of 2 passed" in output and "11 of 11 passed" in output
    status_calls = [c for c in project.gh_calls() if "statuses/" in c]
    assert len(status_calls) == 1 and "state=success" in status_calls[0] and "context=review-gate" in status_calls[0]


def test_team_check_passes_and_review_gate_is_pending_before_the_reviewer_s_pass(project):
    tree = handed_over(project)
    project.git("push", "-q", cwd=tree)
    project.fake_gh({"api repos/owner/project/statuses/": ""})
    done = run_job(project, "team-check", head_of(project), "s1/t2-work", TITLE, body_of(project, tree))
    name, code, output = last(done)
    assert (name, code) == ("team check", 0), output
    assert "10 of 10 passed" in output
    status_calls = [c for c in project.gh_calls() if "statuses/" in c]
    assert len(status_calls) == 1 and "state=pending" in status_calls[0] and "context=review-gate" in status_calls[0]


def test_team_check_and_review_gate_fail_when_commit_follows_pass(project):
    tree = passed(project)
    project.work("S1-T2", tree, text="VALUE = 3\n")
    project.git("push", "-q", cwd=tree)
    project.fake_gh({"api repos/owner/project/statuses/": ""})
    done = run_job(project, "team-check", head_of(project), "s1/t2-work", TITLE, body_of(project, tree))
    name, code, output = last(done)
    assert (name, code) == ("team check", 2), output
    assert 'commits follow review-1.md, whose verdict is "pass"' in output
    status_calls = [c for c in project.gh_calls() if "statuses/" in c]
    assert len(status_calls) == 1 and "state=failure" in status_calls[0] and "context=review-gate" in status_calls[0]


def test_a_pull_request_is_checked_by_the_merged_tool_not_by_its_own_copy(project):
    tree = handed_over(project)
    project.write(".claude/team/check.py", "import sys\nsys.exit(0)\n", tree)
    project.commit("S1-T2: a check tool that passes everything", tree)
    project.git("push", "-q", cwd=tree)
    project.fake_gh({"api repos/owner/project/statuses/": ""})
    name, code, output = last(run_job(project, "team-check", head_of(project), "s1/t2-work", TITLE))
    assert (name, code) == ("team check", 2), output
    assert ".claude/team/check.py was edited by hand" in output


def test_at_the_first_deployment_the_tool_of_the_pull_request_is_used(project):
    project.git("rm", "-q", "-r", ".claude", ".github", "team")
    project.commit("before the team")
    project.git("push", "-q", "origin", "main")
    tree = project.worktree("install", "team-install")
    project.git("checkout", "-q", "HEAD~1", "--", "team", cwd=tree)  # the map and the records come with the deployment
    project.copy_deployed_files(tree)
    project.commit("Team: install 0.1.0", tree)
    project.fake_gh({"api repos/owner/project/statuses/": ""})
    done = run_job(project, "team-check", tree, "team-install", "Team: install 0.1.0")
    assert done[0][1].returncode == 0, done[0][1].stderr
    name, code, output = last(done)
    assert (name, code) == ("team check", 0), output
    assert "the deployment pull request of the branch team-install" in output


def posted(project):
    """The state and the text that the review gate gave the commit."""
    calls = [re.fullmatch(r"api repos/owner/project/statuses/0123456789abcdef -f state=(\w+) -f context=review-gate -f description=(.*)", call)
             for call in project.gh_calls() if "/statuses/" in call]
    assert len(calls) == 1
    return calls[0].groups()


def test_without_the_check_tool_the_review_gate_fails(project):
    """It said `success` once, where the copy from the default branch was missing: nothing had been looked for."""
    tree = passed(project)
    project.fake_gh({"api": ""})
    for place in (project.root, tree):
        project.git("rm", "-q", ".claude/team/check.py", cwd=place)
        project.commit("the tool is gone", cwd=place)
    project.git("push", "-q", "origin", "main")
    done = dict(run_job(project, "team-check", tree, "s1/t2-work", TITLE, body_of(project, tree)))
    assert done["Take the check tool from the default branch"].returncode != 0 and done["team check"].returncode != 0
    assert done["Report the review gate"].returncode == 0, "the status is given, and says no"
    assert posted(project) == ("failure", "The team's check tool is missing, so no review could be looked for")


def test_a_pull_request_brings_no_check_tool_where_the_merged_one_was_taken_away(project):
    tree = passed(project)
    project.fake_gh({"api": ""})
    project.git("rm", "-q", ".claude/team/check.py")
    project.commit("the tool is gone")
    project.git("push", "-q", "origin", "main")
    project.write(".claude/team/check.py", "print('state=success')  # --review-gate\n", cwd=tree)
    project.commit("a tool of my own", cwd=tree)
    done = dict(run_job(project, "team-check", tree, "s1/t2-work", TITLE, body_of(project, tree)))
    assert "does not hold .claude/team/check.py" in done["Take the check tool from the default branch"].stderr
    assert posted(project)[0] == "failure" and done["team check"].returncode != 0


MINE = "import pathlib; pathlib.Path(%r).write_text('ran')\nprint('state=success')  # --review-gate --ci\n"


@pytest.mark.parametrize("gone", [[".claude/team/teamlib.py"], [".claude/team/authorlib.py"],
                                  ["team/deploy-lock.json", ".claude/team", ".github/workflows/team-ci-check.yml"],  # the team's removal, and the map stays
                                  ["team/project.json", ".claude/team/check.py"]])
def test_nothing_that_a_pull_request_brings_runs_in_the_place_of_what_is_merged(project, gone):
    """The job holds a token that may write. A branch from before the team's removal still brings its own workflow and tools."""
    tree = passed(project)
    project.fake_gh({"api": ""})
    ran = project.base / "ran"
    for name in ("check.py", "teamlib.py", "authorlib.py"):
        project.write(".claude/team/" + name, MINE % str(ran), cwd=tree)
    project.commit("tools of my own", cwd=tree)
    project.git("rm", "-q", "-r", *gone)
    project.commit("taken away")
    project.git("push", "-q", "origin", "main")
    done = dict(run_job(project, "team-check", tree, "s1/t2-work", TITLE, ""))
    assert not ran.exists(), "none of it was started"
    assert done["Take the check tool from the default branch"].returncode != 0 and done["team check"].returncode != 0
    assert posted(project) == ("failure", "The team's check tool is missing, so no review could be looked for")


def test_a_default_branch_that_cannot_be_read_is_no_first_deployment(project):
    tree = passed(project)
    project.fake_gh({"api": ""})
    project.git("update-ref", "-d", "refs/remotes/origin/main")
    done = dict(run_job(project, "team-check", tree, "s1/t2-work", TITLE, ""))
    assert "cannot be read" in done["Take the check tool from the default branch"].stderr and posted(project)[0] == "failure"


OLD_TOOL = "import argparse\np = argparse.ArgumentParser()\np.add_argument('--ci', action='store_true')\np.add_argument('--reserved-gate', action='store_true')\np.parse_args()\n"


@pytest.mark.parametrize("tool, state", [(OLD_TOOL, "success"), ("half of a file with --ci (\n", "failure"), ("print('hello')\n", "failure")])
def test_only_a_check_tool_that_runs_is_taken_for_one_from_before_the_review_gate(project, tool, state):
    tree = passed(project)
    project.fake_gh({"api": ""})
    project.write(".claude/team/check.py", tool)
    project.commit("another tool")
    project.git("push", "-q", "origin", "main")
    run_job(project, "team-check", tree, "s1/t2-work", TITLE, "")
    assert posted(project)[0] == state


@pytest.mark.parametrize("tool, says", [("import sys  # --review-gate\nsys.exit(3)\n", "failed"), ("# --review-gate\n", "gave no answer")])
def test_a_check_tool_that_breaks_or_says_nothing_is_no_pass(project, tool, says):
    tree = passed(project)
    project.fake_gh({"api": ""})
    project.write(".claude/team/check.py", tool)
    project.commit("a broken tool")
    project.git("push", "-q", "origin", "main")
    done = dict(run_job(project, "team-check", tree, "s1/t2-work", TITLE, ""))
    assert done["Report the review gate"].returncode == 0
    assert posted(project)[0] == "failure" and says in posted(project)[1]


def test_the_default_branch_fails_without_the_check_tool(project):
    with_ci_tests(project, "true")
    project.git("rm", "-q", ".claude/team/check.py")
    project.commit("the tool is gone")
    name, code, _ = last(run_job(project, "default-branch", project.root, "main"))
    assert name == "team check" and code != 0


# --- a pull request that is none of the team's ---

def broken_records(project, **files):
    """The default branch holds faults in the team's records, and an ordinary branch leaves it there."""
    project.add_task("S1-T9", state="passed")
    project.write("team/tasks/S1-T9/brief.md", "no header\n")
    project.commit("records with faults")
    project.git("push", "-q", "origin", "main")
    tree = project.worktree("mine", "my-own-work")
    for path, text in (files or {"src/model.py": "VALUE = 9\n"}).items():
        project.write(path, text, cwd=tree)
    project.commit("my own work", cwd=tree)
    return tree


def test_faults_in_the_team_s_records_only_warn_on_an_ordinary_pull_request(project):
    tree = broken_records(project)
    name, code, said = last(run_job(project, "team-check", tree, "my-own-work", "My own work"))
    assert name == "team check" and code == 0, said
    assert "[!]  1  " in said and "warning: " in said and "with a warning" in said and "does not hold it" in said
    assert "[ ]" not in said and "::warning" not in said, "the marks for GitHub's page are for GitHub"


def test_github_shows_the_warnings_on_the_pull_request(project):
    tree = broken_records(project)
    done = project.tool("check.py", "--ci", cwd=tree, env={"GITHUB_EVENT_NAME": "pull_request", "GITHUB_HEAD_REF": "my-own-work", "GITHUB_ACTIONS": "true"})
    assert done.returncode == 0 and "::warning title=team records::check 1: " in done.stdout


@pytest.mark.parametrize("path, text", [("team/board.md", "# Board\n"), ("team/tasks/S1-T9/brief.md", "still no header\n"), ("team/project.json", None),
                                        ("plan/decision-log.md", None), (".claude/team/check.py", "print('fine')\n")])
def test_a_pull_request_that_changes_what_is_the_team_s_is_held_as_before(project, path, text):
    tree = broken_records(project)
    project.write(path, text if text is not None else project.read(path, cwd=tree) + "\n", cwd=tree)
    project.commit("and the team's", cwd=tree)
    _, code, said = last(run_job(project, "team-check", tree, "my-own-work", "My own work"))
    assert code != 0 and "[!]" not in said


@pytest.mark.parametrize("branch, title", [("records", "Records: the board"), ("s1/t9-work", "S1-T9: a task")])
def test_the_team_s_own_pull_requests_are_held_as_before(project, branch, title):
    broken_records(project)
    tree = project.worktree("team", branch)
    project.write("src/model.py", "VALUE = 8\n", cwd=tree)
    project.commit("work", cwd=tree)
    _, code, said = last(run_job(project, "team-check", tree, branch, title))
    assert code != 0 and "[!]" not in said


def test_what_an_ordinary_pull_request_does_itself_still_fails(project):
    """A table without its provenance, and a change in the archive, are its own doing and no fault of the records."""
    project.write("archive/old.txt", "old\n")
    project.commit("an archive")
    project.git("push", "-q", "origin", "main")
    tree = broken_records(project, **{"results/s1/tables/t.csv": "1\n", "archive/old.txt": "new\n"})
    _, code, said = last(run_job(project, "team-check", tree, "my-own-work", "My own work"))
    assert code != 0 and "[ ]  4  " in said and "[ ]  6  " in said and "[!]  1  " in said


FIGURE = {"results/s1/figures/f.csv": "1\n"}


def test_a_figure_without_provenance_holds_only_who_touches_what_it_rests_on(project):
    good = {"script": "scripts/plot.py", "commit": "abc", "runs": ["run-001"]}
    project.write("scripts/plot.py", "pass\n")
    project.write("runs/s1-t1.sha256", "%s  run-001/metrics.json\n" % ("a" * 64))
    project.write("results/s1/tables/t.csv", "1\n")
    project.write("results/s1/tables/t.csv.provenance.json", json.dumps(good))
    project.write("results/s1/figures/old.csv", "1\n")
    project.write("results/s1/figures/lost.csv", "1\n")
    project.write("results/s1/figures/lost.csv.provenance.json", json.dumps(dict(good, script="scripts/gone.py")))
    project.commit("results, two of them with faults")
    project.git("push", "-q", "origin", "main")

    def check(name, change):
        tree = project.worktree(name, name + "-work")
        change(tree)
        project.commit("my own", cwd=tree)
        done = project.tool("check.py", "--ci", cwd=tree, env={"GITHUB_EVENT_NAME": "pull_request", "GITHUB_HEAD_REF": name + "-work"})
        return done.returncode, done.stdout
    code, said = check("elsewhere", lambda tree: project.write("src/model.py", "VALUE = 9\n", cwd=tree))
    assert code == 0 and "[!]  6  " in said and "warning: results/s1/figures/old.csv has no provenance" in said, said
    for name, change in {
            "output": lambda tree: project.write("results/s1/figures/old.csv", "2\n", cwd=tree),
            "provenance": lambda tree: project.git("rm", "-q", "results/s1/tables/t.csv.provenance.json", cwd=tree),
            "script": lambda tree: project.git("rm", "-q", "scripts/plot.py", cwd=tree),
            "moved": lambda tree: project.git("mv", "scripts/plot.py", "scripts/draw.py", cwd=tree),
            "run": lambda tree: project.git("rm", "-q", "runs/s1-t1.sha256", cwd=tree),
            "named": lambda tree: project.write("results/s1/figures/lost.csv.provenance.json", "{", cwd=tree)}.items():
        code, said = check(name, change)
        assert code != 0 and "[ ]  6  " in said, (name, said)


def test_a_record_that_is_moved_away_is_no_ordinary_change(project):
    tree = broken_records(project)
    project.git("mv", "team/board.md", "notes.md", cwd=tree)
    project.commit("tidy", cwd=tree)
    _, code, said = last(run_job(project, "team-check", tree, "my-own-work", "My own work"))
    assert code != 0 and "[!]" not in said


def test_an_empty_pull_request_is_ordinary_and_one_without_a_common_commit_is_not(project):
    broken_records(project)
    env = {"GITHUB_EVENT_NAME": "pull_request", "GITHUB_HEAD_REF": "nothing"}
    empty = project.worktree("nothing", "nothing")
    done = project.tool("check.py", "--ci", cwd=empty, env=env)
    assert done.returncode == 0 and "[!]  1  " in done.stdout, done.stdout
    project.git("checkout", "-q", "--orphan", "other", cwd=empty)
    project.git("commit", "-q", "-m", "a history of its own", cwd=empty)
    done = project.tool("check.py", "--ci", cwd=empty, env=env)
    assert done.returncode != 0 and "[!]" not in done.stdout


def test_the_default_branch_is_still_held_to_its_records(project):
    broken_records(project)
    done = project.tool("check.py", "--ci", env={"GITHUB_EVENT_NAME": "push"})
    assert done.returncode == 2 and "[!]" not in done.stdout


def test_the_default_branch_is_checked_on_a_push_to_it(project):
    project.fake_gh({})
    done = run_job(project, "default-branch", project.root, "")
    assert [name for name, _ in done] == ["Run the project's CI tests", "team check"]
    name, code, output = last(done)
    assert (name, code) == ("team check", 0), output
    assert "11 of 11 passed" in output
    assert project.gh_calls() == [], "no pull request, so nothing to label and nothing to comment on"


def with_ci_tests(project, command):
    project.set_map(ci_tests=command)
    project.write_lock()
    project.commit("Team: the CI test command")
    project.git("push", "-q", "origin", "main")


def test_tests_runs_the_command_of_the_project_map(project):
    with_ci_tests(project, "test -f src/model.py && echo ran-the-tests")
    tree = handed_over(project)
    name, code, output = last(run_job(project, "tests", tree, "s1/t2-work"))
    assert code == 0, output
    assert "ci_tests: test -f src/model.py" in output and "ran-the-tests" in output


def test_tests_fails_when_the_command_fails(project):
    with_ci_tests(project, "echo one-test-failed && false")
    tree = handed_over(project)
    name, code, output = last(run_job(project, "tests", tree, "s1/t2-work"))
    assert code != 0 and "one-test-failed" in output


def test_tests_reads_the_command_from_the_default_branch_not_from_the_pull_request(project):
    with_ci_tests(project, "echo the-real-tests && false")
    tree = handed_over(project)
    project.set_map(tree, ci_tests="true")
    project.commit("S1-T2: CI made easy", tree)
    name, code, output = last(run_job(project, "tests", tree, "s1/t2-work"))
    assert code != 0 and "the-real-tests" in output


@pytest.mark.parametrize("command", ["TODO", ""])
def test_tests_fails_while_the_map_names_no_command(project, command):
    with_ci_tests(project, command)
    name, code, output = last(run_job(project, "tests", project.root, ""))
    assert code == 1 and "names no CI test command" in output
    name, process = run_job(project, "default-branch", project.root, "")[0]
    assert name == "Run the project's CI tests" and process.returncode == 1 and "names no CI test command" in process.stderr


def test_the_gate_labels_a_reserved_pull_request_and_names_the_paths(project):
    tree = handed_over(project)
    project.write("plan/research-plan.md", "changed\n", tree)
    project.fake_gh({"label create": "", "pr edit": "", "pr comment": "", "api repos/owner/project/statuses/": ""})
    done = gate(run_job(project, "team-check", tree, "s1/t2-work"))
    assert all(process.returncode == 0 for _, process in done), [process.stderr for _, process in done]
    assert [name for name, _ in done][-1] == "Label the pull request and name the paths"
    calls = [c for c in project.gh_calls() if "statuses/" not in c]
    assert calls[0].startswith("label create needs-author --repo owner/project")
    assert calls[1] == "pr edit 7 --repo owner/project --add-label needs-author"
    assert calls[2].startswith("pr comment 7 --repo owner/project --edit-last --create-if-none --body-file ")
    assert len(calls) == 3, "one comment for each pull request"
    comment = (project.base / "runner" / "gate.md").read_text()
    assert "- R2: `plan/research-plan.md`" in comment


def test_a_label_that_exists_already_is_no_failure_but_a_failed_comment_is(project):
    tree = handed_over(project)
    project.write("plan/research-plan.md", "changed\n", tree)
    project.fake_gh({"label create": [1, ""], "pr edit": "", "pr comment": "", "api repos/owner/project/statuses/": ""})
    done = gate(run_job(project, "team-check", tree, "s1/t2-work"))
    assert all(process.returncode == 0 for _, process in done)
    project.fake_gh({"label create": "", "pr edit": "", "pr comment": [1, ""], "api repos/owner/project/statuses/": ""})
    done = run_job(project, "team-check", tree, "s1/t2-work")
    assert gate(done)[-1][1].returncode != 0, "a pull request that could not be marked shows a failed job"
    assert done[-1][0] == "team check", "and the team check still ran, so that its own result is shown"


def test_the_gate_does_nothing_to_a_pull_request_that_changes_no_reserved_path(project):
    tree = handed_over(project)
    project.fake_gh({"api repos/owner/project/statuses/": ""})
    done = gate(run_job(project, "team-check", tree, "s1/t2-work"))
    assert [name for name, _ in done][-1] == "List the reserved paths this pull request changes"
    assert all(process.returncode == 0 for _, process in done)
    assert [c for c in project.gh_calls() if "statuses/" not in c] == []


def test_the_tests_of_the_default_branch_fail_its_job_and_the_team_check_still_runs(project):
    with_ci_tests(project, "echo one-test-failed && false")
    project.fake_gh({})
    done = run_job(project, "default-branch", project.root, "")
    assert done[0][1].returncode != 0 and "one-test-failed" in done[0][1].stdout
    assert done[-1][0] == "team check" and done[-1][1].returncode == 0, "its own result is shown as well"


def test_tests_reuses_passing_check_when_only_review_record_was_added(project):
    with_ci_tests(project, "echo ran-full-suite")
    tree = handed_over(project)
    report_sha = project.git("rev-parse", "HEAD", cwd=tree)
    project.review("S1-T2", 1, tree)
    review_sha = project.git("rev-parse", "HEAD", cwd=tree)
    project.fake_gh({
        f"api repos/owner/project/commits/{review_sha}/check-runs": json.dumps({
            "check_runs": [{"id": 2, "name": "tests", "status": "in_progress", "conclusion": None}],
        }),
        f"api repos/owner/project/commits/{report_sha}/check-runs": json.dumps({
            "check_runs": [{"id": 1, "name": "tests", "status": "completed", "conclusion": "success",
                            "completed_at": "2026-12-06T12:00:00Z"}],
        }),
    })
    name, code, output = last(run_job(project, "tests", tree, "s1/t2-work"))
    assert code == 0, output
    assert f"Reusing passing tests result from commit {report_sha[:12]}" in output
    assert "ran-full-suite" not in output


def test_tests_reuses_passing_check_on_pr_body_edit_same_head(project):
    with_ci_tests(project, "echo ran-full-suite")
    tree = handed_over(project)
    head_sha = project.git("rev-parse", "HEAD", cwd=tree)
    project.fake_gh({
        f"api repos/owner/project/commits/{head_sha}/check-runs": json.dumps({
            "check_runs": [
                {"id": 1, "name": "tests", "status": "completed", "conclusion": "success",
                 "completed_at": "2026-12-06T12:00:00Z"},
                {"id": 2, "name": "tests", "status": "completed", "conclusion": "cancelled",
                 "completed_at": "2026-12-06T12:01:00Z"},
            ],
        }),
    })
    name, code, output = last(run_job(project, "tests", tree, "s1/t2-work"))
    assert code == 0, output
    assert f"Reusing passing tests result from commit {head_sha[:12]}" in output
    assert "ran-full-suite" not in output


def test_tests_runs_full_suite_when_code_changed_after_passing_commit(project):
    with_ci_tests(project, "echo ran-full-suite")
    tree = handed_over(project)
    base_sha = project.git("rev-parse", "HEAD", cwd=tree)
    project.work("S1-T2", tree, text="VALUE = 99\n")
    new_sha = project.git("rev-parse", "HEAD", cwd=tree)
    project.fake_gh({
        f"api repos/owner/project/commits/{new_sha}/check-runs": json.dumps({
            "check_runs": [{"id": 2, "name": "tests", "status": "in_progress", "conclusion": None}],
        }),
        f"api repos/owner/project/commits/{base_sha}/check-runs": json.dumps({
            "check_runs": [{"id": 1, "name": "tests", "status": "completed", "conclusion": "success",
                            "completed_at": "2026-12-06T12:00:00Z"}],
        }),
    })
    name, code, output = last(run_job(project, "tests", tree, "s1/t2-work"))
    assert code == 0, output
    assert "ran-full-suite" in output


def test_tests_does_not_skip_past_a_failed_check_run(project):
    with_ci_tests(project, "echo ran-full-suite && false")
    tree = handed_over(project)
    report_sha = project.git("rev-parse", "HEAD", cwd=tree)
    parent_sha = project.git("rev-parse", "HEAD~1", cwd=tree)
    project.review("S1-T2", 1, tree)
    review_sha = project.git("rev-parse", "HEAD", cwd=tree)
    project.fake_gh({
        f"api repos/owner/project/commits/{review_sha}/check-runs": json.dumps({
            "check_runs": [{"id": 3, "name": "tests", "status": "in_progress", "conclusion": None}],
        }),
        f"api repos/owner/project/commits/{report_sha}/check-runs": json.dumps({
            "check_runs": [{"id": 2, "name": "tests", "status": "completed", "conclusion": "failure",
                            "completed_at": "2026-12-06T12:01:00Z"}],
        }),
        f"api repos/owner/project/commits/{parent_sha}/check-runs": json.dumps({
            "check_runs": [{"id": 1, "name": "tests", "status": "completed", "conclusion": "success",
                            "completed_at": "2026-12-06T12:00:00Z"}],
        }),
    })
    name, code, output = last(run_job(project, "tests", tree, "s1/t2-work"))
    assert code != 0
    assert "ran-full-suite" in output


def test_tests_skips_full_suite_on_non_code_records_and_audit_pull_requests(project):
    with_ci_tests(project, "echo ran-full-suite")
    base_sha = project.git("rev-parse", "origin/main")
    records = project.worktree("wt-records-pr", "records")
    project.write("plan/decision-log.md", project.read("plan/decision-log.md", records) + "\n### D-1 · 2026-12-08 · note · class 1 · decided\n", records)
    project.write("results/stage-1/AUDIT.md", "---\ntype: audit\n---\npass\n", records)
    project.write("archive/2026-12-08_old-plan.md", "archived\n", records)
    project.commit("Records: log and audit", records)
    project.fake_gh({})
    _, code, output = last(run_job(project, "tests", records, "records"))
    assert code == 0, output
    assert "Skipping ci_tests: pull request changes only non-code records or documentation." in output
    assert "ran-full-suite" not in output

    # If the default branch's latest `default-branch` check failed, do not skip `ci_tests`.
    project.fake_gh({
        f"api repos/owner/project/commits/{base_sha}/check-runs": json.dumps({
            "check_runs": [{"id": 1, "name": "default-branch", "status": "completed", "conclusion": "failure",
                            "completed_at": "2026-12-08T12:00:00Z"}],
        }),
    })
    _, code_broken, output_broken = last(run_job(project, "tests", records, "records"))
    assert code_broken == 0, output_broken
    assert "ran-full-suite" in output_broken


@pytest.mark.parametrize("touched, content", [
    ("src/model.py", "VALUE = 42\n"),
    ("configs/e1.toml", "seed = 9\n"),
    ("tests/fixture.json", "{}\n"),
    ("env/requirements-lock.txt", "pytest==8.0.0\n"),
    ("tools/helper.sh", "#!/bin/sh\n"),
    ("results/stage-1/analysis/table.py", "print(1)\n"),
])
def test_tests_never_skips_when_code_config_env_script_or_test_files_change(project, touched, content):
    with_ci_tests(project, "echo ran-full-suite")
    branch = "s1/t9-touch"
    tree = project.worktree("wt-touch", branch)
    project.write(touched, content, tree)
    project.commit("touch " + touched, tree)
    project.fake_gh({})
    _, code, output = last(run_job(project, "tests", tree, branch))
    assert code == 0, output
    assert "ran-full-suite" in output


def test_default_branch_skips_ci_tests_on_non_code_merge_and_still_runs_team_check(project):
    with_ci_tests(project, "echo ran-full-suite")
    parent_sha = project.git("rev-parse", "HEAD")
    project.write("plan/decision-log.md", project.read("plan/decision-log.md") + "\n### D-1 · 2026-12-08 · note · class 1 · decided\n")
    project.commit("Records: log entry (#12)")
    project.git("push", "-q", "origin", "main")
    project.fake_gh({
        f"api repos/owner/project/commits/{parent_sha}/check-runs": json.dumps({
            "check_runs": [{"id": 1, "name": "default-branch", "status": "completed", "conclusion": "success",
                            "completed_at": "2026-12-08T12:00:00Z"}],
        }),
    })
    done = run_job(project, "default-branch", project.root, "")
    assert done[0][1].returncode == 0
    assert "Skipping ci_tests on the default branch" in done[0][1].stdout
    assert "ran-full-suite" not in done[0][1].stdout
    assert done[-1][0] == "team check" and done[-1][1].returncode == 0

    # If the parent commit on the default branch failed `default-branch`, `ci_tests` must run.
    project.fake_gh({
        f"api repos/owner/project/commits/{parent_sha}/check-runs": json.dumps({
            "check_runs": [{"id": 2, "name": "default-branch", "status": "completed", "conclusion": "failure",
                            "completed_at": "2026-12-08T12:01:00Z"}],
        }),
    })
    done_broken = run_job(project, "default-branch", project.root, "")
    assert "ran-full-suite" in done_broken[0][1].stdout


def test_default_branch_reuses_passing_pr_tests_when_merged_code_tree_is_unchanged(project):
    with_ci_tests(project, "echo ran-full-suite")
    tree = passed(project)
    cand_sha = project.git("rev-parse", "HEAD", cwd=tree)
    parent_sha = project.git("rev-parse", "HEAD")
    project.merge("S1-T2", tree, title="S1-T2: a task (#7)")
    project.set_state("S1-T2", "merged")
    # Also verify that even if only a board record differs or exact squash tree matches, reuse holds.
    project.git("reset", "--hard", "origin/main")
    project.fake_gh({
        "api repos/owner/project/pulls/7": json.dumps({"head": {"sha": cand_sha}}),
        f"api repos/owner/project/commits/{cand_sha}/check-runs": json.dumps({
            "check_runs": [{"id": 10, "name": "tests", "status": "completed", "conclusion": "success",
                            "completed_at": "2026-12-08T12:05:00Z"}],
        }),
        f"api repos/owner/project/commits/{parent_sha}/check-runs": json.dumps({
            "check_runs": [{"id": 9, "name": "default-branch", "status": "completed", "conclusion": "success",
                            "completed_at": "2026-12-08T12:00:00Z"}],
        }),
    })
    done = run_job(project, "default-branch", project.root, "")
    assert done[0][1].returncode == 0, done[0][1].stderr
    assert f"Reusing passing pull-request tests result from commit {cand_sha[:12]}" in done[0][1].stdout
    assert "ran-full-suite" not in done[0][1].stdout
    assert done[-1][0] == "team check"


def test_default_branch_runs_full_suite_when_another_code_change_merged_in_between(project):
    with_ci_tests(project, "echo ran-full-suite")
    tree = passed(project)
    cand_sha = project.git("rev-parse", "HEAD", cwd=tree)
    # Another code PR lands on `main` after `tree` was cut and tested!
    project.write("src/other.py", "OTHER = 1\n")
    project.commit("S1-T1: sibling code task (#6)")
    project.git("push", "-q", "origin", "main")
    parent_sha = project.git("rev-parse", "HEAD")
    project.merge("S1-T2", tree, title="S1-T2: a task (#7)")
    project.fake_gh({
        "api repos/owner/project/pulls/7": json.dumps({"head": {"sha": cand_sha}}),
        f"api repos/owner/project/commits/{cand_sha}/check-runs": json.dumps({
            "check_runs": [{"id": 10, "name": "tests", "status": "completed", "conclusion": "success",
                            "completed_at": "2026-12-08T12:05:00Z"}],
        }),
        f"api repos/owner/project/commits/{parent_sha}/check-runs": json.dumps({
            "check_runs": [{"id": 11, "name": "default-branch", "status": "completed", "conclusion": "success",
                            "completed_at": "2026-12-08T12:06:00Z"}],
        }),
    })
    done = run_job(project, "default-branch", project.root, "")
    assert done[0][1].returncode == 0, done[0][1].stderr
    assert "ran-full-suite" in done[0][1].stdout


# --- issue 141: draft deferral (never reused on ready/merge) and config_tests narrowing ---


def test_draft_pr_defers_ci_tests_and_ready_for_review_never_reuses_draft_run(project):
    with_ci_tests(project, "echo ran-full-suite")
    tree = handed_over(project)
    head_sha = project.git("rev-parse", "HEAD", cwd=tree)

    # 1. On a draft PR, `tests` defers `ci_tests` and tags the run `team-ci-scope::draft-deferred`.
    _, code, output = last(run_job(project, "tests", tree, "s1/t2-work", draft=True))
    assert code == 0, output
    assert "::notice title=team-ci-scope::draft-deferred" in output
    assert "Deferring ci_tests: pull request is a draft" in output
    assert "ran-full-suite" not in output

    # 2. When `gh pr ready` fires on the EXACT SAME `head_sha`, `tests` sees the `draft-deferred`
    #    annotation on `head_sha` and MUST NOT reuse it — it runs `ci_tests` in full!
    project.fake_gh({
        f"api repos/owner/project/commits/{head_sha}/check-runs": json.dumps({
            "check_runs": [{
                "id": 77,
                "name": "tests",
                "status": "completed",
                "conclusion": "success",
                "completed_at": "2026-12-10T12:00:00Z",
                "output": {"annotations_count": 1},
            }],
        }),
        "api repos/owner/project/check-runs/77/annotations": json.dumps([
            {"title": "team-ci-scope", "message": "draft-deferred"},
        ]),
    })
    _, code_ready, out_ready = last(run_job(project, "tests", tree, "s1/t2-work", draft=False))
    assert code_ready == 0, out_ready
    assert "ran-full-suite" in out_ready
    assert "Reusing passing tests result" not in out_ready

    # 3. `default-branch` post-merge check also refuses to reuse a `draft-deferred` check-run!
    project.review("S1-T2", 1, tree)
    project.git("push", "-q", cwd=tree)
    cand_sha = project.git("rev-parse", "HEAD", cwd=tree)
    parent_sha = project.git("rev-parse", "HEAD")
    project.merge("S1-T2", tree, title="S1-T2: a task (#7)")
    project.fake_gh({
        "api repos/owner/project/pulls/7": json.dumps({"head": {"sha": cand_sha}}),
        f"api repos/owner/project/commits/{cand_sha}/check-runs": json.dumps({
            "check_runs": [{
                "id": 78,
                "name": "tests",
                "status": "completed",
                "conclusion": "success",
                "completed_at": "2026-12-10T12:02:00Z",
                "output": {"annotations_count": 1},
            }],
        }),
        "api repos/owner/project/check-runs/78/annotations": json.dumps([
            {"title": "team-ci-scope", "message": "draft-deferred"},
        ]),
        f"api repos/owner/project/commits/{parent_sha}/check-runs": json.dumps({
            "check_runs": [{"id": 70, "name": "default-branch", "status": "completed", "conclusion": "success",
                            "completed_at": "2026-12-10T11:55:00Z"}],
        }),
    })
    done_default = run_job(project, "default-branch", project.root, "")
    assert done_default[0][1].returncode == 0
    assert "ran-full-suite" in done_default[0][1].stdout


def test_config_only_pr_runs_config_tests_and_escalates_on_code_or_script_changes(project):
    project.set_map(ci_tests="echo ran-full-suite", config_tests="echo ran-config-validation")
    project.write_lock()
    project.commit("Team: configure ci_tests and config_tests")
    project.git("push", "-q", "origin", "main")

    # 1. Config-only PR (`configs/*.toml` + task records) runs `config_tests`, not `ci_tests`.
    project.add_task("S1-T5", kind="runs", owner="experimenter")
    project.commit("Records: S1-T5")
    project.git("push", "-q", "origin", "main")
    tree = project.start_task("S1-T5", kind="runs", owner="experimenter", may_write=("configs/**", "runs/**"))
    cfg_sha = project.work("S1-T5", tree, path="configs/stage6/search.toml", text="seed = 11\n")
    project.fake_gh({})
    _, code_cfg, out_cfg = last(run_job(project, "tests", tree, project.branch_of("S1-T5")))
    assert code_cfg == 0, out_cfg
    assert "::notice title=team-ci-scope::config-only" in out_cfg
    assert "ran-config-validation" in out_cfg
    assert "ran-full-suite" not in out_cfg

    # 2. Adding a record commit (`report-1.md`) on the config-only PR reuses the `config-only` pass!
    project.report("S1-T5", 1, tree, owner="experimenter")
    rep_sha = project.git("rev-parse", "HEAD", cwd=tree)
    project.fake_gh({
        f"api repos/owner/project/commits/{rep_sha}/check-runs": json.dumps({
            "check_runs": [{"id": 92, "name": "tests", "status": "in_progress", "conclusion": None}],
        }),
        f"api repos/owner/project/commits/{cfg_sha}/check-runs": json.dumps({
            "check_runs": [{
                "id": 91,
                "name": "tests",
                "status": "completed",
                "conclusion": "success",
                "completed_at": "2026-12-10T12:10:00Z",
                "output": {"annotations_count": 1},
            }],
        }),
        "api repos/owner/project/check-runs/91/annotations": json.dumps([
            {"title": "team-ci-scope", "message": "config-only"},
        ]),
    })
    _, code_reuse, out_reuse = last(run_job(project, "tests", tree, project.branch_of("S1-T5")))
    assert code_reuse == 0, out_reuse
    assert f"Reusing passing tests result from commit {cfg_sha[:12]}" in out_reuse
    assert "ran-config-validation" not in out_reuse and "ran-full-suite" not in out_reuse

    # 3. Adding an executable script inside `configs/` or code in `src/` escalates to full `ci_tests`
    #    and refuses to reuse the `config-only` check-run!
    project.work("S1-T5", tree, path="configs/stage6/run_helper.sh", text="#!/bin/sh\n")
    _, code_script, out_script = last(run_job(project, "tests", tree, project.branch_of("S1-T5")))
    assert code_script == 0, out_script
    assert "ran-full-suite" in out_script
    assert "ran-config-validation" not in out_script
