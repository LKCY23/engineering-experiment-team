"""CI runs the check tool from a folder that holds three files of the team and no other (ci/team-ci-check.yml)."""
import ast
import json
import re
import shutil
import subprocess
import sys

import pytest

import spec
from github import FakeGitHub

THREE = ("check.py", "teamlib.py", "authorlib.py")
LATER = ("slots", "delivery", "deliver")


def imports_at_load(path):
    """The modules that a file imports as it is loaded: outside every function."""
    found = set()

    def walk(node):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                continue
            if isinstance(child, ast.Import):
                found.update(alias.name.split(".")[0] for alias in child.names)
            elif isinstance(child, ast.ImportFrom):
                found.add((child.module or "").split(".")[0])
            walk(child)
    walk(ast.parse(path.read_text(encoding="utf-8")))
    return found


def test_the_workflow_takes_exactly_these_three():
    text = (spec.ROOT / "ci" / "team-ci-check.yml").read_text(encoding="utf-8")
    assert re.search(r"for name in ([^;]+); do", text).group(1).split() == list(THREE)


@pytest.mark.parametrize("name", THREE)
def test_none_of_the_three_loads_a_later_module(name):
    assert not imports_at_load(spec.ROOT / "tools" / name) & set(LATER)


@pytest.fixture
def alone(project, tmp_path):
    folder = tmp_path / "alone" / "team"
    folder.mkdir(parents=True)
    for name in THREE:
        shutil.copy(spec.ROOT / "tools" / name, folder / name)
    project.alone = folder
    return project


def run(project, tree, *args, **env):
    # -I: neither the folder of the test nor PYTHONPATH may lend a module that CI does not have.
    return subprocess.run([sys.executable, "-I", "-c", (
        "import runpy, sys; sys.path.insert(0, %r); sys.argv = ['check.py'] + %r; runpy.run_path(%r, run_name='__main__')"
        % (str(project.alone), list(args), str(project.alone / "check.py")))], cwd=str(tree), capture_output=True, text=True,
        env=project.env(env))


def test_the_checks_of_a_task_run_from_the_three_files_alone(alone):
    alone.add_task("S1-T3")
    alone.commit("board")
    alone.git("push", "-q", "origin", "main")
    tree = alone.passed_task("S1-T3")
    hub = FakeGitHub(alone)
    hub.open(7, alone.branch_of("S1-T3"), "S1-T3: a task", tree=tree, task="S1-T3")
    body = alone.tool("check.py", "--task", "S1-T3", "--pr-body", cwd=tree).stdout
    event = alone.base / "event.json"
    event.write_text(json.dumps({"pull_request": {"title": "S1-T3: a task", "body": body, "html_url": "", "draft": False}}))
    env = {"GITHUB_EVENT_NAME": "pull_request", "GITHUB_EVENT_PATH": str(event), "GITHUB_HEAD_REF": alone.branch_of("S1-T3")}
    done = run(alone, tree, "--ci", **env)
    assert done.returncode == 0, done.stdout[-1500:] + done.stderr[-1500:]
    assert "the checks of the task S1-T3" in done.stdout.replace("the 10 checks", "the checks") and "11 of 11 passed" in done.stdout
    gate = run(alone, tree, "--review-gate", **env)
    assert gate.returncode == 0 and "state=success" in gate.stdout, gate.stderr
    assert run(alone, tree, "--reserved-gate", **env).returncode == 0
    assert sorted(path.name for path in alone.alone.iterdir()) == sorted(THREE)


def test_the_checks_of_the_default_branch_run_from_the_three_files_alone(alone):
    done = run(alone, alone.root, "--ci", GITHUB_EVENT_NAME="push")
    assert done.returncode == 0 and "11 of 11 passed" in done.stdout, done.stdout[-1500:] + done.stderr[-1500:]
