"""`tools/deploy.py`: what `setup` writes into a project and what it leaves alone, and what `status` says (docs/deployment.md, Sections 5 to 9).

Each case is on a project built fresh. What a release has to do with it is in `tests/plugin/test_versions.py`.
"""
from __future__ import annotations

import ast
import json
import re
import subprocess
import sys

import pytest

import spec
from _team import clean_environment, commit, git, new_project, snapshot

SCRIPT = spec.ROOT / "tools" / "deploy.py"
SETTINGS = ".claude/settings.json"
FILLED = {"ci_tests": "make test", "project_label": "p1", "author_account": "a", "team_repository": "a/team"}


@pytest.fixture
def project(tmp_path):
    return new_project(tmp_path)


def deploy(command, project, *args, script=SCRIPT):
    return subprocess.run([sys.executable, str(script), command, "--project", str(project), *args], capture_output=True, text=True, env=clean_environment())


def ok(done):
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout


def refused(done, *said):
    assert done.returncode == 2 and "[team deploy] refused:" in done.stderr, done.stdout + done.stderr
    for words in said:
        assert words in done.stderr, done.stderr


def set_up(project):
    said = ok(deploy("setup", project))
    commit(project, "set up")
    return said


def read(project, path):
    return (project / path).read_text(encoding="utf-8")


def write(project, path, text):
    (project / path).parent.mkdir(parents=True, exist_ok=True)
    (project / path).write_text(text, encoding="utf-8")


def template():
    return json.loads((spec.ROOT / "templates/project.json").read_text(encoding="utf-8"))


def set_map(project, **fields):
    write(project, "team/project.json", json.dumps(dict(json.loads(read(project, "team/project.json")), **fields), indent=2) + "\n")


def with_map(tmp_path, files=None, **fields):
    return new_project(tmp_path, files=dict({"team/project.json": json.dumps(dict(template(), **fields), indent=2) + "\n"}, **(files or {})))


def rules_of(project):
    return json.loads(read(project, SETTINGS)).get("permissions", {}).get("deny", []) if (project / SETTINGS).is_file() else []


# --- what `setup` writes, and what it leaves alone ---

def test_setup_commits_nothing_and_stages_nothing(project):
    before = git(project, "rev-parse", "HEAD")
    ok(deploy("setup", project))
    assert git(project, "rev-parse", "HEAD") == before and git(project, "diff", "--cached", "--name-only") == ""
    assert not [path for path in snapshot(project) if path.endswith(".team-deploy-tmp")]


def test_every_file_of_the_design_s_table_is_there_and_no_other(project):
    rows = spec.table(spec.section(spec.document("deployment.md"), "5. The project's own files"), "File")
    before = set(snapshot(project))
    ok(deploy("setup", project))
    named = [term for row in rows for term in spec.code_terms(row[0])]
    made = set(snapshot(project)) - before
    for path in made:
        assert any(path == name or name.endswith("/<role>.md") and path.startswith(name[:-len("<role>.md")]) for name in named), path
    for name in named:
        assert name.endswith("/<role>.md") or name in made or name == SETTINGS, name
    assert SETTINGS not in made, "nothing is sealed, so there is no rule to write"


LIVED_IN = json.dumps({"permissions": {"allow": ["Bash(uv run pytest:*)"], "deny": ["Read(./secrets/**)"]},
                       "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "tools/own-guard.sh"}]}]},
                       "env": {"PROJECT": "p1"}}, indent=4) + "\n"


def test_the_settings_gain_the_deny_rules_and_keep_everything_else_as_it_was(tmp_path):
    project = with_map(tmp_path, sealed=["data/test/**"], files={SETTINGS: LIVED_IN, "CLAUDE.md": "# Rules\n"})
    set_up(project)
    before, text = json.loads(LIVED_IN), read(project, SETTINGS)
    after = json.loads(text)
    assert list(after) == list(before) and text.startswith('{\n    "permissions"') and text.endswith("}\n"), "its order and its form"
    assert after["hooks"] == before["hooks"] and after["env"] == before["env"] and after["permissions"]["allow"] == before["permissions"]["allow"]
    assert after["permissions"]["deny"] == ["Read(./secrets/**)"] + everywhere(project, "data/test/**"), "the project's own rule stays, and stays first"
    assert read(project, "CLAUDE.md") == "# Rules\n"


@pytest.mark.parametrize("text, says", [("{ not json", "is not valid JSON"), ("[]", "is not a list of settings"),
                                        ('{"permissions": {"deny": "x"}}', "does not have the form"), ('{"permissions": []}', "does not have the form")])
def test_settings_that_cannot_be_read_stop_it(tmp_path, text, says):
    project = with_map(tmp_path, sealed=["data/test/**"], files={SETTINGS: text})
    before = snapshot(project)
    refused(deploy("setup", project), says, "Nothing is changed")
    assert snapshot(project) == before


def test_an_unsaved_change_in_a_file_that_it_would_write_stops_everything(tmp_path):
    project = with_map(tmp_path, sealed=["data/test/**"], files={SETTINGS: LIVED_IN})
    write(project, SETTINGS, LIVED_IN.replace("p1", "p2"))
    before = snapshot(project)
    refused(deploy("setup", project), "changes that are not committed", SETTINGS)
    assert snapshot(project) == before


# --- the deny rules, written from the project map ---

def everywhere(project, path):
    """Where a sealed path inside the project is closed: the session's worktree, the main folder, the other worktrees."""
    main = "/" + project.resolve().as_posix()
    return ["Read(%s)" % place for place in ("./" + path, main + "/" + path, main + "/.claude/worktrees/*/" + path)]


def test_with_nothing_sealed_there_is_no_rule(project):
    set_up(project)
    assert not (project / SETTINGS).exists()


def test_the_sealed_paths_of_the_map_are_closed_to_reading(tmp_path):
    patterns = ["data/test/**", "data/heldout.csv", "results/final/*/raw/**"]
    project = with_map(tmp_path, sealed=patterns)
    set_up(project)
    assert rules_of(project) == [rule for pattern in patterns for rule in everywhere(project, pattern)]


def test_a_sealed_path_is_closed_in_the_main_folder_also_when_it_runs_on_a_worktree(tmp_path):
    """`./` means the session's own worktree, and a file that git ignores lies in the main folder (issue 39)."""
    project = with_map(tmp_path)
    set_up(project)
    other = tmp_path / "other"
    git(project, "worktree", "add", "-q", str(other), "-b", "other")
    set_map(other, sealed=["data/held/**"])
    commit(other, "a sealed path")
    ok(deploy("setup", other))
    assert rules_of(other) == everywhere(project, "data/held/**"), "the main folder is the project's, and not the worktree that the script was run on"


def test_a_sealed_folder_outside_the_project_is_closed_by_its_full_path(tmp_path):
    project = with_map(tmp_path, sealed=["~/heldout/p1/**", "/Volumes/vault/p1"])
    set_up(project)
    assert rules_of(project) == ["Read(~/heldout/p1/**)", "Read(//Volumes/vault/p1)"], "a permission rule names a full path with //"


@pytest.mark.parametrize("pattern", ["**/heldout/**", "~/**", "/**", "~"])
def test_a_sealed_pattern_that_names_no_folder_or_too_wide_a_one_is_refused(tmp_path, pattern):
    project = with_map(tmp_path, sealed=[pattern])
    before = snapshot(project)
    refused(deploy("setup", project), "begins with a wildcard, or names a folder as wide as", "Nothing is changed")
    assert snapshot(project) == before


# --- the draft of the project map ---

def test_the_draft_fills_in_what_it_finds_and_writes_todo_where_it_cannot_tell(tmp_path):
    project = new_project(tmp_path, files={"plan/path-log.md": "# Path log\n", "plan/experiment-log.md": "# Log\n",
                                           "plan/validation-plan.md": "# A plan\n", "plan/compute-plan.md": "# Another\n"})
    git(project, "remote", "add", "origin", "git@github.com:the-author/a-study.git")
    output = ok(deploy("setup", project))
    data = json.loads(read(project, "team/project.json"))
    assert data["paths"]["decision_log"] == "plan/path-log.md" and data["decision_log_form"] == "own"
    assert data["paths"]["experiment_log"] == "plan/experiment-log.md"
    assert "plan/path-log.md" in data["writes"]["coordinator"] and "plan/decision-log.md" not in data["writes"]["coordinator"]
    assert data["paths"]["plan"] == "TODO", "two files could be the plan, so the author says which"
    assert data["author_account"] == "the-author" and data["ci_tests"] == "TODO" and data["project_label"] == "TODO"
    assert not (project / "plan/research-plan.md").exists() and not (project / "plan/decision-log.md").exists()
    assert read(project, "plan/path-log.md") == "# Path log\n"
    assert "fields to fill: paths.plan, ci_tests" in output
    assert "paths.plan: TODO, one of plan/compute-plan.md, plan/validation-plan.md" in output


def test_the_draft_is_the_template_where_the_project_has_nothing(project):
    set_up(project)
    drafted = dict(json.loads(read(project, "team/project.json")), team_repository="TODO")  # which an address of this repository may fill in
    assert drafted == template(), "no remote and no record yet: nothing to fill in"


def test_a_project_map_that_is_there_is_never_changed(tmp_path):
    mine = dict(template(), ci_tests="make test")
    mine["paths"]["plan"] = "docs/the-plan.md"
    text = json.dumps(mine, indent=4) + "\n"
    project = new_project(tmp_path, files={"team/project.json": text, "docs/the-plan.md": "# The plan\n"})
    set_up(project)
    assert read(project, "team/project.json") == text and not (project / "plan/research-plan.md").exists(), "the plan is where the map says"


# --- what `status` says ---

def test_status_of_a_folder_that_is_no_project_of_the_team(project):
    done = deploy("status", project)
    assert done.returncode == 2 and "is no project of the team" in done.stdout and "status:          not set up" in done.stdout


def test_status_says_what_the_map_still_lacks_and_that_no_release_is_chosen(project):
    set_up(project)
    done = deploy("status", project)
    assert done.returncode == 2 and "none chosen: run `setup` or `switch`" in done.stdout, "a working folder is no installed release, and chooses none"
    assert "fields to fill: author_account, ci_tests" in done.stdout and "status:          no difference" in done.stdout
    set_map(project, **FILLED)
    (project / "team/board.md").unlink()
    assert "records that do not exist: team/board.md (paths.board)" in deploy("status", project).stdout
    write(project, "team/board.md", "# Board\n")
    assert "Project map:     complete" in deploy("status", project).stdout


def test_status_names_a_deny_rule_that_was_taken_out_of_the_settings_and_setup_puts_it_back(tmp_path):
    project = with_map(tmp_path, sealed=["data/test/**"])
    set_up(project)
    settings = json.loads(read(project, SETTINGS))
    settings["permissions"]["deny"].remove("Read(./data/test/**)")
    write(project, SETTINGS, json.dumps(settings, indent=2) + "\n")
    commit(project, "a rule less")
    done = deploy("status", project)
    assert "does not hold Read(./data/test/**): run `setup`" in done.stdout and "status:          1 differences" in done.stdout
    ok(deploy("setup", project))
    assert "status:          no difference" in deploy("status", project).stdout


def test_status_names_a_sealed_path_that_git_does_not_ignore(tmp_path):
    project = with_map(tmp_path, sealed=["data/test/**"])
    set_up(project)
    said = "note: the sealed path data/test/** is not ignored by git"
    assert said in deploy("status", project).stdout
    write(project, ".gitignore", read(project, ".gitignore") + "data/test/\n")
    assert said not in deploy("status", project).stdout


@pytest.mark.parametrize("ignored, says", [("*.pyc\n", ["`.scratch/`", "`.claude/worktrees/`"]), (".scratch/\n", ["`.claude/worktrees/`"]),
                                           (".scratch/\n.claude/worktrees/\n", [])])
def test_status_says_when_the_team_s_own_folders_are_not_ignored(tmp_path, ignored, says):
    project = new_project(tmp_path, files={".gitignore": ignored})
    set_up(project)
    assert re.findall(r"note: (\S+) is not ignored by git here", deploy("status", project).stdout) == says


# --- what the script needs, and what it never does ---

def test_the_project_must_be_the_top_folder_of_a_git_repository(tmp_path, project):
    plain = tmp_path / "plain"
    plain.mkdir()
    refused(deploy("setup", plain), "is not a git repository")
    (project / "sub").mkdir()
    refused(deploy("setup", project / "sub"), "must name the top folder of the repository")
    refused(deploy("setup", tmp_path / "nowhere"), "is not a folder")


def test_the_script_uses_only_the_standard_library_and_no_network():
    source = SCRIPT.read_text(encoding="utf-8")
    imported = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.add(node.module.split(".")[0])
    assert imported <= {"__future__", "sys", "argparse", "datetime", "fnmatch", "json", "os", "re", "shlex", "subprocess", "pathlib",
                        "teamlib", "installed"}, "and the team's own files beside it"
    for word in ("commit", "push", "fetch", "pull", "clone"):
        assert not re.findall(r"git\([^)]*\"%s\"" % word, source), "the script never runs git %s" % word


def test_the_script_checks_the_python_it_runs_on_before_anything_else():
    source = SCRIPT.read_text(encoding="utf-8")
    ast.parse(source, feature_version=(3, 8))
    assert source.index("sys.version_info < (3, 12)") < source.index("import argparse")


def test_the_commands_are_those_of_the_design():
    rows = spec.table(spec.section(spec.document("deployment.md"), "7. The script"), "Command")
    import deploy as script
    assert sorted(row[0].strip("`") for row in rows) == sorted(script.COMMANDS)
    for gone in ("install", "update", "remove", "bridge", "plan"):
        assert deploy(gone, spec.ROOT).returncode == 2, "argparse knows no such command"
    assert deploy("setup", spec.ROOT, "--to", "v1.0.0").returncode == 1
