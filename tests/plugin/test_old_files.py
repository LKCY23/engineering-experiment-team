"""A project that still holds the team's own files, as every project did before 0.28.0, or an old branch of one (docs/plugin.md, Sections 6 and 7).

This release puts no such file into a project. It knows them, takes up nothing beside them, and says how a project is brought over.
"""
import json
import subprocess
import sys

import pytest

import fixtures
from _plugin import ROOT, Loaded

import teamlib


@pytest.fixture
def held(tmp_path):
    project = Loaded(tmp_path)
    project.hold_the_files()
    project.commit("the team's files")
    return project


@pytest.fixture
def bridged(tmp_path):
    """A project over the bridge of 0.27.1: GitHub's checks of the team are still there, and nothing that loads it."""
    project = Loaded(tmp_path)
    project.hold_the_files(bridge=True)
    project.commit("the bridge")
    project.git("push", "-q", "origin", "main")
    return project


def deploy(command, project, *args, cwd=None):
    return subprocess.run([sys.executable, str(ROOT / "tools/deploy.py"), command, "--project", str(cwd or project.root), *args],
                          capture_output=True, text=True, env=fixtures.clean_environment())


@pytest.mark.parametrize("command", [["setup"], ["status"], ["switch", "--to", "v" + teamlib.loaded_version()]])
def test_it_is_told_the_release_that_brings_it_over_and_nothing_is_changed(held, command):
    done = deploy(command[0], held, *command[1:])
    assert done.returncode == 2 and "`deploy.py bridge` of the release 0.27.1" in done.stderr, done.stdout + done.stderr
    assert held.git("status", "--porcelain") == ""


def test_the_check_tool_names_the_files_and_the_lock(held):
    code, said = held.shell("eet check")
    assert code == 2 and "[ ]  8  " in said and "files of the team's own are here (first: .claude/agents/analyst.md)" in said
    assert "team/deploy-lock.json is here" in said


def test_a_bridge_that_is_still_there_is_no_fault_and_is_said(bridged):
    """The checks of the team on GitHub leave in a pull request of the project, before or after it has this release."""
    assert teamlib.bridged(bridged.root) and not teamlib.holds_the_team(bridged.root) and teamlib.came_back(bridged.root) == []
    code, said = bridged.shell("eet check")
    assert code == 0 and "11 of 11 passed" in said and "No session needs them" in said, said
    done = deploy("status", bridged)
    assert "status:          no difference" in done.stdout and "note: the workflows `team-ci*.yml`" in done.stdout


def test_once_the_lock_is_gone_what_github_ran_is_a_file_too_many(bridged):
    (bridged.root / "team/deploy-lock.json").unlink()
    assert teamlib.came_back(bridged.root) == [".claude/team/authorlib.py", ".claude/team/check.py", ".claude/team/teamlib.py", ".github/workflows/team-ci.yml"]


def test_the_team_works_behind_the_bridge_and_edits_none_of_it(bridged):
    bridged.add_task("S1-T3")
    bridged.commit("board")
    bridged.git("push", "-q", "origin", "main")
    tree = bridged.worktree("dev", "s1/t3-work")
    code, said = bridged.shell("eet role set developer S1-T3", cwd=tree)
    assert code == 0, said
    for path in (".claude/team/check.py", ".github/workflows/team-ci.yml", "team/deploy-lock.json", ".claude/hooks/team/x.py"):
        assert bridged.call("Write", file_path=str(tree / path), content="x", cwd=tree) != "", path


@pytest.mark.parametrize("before, after", [("the files", "the bridge"), ("the files", "nothing"), ("the bridge", "nothing")])
def test_an_old_worktree_takes_the_default_branch_first_only_where_it_loads_the_team(tmp_path, before, after):
    project = Loaded(tmp_path)
    project.hold_the_files(bridge=before == "the bridge")
    project.add_task("S1-T3")
    project.commit("before")
    project.git("push", "-q", "origin", "main")
    tree = project.worktree("dev", "s1/t3-work")
    project.git("rm", "-rq", ".claude", ".github", "team/deploy-lock.json")
    if after == "the bridge":
        project.hold_the_files(bridge=True)
    project.commit("after")
    project.git("push", "-q", "origin", "main")
    code, said = project.shell("eet role set developer S1-T3", cwd=tree)
    if before == "the bridge":
        assert code == 0, said
        return
    assert code == 2 and "in a worktree merge it" in said and str(tree) in said, said
    project.git("merge", "-q", "origin/main", cwd=tree)
    code, said = project.shell("eet role set developer S1-T3", session="session-2", cwd=tree)
    assert code == 0, said


HOOKED = json.dumps({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "python3 .claude/hooks/team/mode_line.py"}]}]}})
BACK = {".claude/hooks/team/lessons.py": "pass\n", ".claude/skills/team-review-code/SKILL.md": "# Review\n", ".claude/settings.json": HOOKED,
        ".claude/agents/developer.md": (ROOT / "agents/developer.md").read_text(encoding="utf-8")}


@pytest.mark.parametrize("path", [*BACK, ".claude/team/role.py", ".claude/team/check.py", ".claude/skills/team-old/reference/a.md", ".github/workflows/team-ci-check.yml"])
def test_a_file_that_comes_back_is_seen(loaded, path):
    loaded.write(path, BACK.get(path, "x\n"), cwd=loaded.own)
    assert teamlib.loads_the_team(loaded.own) == (path in BACK) and teamlib.came_back(loaded.own) == [path]
    code, said = loaded.shell("eet check", cwd=loaded.own)
    assert code == 2 and "(first: %s)" % path in said
    if path in BACK:
        code, said = loaded.shell("eet role set developer S1-T3", cwd=loaded.own)
        assert code == 2 and "in a worktree merge it" in said and "What is there: " + path in said
    else:
        done = deploy("status", loaded, cwd=loaded.own)
        assert done.returncode == 2 and "beside the plugin: " + path in done.stdout


def test_what_is_the_project_s_own_or_left_by_python_is_none_of_the_team_s(loaded):
    for path in (".claude/agents/developer.md", ".claude/agents/helper.md", ".claude/skills/mine/SKILL.md", ".claude/hooks/mine.py", ".github/workflows/project-ci.yml",
                 ".claude/hooks/team/__pycache__/write_guard.cpython-312.pyc", ".claude/team/__pycache__/check.cpython-312.pyc", ".claude/team/.DS_Store"):
        loaded.write(path, "You are my own developer.\n")
    assert not teamlib.loads_the_team(loaded.root) and teamlib.came_back(loaded.root) == []


def test_the_block_that_comes_back_is_seen_and_other_words_are_free(loaded):
    loaded.write("CLAUDE.md", "# Mine\n\nOther words.\n", cwd=loaded.own)
    assert loaded.shell("eet check", cwd=loaded.own)[0] == 0
    loaded.write("CLAUDE.md", "# Mine\n\n<!-- engineering-experiment-team: begin (x) -->\n## Team\n<!-- engineering-experiment-team: end -->\n", cwd=loaded.own)
    code, said = loaded.shell("eet check", cwd=loaded.own)
    assert code == 2 and "CLAUDE.md holds the team's block" in said


def test_what_was_merged_before_the_bridge_needs_no_delivery_after_the_lock_is_gone_either(tmp_path):
    """The commit of the bridge stays where the audit begins, also once the pull request that takes the rest out has merged."""
    import delivery
    project = Loaded(tmp_path)
    project.write("team/deploy-lock.json", '{"team_version": "0.24.0"}\n')
    project.commit("a release without a delivery")
    project.write("team/deploy-lock.json", '{\n  "bridge": true,\n  "team_version": "0.27.0"\n}\n')
    project.commit("the bridge")
    bridge = project.git("rev-parse", "HEAD")
    project.git("rm", "-q", "team/deploy-lock.json")
    project.commit("the end")
    project.git("push", "-q", "origin", "main")
    pmap = teamlib.ProjectMap.load(project.root)
    with delivery.scratch(project.root, pmap) as place:
        place.default_tip()
        assert delivery.beginning(project.root, pmap, place) == bridge


def test_no_session_puts_the_files_of_an_older_release_into_a_project(loaded, tmp_path):
    """0.27.1 lies beside this release, or its clone does, and its programs are the author's as well."""
    old = tmp_path / "old"
    for path in ("tools/deploy.py", "tools/teamlib.py", "author/skills/team-deploy/act.py", "author/skills/team-deploy/after_merge.py"):
        loaded.write(path, "", cwd=old)
    loaded.shell("eet role set developer S1-T3", cwd=loaded.own)
    for command in ("tools/deploy.py install --project .", "tools/deploy.py bridge --project .", "author/skills/team-deploy/after_merge.py . 7"):
        assert "is the author's to run" in loaded.call("Bash", command="python3 %s/%s" % (old, command), cwd=loaded.own), command
    assert "is a hook of the team" in loaded.call("Bash", command="python3 %s/author/skills/team-deploy/act.py < x.json" % old, cwd=loaded.own)
