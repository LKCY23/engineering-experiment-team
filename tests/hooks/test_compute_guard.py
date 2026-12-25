"""Issue 130 (TR-10): the semantic `compute` command guard and the author-merge gate for `standing` lessons."""
from __future__ import annotations

import json
import sys

import pytest

import fixtures
import fixtures
import spec

sys.path.insert(0, str(spec.ROOT / "tools"))
import authorlib  # noqa: E402
import teamlib  # noqa: E402


def bash(project, command, session="session-1", cwd=None, **fields):
    payload = {"tool_name": "Bash", "tool_input": {"command": command}, "session_id": session}
    payload.update(fields)
    return project.hook("command_guard.py", payload, cwd=cwd)


def as_role(project, role, task, session="session-1", folder=None):
    fixtures.hold(folder or project.root, session, role, task)


def allowed(done):
    assert done.returncode == 0, done.stderr
    return True


def refused(done, *said):
    assert done.returncode == 2, "allowed, but must be refused"
    for words in said:
        assert words in done.stderr, done.stderr
    return True


@pytest.fixture(scope="module")
def compute_project(tmp_path_factory):
    proj = fixtures.Project(tmp_path_factory.mktemp("compute_proj"))
    proj.write("tests/test_other.py", "def test_other():\n    assert True\n")
    proj.write("tests/sub/test_nested.py", "def test_nested():\n    assert True\n")
    proj.write("pkg/train.py", "print('train')\n")
    proj.write("scripts/sweep.sh", "#!/bin/sh\necho sweep\n")
    proj.set_map(
        commands={"launch": ["tools/runner.sh run"], "never": ["tools/runner.sh stop"]},
        compute={
            "host": "compute-host",
            "scratch": "/tmp/project-scratch",
            "heavy": ["pkg.train", "scripts/sweep.sh", "tools/pilot.py"],
            "host_tests": ["tests/sub/test_nested.py"],
        },
    )
    proj.commit("configure compute host")
    proj.git("push", "-q", "origin", "main")
    as_role(proj, "developer", "S1-T3")
    return proj


# --- unset `compute.host`: zero behaviour change ---


@pytest.mark.parametrize("command", [
    "pytest",
    "pytest -n 4",
    "pytest -n4 tests/test_model.py",
    "python -m pytest tests",
    "python -m pkg.train --epochs 10",
    "python scripts/quick.py &",
])
def test_without_compute_host_local_commands_stay_allowed(project, command):
    as_role(project, "developer", "S1-T3")
    assert allowed(bash(project, command))


# --- local `pytest`: single-file non-parallel checks only ---


@pytest.mark.parametrize("command", [
    "pytest tests/test_model.py",
    "pytest -q tests/test_model.py::test_value -k value",
    ".venv/bin/pytest -x --tb=short tests/test_model.py",
    "python -m pytest -q tests/test_model.py",
    "uv run --no-sync pytest tests/test_model.py",
    "PYTHONPATH=src pytest -q tests/test_model.py",
    "pytest --version",
    "pytest --help",
])
def test_single_file_non_parallel_pytest_is_allowed_locally(compute_project, command):
    assert allowed(bash(compute_project, command))


@pytest.mark.parametrize("command", [
    "pytest",
    "pytest -q",
    "pytest tests",
    "pytest tests/sub",
    "pytest tests/test_model.py tests/test_other.py",
    "pytest tests/test_*.py",
    "pytest -n 4 tests/test_model.py",
    "pytest -n4 tests/test_model.py",
    "pytest -nauto tests/test_model.py",
    "pytest -x -n 2 tests/test_model.py",
    "pytest --numprocesses 2 tests/test_model.py",
    "pytest --numprocesses=2 tests/test_model.py",
    "pytest --dist=loadscope tests/test_model.py",
    "python3 -m pytest",
    "uv run --no-sync pytest -q",
    "env HOME=/tmp time -p pytest -q",
    "timeout 60 nice -n 10 pytest tests/sub",
    'bash -c "pytest -q -n 4 tests/test_model.py"',
    'bash -lc "python -m pytest"',
    "sh <<'EOF'\npytest -n 4 tests/test_model.py\nEOF",
])
def test_suite_and_parallel_pytest_are_refused_locally(compute_project, command):
    assert refused(bash(compute_project, command), "may not run on the local machine", "compute-host", "/tmp/project-scratch")


# --- `compute.heavy` modules, scripts, and command patterns ---


@pytest.mark.parametrize("command", [
    "python -m pkg.train --seed 1",
    "python3 -m pkg.train.worker --episodes 50",
    "/usr/bin/time -l .venv/bin/python -u -m pkg.train",
    "OMP_NUM_THREADS=1 uv run python -m pkg.train",
    "python pkg/train.py --seed 1",
    "python ./pkg/train.py",
    'python -c "import pkg.train; pkg.train.main()"',
    'python3 -c "from pkg import train; train.run()"',
    "python - <<'EOF'\nimport pkg.train\npkg.train.main()\nEOF",
    "./scripts/sweep.sh --quick",
    "bash scripts/sweep.sh",
    "python tools/pilot.py --jobs 4",
    'zsh -lc "python -m pkg.train"',
])
def test_declared_heavy_workloads_are_refused_locally(compute_project, command):
    assert refused(bash(compute_project, command), "may not run on the local machine", "compute-host")


def test_fast_read_only_python_not_in_heavy_list_stays_allowed(compute_project):
    assert allowed(bash(compute_project, 'python3 -c "import json; print(json.dumps({}))"'))
    assert allowed(bash(compute_project, "python3 .claude/team/check.py --lessons developer"))


# --- background local compute (`&` and `run_in_background`) ---


@pytest.mark.parametrize("command", [
    "python3 -c 'print(1)' &",
    "(python3 -c 'print(1)') &",
    "pytest tests/test_model.py &",
    "nohup python3 -c 'print(1)' >/tmp/out 2>&1 &",
    'bash -c "echo start" &',
])
def test_background_local_compute_with_ampersand_is_refused(compute_project, command):
    assert refused(bash(compute_project, command), "background local", "compute-host")


def test_background_local_compute_via_tool_flag_is_refused(compute_project):
    command = "pytest tests/test_model.py"
    done = bash(compute_project, command, tool_input={"command": command, "run_in_background": True})
    assert refused(done, "background local `pytest` command", "compute-host")
    py_cmd = 'python3 -c "print(1)"'
    done_py = bash(compute_project, py_cmd, tool_input={"command": py_cmd, "run_in_background": True})
    assert refused(done_py, "background local Python command", "compute-host")


# --- allowed paths onto `compute.host`: `ssh <compute.host>` and `commands.launch` ---


@pytest.mark.parametrize("command", [
    'ssh compute-host "cd /tmp/project-scratch/s1 && pytest -n 4"',
    'ssh -o BatchMode=yes user@compute-host "OMP_NUM_THREADS=1 python -m pkg.train"',
    "ssh compute-host sh -s -- <<'EOF'\ncd /tmp/project-scratch/s1\npytest\npython -m pkg.train\nEOF",
])
def test_heavy_commands_over_ssh_to_compute_host_are_allowed(compute_project, command):
    assert allowed(bash(compute_project, command))


@pytest.mark.parametrize("command", [
    'ssh other-host "pytest -n 4"',
    "ssh compute-host echo ok && pytest -n 4",
    "ssh compute-host echo ok && sh <<'EOF'\npytest -n 4\nEOF",
])
def test_other_ssh_hosts_or_chained_local_heavy_commands_are_still_refused(compute_project, command):
    assert refused(bash(compute_project, command), "may not run on the local machine", "compute-host")


def test_launch_command_passes_compute_guard_for_experimenter_on_launch_commit(project):
    project.set_map(
        commands={"launch": ["tools/runner.sh run"], "never": []},
        compute={"host": "compute-host", "scratch": "/tmp/project-scratch", "heavy": ["pkg.train"], "host_tests": []},
    )
    project.add_task("S1-T5", kind="runs", owner="experimenter")
    project.commit("Records: add S1-T5")
    project.git("push", "-q", "origin", "main")
    runs_brief = project.brief("S1-T5", kind="runs", owner="experimenter", may_write=("configs/**",)).replace(
        "Plan:", "Runs on:    `compute-host` via `tools/runner.sh run`\nPlan:", 1
    )
    tree = project.worktree("wt-s1-t5", project.branch_of("S1-T5"))
    project.write("team/tasks/S1-T5/brief.md", runs_brief, tree)
    project.commit("S1-T5: brief", tree)
    project.git("push", "-q", "-u", "origin", project.branch_of("S1-T5"), cwd=tree)
    as_role(project, "experimenter", "S1-T5", session="session-E", folder=tree)
    assert allowed(bash(project, "tools/runner.sh run --module pkg.train", session="session-E", cwd=tree))
