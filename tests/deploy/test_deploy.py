"""P3-1 and P3-2: `tools/deploy.py`. The fourteen cases of the deployment design, Section 10,
each on a project built fresh, and what else the design says the script does and never does.
"""
from __future__ import annotations

import ast
import json
import re
import shlex
import subprocess
import sys

import pytest
from pathlib import Path

import spec
from _team import ROLES, Team, clean_environment, commit, git, new_project, snapshot

LOCK = "team/deploy-lock.json"
SETTINGS = ".claude/settings.json"
BEGIN = "<!-- engineering-experiment-team: begin"
END = "<!-- engineering-experiment-team: end -->"


@pytest.fixture
def team(tmp_path):
    return Team(tmp_path)


@pytest.fixture
def project(tmp_path):
    return new_project(tmp_path)


def ok(done):
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout


def refused(done, *said):
    assert done.returncode == 2, done.stdout + done.stderr
    assert "[team deploy] refused:" in done.stderr
    for words in said:
        assert words in done.stderr, done.stderr
    return done.stderr


def installed(team, project, *args):
    ok(team.deploy("install", project, *args))
    commit(project, "Team: install")
    return json.loads((project / LOCK).read_text())


def read(project, path):
    return (project / path).read_text(encoding="utf-8")


def write(project, path, text):
    (project / path).parent.mkdir(parents=True, exist_ok=True)
    (project / path).write_text(text, encoding="utf-8")


def set_map(project, **fields):
    data = json.loads(read(project, "team/project.json"))
    data.update(fields)
    write(project, "team/project.json", json.dumps(data, indent=2) + "\n")


# ---------------------------------------------------------------------------
# case 1


def test_case_1_install_into_an_empty_project_puts_every_file_of_section_3_in_place(team, project):
    ok(team.deploy("install", project))
    files = snapshot(project)
    for role in ROLES:
        assert ".claude/agents/%s.md" % role in files
        assert "team/lessons/%s.md" % role in files
    for skill in ("team-protocol", "team-coordinate", "team-mode", "team-approve", "team-update", "team-worker-parallel", "team-review-code", "team-review-runs", "team-review-results",
                  "team-review-math", "team-review-card"):
        assert ".claude/skills/%s/SKILL.md" % skill in files
    assert ".claude/skills/team-protocol/reference/handover.md" in files
    for name in ("write_guard.py", "sealed_guard.py", "command_guard.py", "worker_guard.py", "worker_life.py",
                 "lessons.py", "status_recorder.py", "author_command.py", "away_guard.py", "session_guard.py", "mode_line.py", "session_env.py"):
        assert ".claude/hooks/team/" + name in files
    for name in ("authorlib.py", "installed.py", "check.py", "role.py", "teamlib.py", "VERSION"):
        assert ".claude/team/" + name in files
    for path in (".github/workflows/team-ci.yml", ".github/workflows/team-ci-default.yml", SETTINGS, "CLAUDE.md", "team/project.json", "team/board.md",
                 "team/delegations.md", "team/lessons/all.md", "team/models.json", "plan/research-plan.md",
                 "plan/decision-log.md", "plan/experiment-log.md", LOCK):
        assert path in files, path
    assert ".github/CODEOWNERS" not in files, "single-account mode writes no code owners"
    assert ".claude/team/deploy.py" not in files and ".claude/hooks/team/settings-fragment.json" not in files
    assert not [path for path in files if path.endswith(".team-deploy-tmp")]


def test_case_1_status_then_reports_no_difference(team, project):
    installed(team, project)
    done = team.deploy("status", project)
    assert done.returncode == 0, done.stdout
    assert "status:          no difference; the project map has gaps" in done.stdout
    assert "Team version:    deployed 0.1.0 (v0.1.0, " in done.stdout
    assert "fields to fill: author_account, ci_tests, team_repository, project_label" in done.stdout


def test_case_1_every_target_of_the_design_s_table_is_covered(team, project):
    """Section 3 of the deployment design names each source and where it lands."""
    rows = spec.table(spec.section(spec.document("deployment.md"), "3. Where each part lands"), "Source")
    lock = installed(team, project)
    deployed = set(lock["files"])
    for source, target, kind in rows:
        if kind != "The team's":
            continue
        folder = re.search(r"`([^`<*]+)", target).group(1)
        assert any(path.startswith(folder) for path in deployed), (source, target)
    for path in deployed:
        assert any(path.startswith(re.search(r"`([^`<*]+)", target).group(1))
                   for _, target, kind in rows if kind == "The team's"), path


def test_case_1_the_copies_are_the_files_of_the_release_and_the_lock_holds_their_checksums(team, project):
    import hashlib
    lock = installed(team, project)
    assert lock["team_version"] == "0.1.0" and lock["source_tag"] == "v0.1.0"
    assert lock["source_commit"] == git(team.root, "rev-parse", "v0.1.0")
    assert re.fullmatch(r"\d{4}-\d\d-\d\d", lock["deployed_on"])
    assert (project / ".claude/agents/developer.md").read_bytes() == (team.root / "agents/developer.md").read_bytes()
    assert (project / ".claude/hooks/team/write_guard.py").read_bytes() == (team.root / "hooks/write_guard.py").read_bytes()
    for name in ("team-ci.yml", "team-ci-default.yml"):
        assert (project / ".github/workflows" / name).read_bytes() == (team.root / "ci" / name).read_bytes(), name
    for path, expected in lock["files"].items():
        assert "sha256:" + hashlib.sha256((project / path).read_bytes()).hexdigest() == expected, path
    assert set(lock["files"]) == {path for path in snapshot(project)
                                  if path.startswith((".claude/agents/", ".claude/skills/", ".claude/hooks/team/", ".claude/team/"))
                                  or path in (".github/workflows/team-ci.yml", ".github/workflows/team-ci-default.yml")}


def fragment_for(team, project):
    """The settings fragment as it lands in a project: its hooks' commands name the project's main folder."""
    main = shlex.quote(Path(project).resolve().as_posix())
    fragment = json.loads(team.read("hooks/settings-fragment.json"))
    for entries in fragment["hooks"].values():
        for entry in entries:
            for hook in entry["hooks"]:
                assert "<main folder>" in hook["command"]
                hook["command"] = hook["command"].replace("<main folder>", main)
    return fragment


def test_case_1_the_settings_hold_the_fragment_and_the_block_is_the_template(team, project):
    lock = installed(team, project)
    fragment = fragment_for(team, project)
    settings = json.loads(read(project, SETTINGS))
    assert {key: value for key, value in settings.items() if key not in ("sandbox", "permissions")} == fragment
    assert set(lock["settings_entries"]["settings"]) == {"autoMemoryEnabled", "sandbox"}
    assert [item["event"] for item in lock["settings_entries"]["hooks"]] == \
        ["PreToolUse"] * 7 + ["SessionStart"] * 4 + ["SubagentStart"] * 3 + ["SubagentStop"] * 2 + \
        ["UserPromptExpansion"] + ["UserPromptSubmit"] * 2 + ["PostToolBatch"] + ["PermissionRequest"] * 2 + \
        ["Notification", "Stop", "StopFailure", "SessionEnd"]
    assert read(project, "CLAUDE.md") == team.read("templates/CLAUDE.block.md").rstrip("\n") + "\n"


def run_hook(command, start, cwd, tool_input, tool="Edit"):
    """Run a hook's command as Claude Code does: a shell, the folder the session started in, and the call on its input."""
    call = {"session_id": "s1", "hook_event_name": "PreToolUse", "tool_name": tool, "cwd": str(cwd), "tool_input": tool_input}
    return subprocess.run(["/bin/sh", "-c", command], cwd=cwd, input=json.dumps(call), capture_output=True, text=True,
                          env=dict(clean_environment(), CLAUDE_PROJECT_DIR=str(start)))


def guard_command(project, script="write_guard.py"):
    entries = json.loads(read(project, SETTINGS))["hooks"]["PreToolUse"]
    return next(hook["command"] for entry in entries for hook in entry["hooks"] if script in hook["command"])


@pytest.mark.parametrize("name", ["a study", "it's a study", "plain"])
def test_a_session_that_was_moved_into_the_project_meets_the_team_s_guards(team, tmp_path, name):
    """Claude Code keeps `CLAUDE_PROJECT_DIR` at the folder the session started in, and takes the settings of the new one."""
    place = tmp_path / name
    place.mkdir()
    project = new_project(place)
    installed(team, project)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    command = guard_command(project)
    allowed = run_hook(command, elsewhere, project, {"file_path": str(project / "notes.md")})
    refused = run_hook(command, elsewhere, project, {"file_path": str(project / "team/project.json")})
    assert allowed.returncode == 0, allowed.stderr
    assert refused.returncode == 2 and "[team write guard]" in refused.stderr and "can't open" not in refused.stderr


def test_a_session_that_started_in_a_worktree_keeps_that_worktree_s_hooks(team, project, tmp_path):
    installed(team, project)
    commit(project, "Team: install")
    tree = project / ".claude" / "worktrees" / "w1"
    git(project, "worktree", "add", "-q", "-b", "w1", str(tree))
    (tree / ".claude/hooks/team/write_guard.py").write_text("import sys\nsys.stderr.write('the worktree\\'s own')\nsys.exit(2)\n", encoding="utf-8")
    command = guard_command(project)
    assert "the worktree's own" in run_hook(command, tree, tree, {"file_path": str(tree / "notes.md")}).stderr
    assert run_hook(command, tmp_path, tree, {"file_path": str(tree / "notes.md")}).returncode == 0, "moved: the main folder's"


def test_where_neither_folder_holds_the_hook_the_call_is_refused(team, project, tmp_path):
    installed(team, project)
    command = guard_command(project)
    (project / ".claude/hooks/team/write_guard.py").unlink()
    found = run_hook(command, tmp_path, project, {"file_path": str(project / "notes.md")})
    assert found.returncode == 2, "Claude Code takes exit code 2 as a refusal"


def test_status_says_when_the_hook_entries_name_another_main_folder(team, project, tmp_path):
    installed(team, project)
    commit(project, "Team: install")
    moved = tmp_path / "moved"
    subprocess.run(["cp", "-R", str(project), str(moved)], check=True)
    done = team.deploy("status", moved)
    assert done.returncode == 2 and "the hook entries name another main folder" in done.stdout
    ok(team.deploy("update", moved))
    assert "the hook entries name another main folder" not in team.deploy("status", moved).stdout
    assert shlex.quote(moved.resolve().as_posix()) in guard_command(moved)


def test_case_1_the_installed_team_passes_its_own_check_tool_and_its_guard_runs(team, project):
    """The lock that deploy.py writes is the one check.py reads, and the hooks work from where they land."""
    installed(team, project)
    done = subprocess.run([sys.executable, ".claude/team/check.py"], cwd=project, capture_output=True, text=True,
                          env=clean_environment())
    assert done.returncode == 0, done.stdout + done.stderr
    assert "11 of 11 passed" in done.stdout
    edit = {"session_id": "s", "cwd": str(project), "hook_event_name": "PreToolUse", "tool_name": "Edit",
            "tool_input": {"file_path": str(project / ".claude/agents/developer.md")}}
    done = subprocess.run([sys.executable, ".claude/hooks/team/write_guard.py"], cwd=project, input=json.dumps(edit),
                          capture_output=True, text=True, env=clean_environment())
    assert done.returncode == 2, "a deployed file is never edited in a project"


def test_install_never_commits_and_stages_nothing(team, project):
    before = git(project, "rev-parse", "HEAD")
    ok(team.deploy("install", project))
    assert git(project, "rev-parse", "HEAD") == before
    assert git(project, "diff", "--cached", "--name-only") == ""


# ---------------------------------------------------------------------------
# cases 2 and 3


def test_case_2_a_second_install_is_refused_and_changes_nothing(team, project):
    installed(team, project)
    before = snapshot(project)
    refused(team.deploy("install", project), "the team is already deployed here, in version 0.1.0")
    assert snapshot(project) == before


CLAUDE_BEFORE = "# Project rules\n\nKeep the logs.\n"
TEAMS = "CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS"
SETTINGS_BEFORE = json.dumps({
    "permissions": {"allow": ["Bash(uv run pytest:*)"], "deny": ["Read(./secrets/**)"]},
    "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "tools/own-guard.sh"}]}]},
    "env": {"PROJECT": "p1"},
}, indent=2) + "\n"


@pytest.fixture
def lived_in(tmp_path):
    return new_project(tmp_path, files={"CLAUDE.md": CLAUDE_BEFORE, SETTINGS: SETTINGS_BEFORE})


def test_case_3_what_the_project_wrote_in_the_shared_files_is_unchanged(team, lived_in):
    installed(team, lived_in)
    text = read(lived_in, "CLAUDE.md")
    assert text.startswith(CLAUDE_BEFORE), "byte for byte outside the block"
    assert text[len(CLAUDE_BEFORE):].lstrip("\n").startswith(BEGIN) and text.endswith(END + "\n")
    before, after = json.loads(SETTINGS_BEFORE), json.loads(read(lived_in, SETTINGS))
    assert list(after)[:3] == list(before), "the file is never reordered"
    assert after["permissions"]["allow"] == before["permissions"]["allow"]
    assert after["env"] == dict(before["env"], CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS="0"), "the team's variable beside the project's"
    assert after["permissions"]["deny"][0] == "Read(./secrets/**)", "the project's own rule stays, and stays first"
    assert after["hooks"]["PreToolUse"][0] == before["hooks"]["PreToolUse"][0], "the project's own hook stays first"
    assert len(after["hooks"]["PreToolUse"]) == 8 and after["autoMemoryEnabled"] is False


def test_case_3_an_entry_the_project_already_has_is_not_added_twice_and_not_claimed(team, tmp_path):
    project = new_project(tmp_path, files={SETTINGS: "{}\n"})
    fragment = fragment_for(team, project)
    mine = {"hooks": {"PreToolUse": [fragment["hooks"]["PreToolUse"][2]]}, "autoMemoryEnabled": False}
    (project / SETTINGS).write_text(json.dumps(mine, indent=2) + "\n", encoding="utf-8")
    git(project, "commit", "-q", "-am", "the project's own settings")
    lock = installed(team, project)
    after = json.loads(read(project, SETTINGS))
    assert after["hooks"]["PreToolUse"].count(fragment["hooks"]["PreToolUse"][2]) == 1
    assert "autoMemoryEnabled" not in lock["settings_entries"]["settings"], "the setting was the project's own"
    assert len(lock["settings_entries"]["hooks"]) == 25
    ok(team.deploy("remove", project))
    assert read(project, SETTINGS) == json.dumps(mine, indent=2) + "\n"


def test_case_3_the_team_s_variable_is_one_among_the_project_s_own_and_is_taken_out_alone(team, lived_in):
    lock = installed(team, lived_in)
    assert lock["settings_entries"]["env"] == {TEAMS: "0"} and "env" not in lock["settings_entries"]["created"]
    settings = json.loads(read(lived_in, SETTINGS))
    settings["env"][TEAMS] = "1"
    write(lived_in, SETTINGS, json.dumps(settings, indent=2) + "\n")
    done = team.deploy("status", lived_in)
    assert done.returncode == 2 and "no longer holds the variable %s under `env`" % TEAMS in done.stdout
    settings["env"][TEAMS] = "0"
    write(lived_in, SETTINGS, json.dumps(settings, indent=2) + "\n")
    ok(team.deploy("remove", lived_in))
    assert json.loads(read(lived_in, SETTINGS))["env"] == {"PROJECT": "p1"}


def test_case_3_a_project_without_variables_gets_the_list_and_loses_it_again(team, project):
    lock = installed(team, project)
    assert json.loads(read(project, SETTINGS))["env"] == {TEAMS: "0"} and "env" in lock["settings_entries"]["created"]
    write(project, ".claude/settings.local.json", json.dumps({"env": {TEAMS: "1"}}) + "\n")
    done = team.deploy("status", project)
    assert "note: .claude/settings.local.json sets %s to \"1\" in this folder" % TEAMS in done.stdout
    (project / ".claude/settings.local.json").unlink()
    ok(team.deploy("remove", project))
    assert not (project / SETTINGS).exists() or "env" not in json.loads(read(project, SETTINGS))


def test_case_14_install_is_refused_where_the_project_turned_agent_teams_on(team, tmp_path):
    project = new_project(tmp_path, files={SETTINGS: json.dumps({"env": {TEAMS: "1"}}, indent=2) + "\n"})
    before = snapshot(project)
    refused(team.deploy("install", project), "already sets the variable `%s` to \"1\" under `env`" % TEAMS,
            "the team needs \"0\"", "Nothing is changed")
    assert snapshot(project) == before


# ---------------------------------------------------------------------------
# cases 4 and 5


def test_case_4_status_names_a_file_of_the_team_that_was_edited_by_hand(team, project):
    installed(team, project)
    write(project, ".claude/agents/developer.md", read(project, ".claude/agents/developer.md") + "\nOne more rule.\n")
    done = team.deploy("status", project)
    assert done.returncode == 2
    assert "difference: edited by hand: .claude/agents/developer.md" in done.stdout
    assert "status:          1 differences" in done.stdout


def test_case_4_status_names_what_is_missing_or_gone(team, project):
    installed(team, project)
    (project / ".claude/hooks/team/sealed_guard.py").unlink()
    settings = json.loads(read(project, SETTINGS))
    settings["hooks"]["PreToolUse"].pop(0)
    settings["autoMemoryEnabled"] = True
    write(project, SETTINGS, json.dumps(settings, indent=2) + "\n")
    write(project, "CLAUDE.md", "# Only mine\n")
    done = team.deploy("status", project)
    assert done.returncode == 2
    assert "difference: missing: .claude/hooks/team/sealed_guard.py" in done.stdout
    assert "no longer holds the PreToolUse hook write_guard.py" in done.stdout
    assert "no longer holds the setting autoMemoryEnabled: false" in done.stdout
    assert "CLAUDE.md no longer holds the team's block" in done.stdout


def test_status_names_a_block_that_was_changed_between_its_lines(team, project):
    installed(team, project)
    write(project, "CLAUDE.md", read(project, "CLAUDE.md").replace("Never edit them here.", "Edit them freely."))
    done = team.deploy("status", project)
    assert done.returncode == 2 and "the team's block in CLAUDE.md was changed" in done.stdout


def test_status_of_a_project_without_the_team(team, project):
    done = team.deploy("status", project)
    assert done.returncode == 2 and "The team is not deployed" in done.stdout


def test_case_5_update_is_refused_while_a_file_of_the_team_is_edited_by_hand(team, project):
    installed(team, project)
    team.release("0.1.1", {"agents/developer.md": team.read("agents/developer.md") + "\nA new line.\n"})
    write(project, ".claude/agents/analyst.md", "mine now\n")
    commit(project, "an edit by hand")
    before = snapshot(project)
    refused(team.deploy("update", project), "edited by hand", ".claude/agents/analyst.md", "nothing is changed")
    assert snapshot(project) == before


# ---------------------------------------------------------------------------
# case 6


def second_release(team):
    return team.release("0.2.0", {
        "skills/team-review-card/SKILL.md": None,
        "skills/team-review-data/SKILL.md": "---\nname: team-review-data\ndescription: A new review.\n---\n",
        "agents/developer.md": team.read("agents/developer.md") + "\nA new line.\n",
        "templates/CLAUDE.block.md": team.read("templates/CLAUDE.block.md").replace(
            "## Engineering Experiment Team", "## Engineering Experiment Team, as updated"),
    })


def test_case_6_update_drops_a_file_adds_another_and_the_lock_matches(team, project):
    installed(team, project)
    second_release(team)
    output = ok(team.deploy("update", project))
    assert not (project / ".claude/skills/team-review-card").exists(), "the dropped file is gone, with its empty folder"
    assert (project / ".claude/skills/team-review-data/SKILL.md").exists()
    assert read(project, ".claude/agents/developer.md").endswith("A new line.\n")
    assert "## Engineering Experiment Team, as updated" in read(project, "CLAUDE.md")
    assert read(project, "CLAUDE.md").count(BEGIN) == 1
    lock = json.loads(read(project, LOCK))
    assert lock["team_version"] == "0.2.0" and lock["source_tag"] == "v0.2.0"
    assert ".claude/skills/team-review-card/SKILL.md" not in lock["files"]
    assert ".claude/skills/team-review-data/SKILL.md" in lock["files"]
    assert "Team version:    0.1.0 (" in output and ") to 0.2.0 (" in output
    assert "Team's files:    2 replaced, 1 added, 1 removed" in output
    commit(project, "Team: update")
    assert team.deploy("status", project).returncode == 0


def test_update_takes_the_newest_release_and_to_names_another(team, project):
    installed(team, project)
    second_release(team)
    team.release("0.3.0", {"agents/analyst.md": team.read("agents/analyst.md") + "\nLater.\n"})
    ok(team.deploy("update", project, "--to", "v0.2.0"))
    assert json.loads(read(project, LOCK))["team_version"] == "0.2.0"
    commit(project, "Team: update to 0.2.0")
    ok(team.deploy("update", project))
    assert json.loads(read(project, LOCK))["team_version"] == "0.3.0"


def test_update_leaves_the_project_s_own_files_and_does_not_fill_a_new_field_into_the_map(team, project):
    installed(team, project)
    set_map(project, ci_tests="uv run pytest", project_label="p1")
    write(project, "team/board.md", read(project, "team/board.md") + "| S1-T1 a task | 1 | code | Developer | s1/t1 | — | approved | — | 1 | — |\n")
    commit(project, "the project's own work")
    template = json.loads(team.read("templates/project.json"))
    template["review_language"] = "en"
    team.release("0.2.0", {"templates/project.json": json.dumps(template, indent=2) + "\n",
                           "templates/board.md": "# A new board\n"})
    before = snapshot(project)
    output = ok(team.deploy("update", project))
    after = snapshot(project)
    for path in ("team/project.json", "team/board.md", "team/delegations.md", "plan/decision-log.md", "team/lessons/all.md"):
        assert after[path] == before[path], path
    assert "Project map:     fields to add by hand: review_language" in output
    commit(project, "Team: update")
    done = team.deploy("status", project)
    assert "fields to add by hand: review_language" in done.stdout


def test_update_without_a_deployment_is_refused(team, project):
    refused(team.deploy("update", project), "the team is not deployed here")


# ---------------------------------------------------------------------------
# cases 7 and 8


def test_case_7_remove_leaves_nothing_of_the_team_and_everything_of_the_project(team, lived_in):
    untouched = snapshot(lived_in)
    lock = installed(team, lived_in)
    write(lived_in, "team/board.md", read(lived_in, "team/board.md") + "| S1-T1 a task | 1 | code | Developer | s1/t1 | — | approved | — | 1 | — |\n")
    write(lived_in, "team/tasks/S1-T1/brief.md", "a brief\n")
    write(lived_in, ".claude/agents/my-own-agent.md", "---\nname: my-own-agent\ndescription: mine\n---\n")
    commit(lived_in, "work")
    records = {path: value for path, value in snapshot(lived_in).items()
               if path.startswith(("team/", "plan/")) and path != LOCK or path == ".claude/agents/my-own-agent.md"}
    output = ok(team.deploy("remove", lived_in))
    after = snapshot(lived_in)
    for path in lock["files"]:
        assert path not in after, path
    assert LOCK not in after
    assert not (lived_in / ".claude/hooks").exists() and not (lived_in / ".claude/team").exists()
    assert not (lived_in / ".claude/skills").exists() and not (lived_in / ".github").exists()
    assert BEGIN not in read(lived_in, "CLAUDE.md") and "team/" not in read(lived_in, SETTINGS)
    for path, value in records.items():
        assert after[path] == value, path
    for path, value in untouched.items():
        assert after[path] == value, path
    assert "Left in place:" in output


def test_case_8_install_then_remove_gives_the_settings_file_back_as_it_was(team, lived_in):
    installed(team, lived_in)
    ok(team.deploy("remove", lived_in))
    assert read(lived_in, SETTINGS) == SETTINGS_BEFORE
    assert read(lived_in, "CLAUDE.md") == CLAUDE_BEFORE


def test_case_8_where_the_script_made_the_shared_files_it_takes_them_away_again(team, project):
    before = snapshot(project)
    installed(team, project)
    ok(team.deploy("remove", project))
    after = snapshot(project)
    assert SETTINGS not in after and "CLAUDE.md" not in after and not (project / ".claude").exists()
    assert {path: value for path, value in after.items() if not path.startswith(("team/", "plan/"))} == before


def test_case_8_what_the_project_added_to_the_settings_meanwhile_stays(team, project):
    installed(team, project)
    settings = json.loads(read(project, SETTINGS))
    settings["env"] = {"PROJECT": "p1"}
    write(project, SETTINGS, json.dumps(settings, indent=2) + "\n")
    commit(project, "an own setting")
    ok(team.deploy("remove", project))
    assert json.loads(read(project, SETTINGS)) == {"env": {"PROJECT": "p1"}}


def test_remove_is_refused_while_a_file_of_the_team_is_edited_by_hand(team, project):
    installed(team, project)
    write(project, ".claude/team/check.py", "print('mine')\n")
    commit(project, "an edit by hand")
    before = snapshot(project)
    refused(team.deploy("remove", project), "edited by hand", ".claude/team/check.py")
    assert snapshot(project) == before


# ---------------------------------------------------------------------------
# case 9


def test_case_9_a_tag_that_does_not_exist_and_a_commit_without_a_release_tag_are_refused(team, project):
    untagged = team.release("0.2.0", {"agents/developer.md": "changed\n"}, tag=False)
    before = snapshot(project)
    refused(team.deploy("install", project, "--to", "v9.9.9"), "the release tag v9.9.9 does not exist")
    refused(team.deploy("install", project, "--to", untagged), "is not a release tag of the team")
    refused(team.deploy("install", project, "--to", "main"), "is not a release tag of the team")
    assert snapshot(project) == before
    installed(team, project)
    assert json.loads(read(project, LOCK))["team_version"] == "0.1.0", "the newest release, not the newest commit"
    before = snapshot(project)
    refused(team.deploy("update", project, "--to", untagged), "is not a release tag of the team")
    refused(team.deploy("update", project, "--to", "v0.2.0"), "does not exist")
    assert snapshot(project) == before


def test_a_tag_that_is_not_a_release_is_not_deployed(team, project):
    git(team.root, "tag", "v0.1.0-rc1")
    git(team.root, "tag", "experiment")
    refused(team.deploy("install", project, "--to", "v0.1.0-rc1"), "is not a release tag")
    installed(team, project)
    assert json.loads(read(project, LOCK))["source_tag"] == "v0.1.0"


# ---------------------------------------------------------------------------
# case 10


def test_case_10_a_refusal_in_the_middle_of_an_update_changes_no_file(team, project):
    installed(team, project)
    second_release(team)
    write(project, SETTINGS, read(project, SETTINGS).rstrip("\n}") + ",\n")
    commit(project, "the settings, broken")
    before = snapshot(project)
    refused(team.deploy("update", project), ".claude/settings.json is not valid JSON", "Nothing is changed")
    assert snapshot(project) == before, "the team's files were worked out first, and none was written"


def test_case_10_an_unsaved_change_in_a_file_the_script_would_write_stops_everything(team, project):
    installed(team, project)
    second_release(team)
    write(project, "CLAUDE.md", "# A note not yet committed\n\n" + read(project, "CLAUDE.md"))
    before = snapshot(project)
    refused(team.deploy("update", project), "changes that are not committed", "CLAUDE.md")
    assert snapshot(project) == before


def test_install_is_refused_over_a_file_that_was_never_committed(team, project):
    write(project, "CLAUDE.md", "# Not yet committed\n")
    before = snapshot(project)
    refused(team.deploy("install", project), "changes that are not committed", "CLAUDE.md")
    assert snapshot(project) == before


def test_update_right_after_an_install_that_was_never_committed_runs_and_says_so(team, project):
    """D-16 reverses the earlier refusal: all that is rewritten is what the script itself wrote."""
    ok(team.deploy("install", project))
    second_release(team)
    assert "never committed" in ok(team.deploy("update", project))
    assert "no difference" in ok(team.deploy("status", project))
    assert json.loads(read(project, "team/deploy-lock.json"))["team_version"] == "0.2.0"


def test_update_after_an_uncommitted_install_still_refuses_a_file_of_the_team_edited_by_hand(team, project):
    ok(team.deploy("install", project))
    second_release(team)
    write(project, ".claude/agents/developer.md", "edited\n")
    before = snapshot(project)
    refused(team.deploy("update", project), "edited by hand", ".claude/agents/developer.md")
    assert snapshot(project) == before


# ---------------------------------------------------------------------------
# case 11


def owners(project):
    return read(project, ".github/CODEOWNERS")


def test_case_11_the_code_owners_follow_the_identity_mode_and_the_reserved_paths(team, project):
    installed(team, project)
    assert not (project / ".github/CODEOWNERS").exists()
    set_map(project, github_identity="machine", author_account="the-author", machine_account="the-machine")
    commit(project, "Team: machine mode")
    done = team.deploy("status", project)
    assert done.returncode == 2 and "holds no block of the team, and the mode is `machine`: run `update`" in done.stdout
    ok(team.deploy("update", project))
    text = owners(project)
    reserved = json.loads(read(project, "team/project.json"))["reserved"]
    assert text.startswith("# engineering-experiment-team: begin") and text.endswith("# engineering-experiment-team: end\n")
    entries = [line for line in text.splitlines() if not line.startswith("#")]
    assert entries == ["/.claude/ @the-author", "/.github/ @the-author", "/CLAUDE.md @the-author",
                       "/team/project.json @the-author", "/team/models.json @the-author", "/plan/research-plan.md @the-author", "/data/ @the-author"]
    assert len(entries) == sum(len(patterns) for patterns in reserved.values())
    commit(project, "Team: the code owners")
    assert team.deploy("status", project).returncode == 0


def test_case_11_a_change_of_the_reserved_paths_is_reported_and_then_written(team, project):
    installed(team, project)
    set_map(project, github_identity="machine", author_account="the-author")
    commit(project, "Team: machine mode")
    ok(team.deploy("update", project))
    data = json.loads(read(project, "team/project.json"))
    data["reserved"]["R6"] = ["paper/**"]
    write(project, "team/project.json", json.dumps(data, indent=2) + "\n")
    commit(project, "the paper is reserved")
    done = team.deploy("status", project)
    assert done.returncode == 2 and "no longer matches `reserved`: run `update`" in done.stdout
    ok(team.deploy("update", project))
    assert "/paper/ @the-author" in owners(project)


def test_case_11_the_project_s_own_code_owners_stay_and_single_mode_takes_the_block_out(team, tmp_path):
    project = new_project(tmp_path, files={".github/CODEOWNERS": "/docs/ @a-writer\n"})
    installed(team, project)
    assert owners(project) == "/docs/ @a-writer\n"
    set_map(project, github_identity="machine", author_account="the-author")
    commit(project, "Team: machine mode")
    ok(team.deploy("update", project))
    assert owners(project).startswith("/docs/ @a-writer\n") and "/.claude/ @the-author" in owners(project)
    set_map(project, github_identity="single")
    commit(project, "Team: single mode")
    assert "the mode is `single`: run `update`" in team.deploy("status", project).stdout
    ok(team.deploy("update", project))
    assert owners(project) == "/docs/ @a-writer\n"


def test_machine_mode_without_the_author_s_account_is_refused(team, project):
    installed(team, project)
    set_map(project, github_identity="machine", author_account="TODO")
    commit(project, "Team: machine mode")
    refused(team.deploy("update", project), "names no `author_account`")


# ---------------------------------------------------------------------------
# case 12


def test_case_12_the_files_of_the_tag_are_deployed_whatever_the_working_folder_holds(team, project):
    released = team.read("agents/developer.md")
    team.write("agents/developer.md", "half an edit, not committed\n")
    team.write("agents/intern.md", "a file that is in no release\n")
    (team.root / "hooks/lessons.py").unlink()
    installed(team, project)
    assert read(project, ".claude/agents/developer.md") == released
    assert not (project / ".claude/agents/intern.md").exists()
    assert (project / ".claude/hooks/team/lessons.py").exists()
    git(team.root, "checkout", "-q", "--", ".")
    (team.root / "agents/intern.md").unlink()
    second_release(team)
    team.write("agents/developer.md", "another half edit\n")
    ok(team.deploy("update", project))
    assert read(project, ".claude/agents/developer.md") == released + "\nA new line.\n"


# ---------------------------------------------------------------------------
# case 13

NOTE = "# From 0.x to 1.0.0\n\nRename the field `Marks` to `Marked` in the decision log.\n"


def test_case_13_a_major_version_is_crossed_only_with_migrate_after_its_note_was_shown(team, project):
    installed(team, project)
    team.release("1.0.0", {"migrations/0.1.0-to-1.0.0.md": NOTE,
                           "agents/developer.md": team.read("agents/developer.md") + "\nVersion one.\n"})
    before = snapshot(project)
    said = refused(team.deploy("update", project), "crosses a major version", "then run the update with --migrate")
    assert "Rename the field `Marks` to `Marked` in the decision log." in said, "the migration note is shown"
    assert snapshot(project) == before
    output = ok(team.deploy("update", project, "--migrate"))
    assert "Rename the field `Marks` to `Marked`" in output
    assert json.loads(read(project, LOCK))["team_version"] == "1.0.0"
    commit(project, "Team: update to 1.0.0")
    assert team.deploy("status", project).returncode == 0


def test_an_update_inside_a_major_version_needs_no_migrate(team, project):
    installed(team, project)
    second_release(team)
    ok(team.deploy("update", project))


def test_migrate_goes_only_with_update(team, project):
    done = team.deploy("install", project, "--migrate")
    assert done.returncode == 1 and "--migrate goes with update" in done.stderr


# ---------------------------------------------------------------------------
# case 14


def test_case_14_install_is_refused_where_the_project_turned_auto_memory_on(team, tmp_path):
    project = new_project(tmp_path, files={SETTINGS: json.dumps({"autoMemoryEnabled": True}, indent=2) + "\n"})
    before = snapshot(project)
    refused(team.deploy("install", project), "already sets `autoMemoryEnabled` to true", "the team needs false",
            "Nothing is changed")
    assert snapshot(project) == before


def test_settings_that_are_not_valid_json_stop_the_install(team, tmp_path):
    project = new_project(tmp_path, files={SETTINGS: "{ not json"})
    before = snapshot(project)
    refused(team.deploy("install", project), "is not valid JSON")
    assert snapshot(project) == before


# ---------------------------------------------------------------------------
# cases 15 to 19: the sandbox and the deny rules, written from the project map


def sandbox_of(project):
    return json.loads(read(project, SETTINGS)).get("sandbox")


def rules_of(project):
    return json.loads(read(project, SETTINGS)).get("permissions", {}).get("deny", [])


NINE = ["git merge *", "git pull *", "git switch *", "git checkout *", "git restore *", "git reset *",
        "git push", "git push *", "git branch *", "git worktree *"]


def test_case_15_install_writes_the_sandbox_whose_boundary_is_the_role_s_own_worktree(team, project):
    """docs/protection.md, Sections 4 and 5, as tried in sessions of the command line and of the desktop app."""
    lock = installed(team, project)
    box = sandbox_of(project)
    assert box["enabled"] is True
    assert box["allowUnsandboxedCommands"] is False, "a refused command is not run again outside the sandbox"
    assert box["autoAllowBashIfSandboxed"] is False, "the sandbox does not widen what runs without a question"
    assert box["excludedCommands"] == NINE, "nine git commands run outside, and nothing else in a fresh map"
    names = [".claude/team", ".github/workflows/team-ci-default.yml", ".github/workflows/team-ci.yml",
             "team/deploy-lock.json", "team/project.json"]
    others = project.resolve().as_posix() + "/.claude/worktrees/*/"
    records = [(project.resolve() / ".git" / name).as_posix() for name in ("team-roles", "team-author")]
    assert box["filesystem"]["denyWrite"] == ["./" + name for name in names] + [others + name for name in names] + records, \
        ("only what the sandbox does not close by itself: role files, skills, hooks and the settings it closes always; "
         "and the same in every other worktree, where a worker of the session may work")
    closed = [entry for entry in box["filesystem"]["denyWrite"] if entry.startswith("./")]
    assert "denyRead" not in box["filesystem"], "nothing is sealed in a fresh map"
    assert [Path(path) for path in box["filesystem"]["allowWrite"]] == [project.resolve() / "runs"], \
        "the run folder of the main folder, where the Experimenter keeps raw outputs"
    assert box["network"] == {"allowedDomains": ["*"]}
    assert box["enableWeakerNetworkIsolation"] is True
    rules = rules_of(project)
    assert "Edit(./team/project.json)" in rules and "Edit(./.claude/hooks/team/**)" in rules
    assert "Edit(./.claude/agents/developer.md)" in rules and "Edit(./.claude/settings.json)" in rules, \
        "Claude's file tools run outside the sandbox, so the deny rules still name every file of the team"
    assert not [rule for rule in rules if rule.startswith("Read(")]
    for path in lock["files"]:
        assert any(path == entry[2:] or path.startswith(entry[2:] + "/") for entry in closed) or \
            path.startswith((".claude/agents/", ".claude/skills/", ".claude/hooks/")), path
    assert lock["settings_entries"]["settings"]["sandbox"] == box and lock["settings_entries"]["deny"] == rules


def test_case_15_the_nine_commands_are_those_the_command_guard_reads():
    sys.path.insert(0, str(spec.ROOT / "tools"))
    import deploy
    import teamlib
    assert list(deploy.GIT_OUTSIDE) == NINE
    assert list(deploy.RECORD_FOLDERS) == list(teamlib.RECORD_FOLDERS)
    assert sorted({pattern.split()[1] for pattern in NINE}) == sorted(teamlib.GIT_OUTSIDE)


def with_sealed(team, tmp_path, sealed, **sandbox):
    data = json.loads(team.read("templates/project.json"))
    data["sealed"] = sealed
    data["sandbox"].update(sandbox)
    return new_project(tmp_path, files={"team/project.json": json.dumps(data, indent=2) + "\n"})


def everywhere(project, path, rule=False):
    """Where a sealed path is closed: the session's worktree, the main folder, the other worktrees."""
    main = ("/" if rule else "") + project.resolve().as_posix()
    return ["./" + path, main + "/" + path, main + "/.claude/worktrees/*/" + path]


def test_case_16_the_sealed_paths_of_the_map_are_closed_to_reading(team, tmp_path):
    project = with_sealed(team, tmp_path, ["data/test/**", "data/heldout.csv", "results/final/*/raw/**"])
    installed(team, project)
    assert sandbox_of(project)["filesystem"]["denyRead"] == \
        everywhere(project, "data/test") + everywhere(project, "data/heldout.csv") + everywhere(project, "results/final")
    rules = rules_of(project)
    assert rules[:9] == ["Read(%s)" % place for pattern in ("data/test/**", "data/heldout.csv", "results/final/*/raw/**")
                         for place in everywhere(project, pattern, rule=True)]


def test_case_16_a_sealed_path_is_closed_in_the_main_folder_also_when_update_runs_on_a_worktree(team, tmp_path):
    """`./` means the session's own worktree, and a file that git ignores lies in the main folder (issue 39)."""
    project = with_sealed(team, tmp_path, ["data/test/**"])
    installed(team, project)
    other = tmp_path / "other"
    git(project, "worktree", "add", "-q", str(other), "-b", "other")
    set_map(other, sealed=["data/held/**"])
    commit(other, "another sealed path")
    ok(team.deploy("update", other))
    assert sandbox_of(other)["filesystem"]["denyRead"] == everywhere(project, "data/held"), \
        "the main folder is the project's, and not the worktree that the script was run on"


def test_case_16_a_sealed_pattern_that_names_no_folder_is_refused(team, tmp_path):
    project = with_sealed(team, tmp_path, ["**/heldout/**"])
    before = snapshot(project)
    refused(team.deploy("install", project), "begins with a wildcard", "Nothing is changed")
    assert snapshot(project) == before


def test_case_16_what_the_map_lists_for_the_project_s_tools_is_let_through(team, tmp_path):
    project = with_sealed(team, tmp_path, [], write=["~/.cache/uv"], domains=["github.com", "pypi.org"],
                          outside=["rsync *"], retry=True, weaker_network_for_gh=False)
    installed(team, project)
    box = sandbox_of(project)
    assert box["filesystem"]["allowWrite"][0] == "~/.cache/uv" and len(box["filesystem"]["allowWrite"]) == 2
    assert box["network"] == {"allowedDomains": ["github.com", "pypi.org"]}
    assert box["excludedCommands"] == NINE + ["rsync *"]
    assert box["allowUnsandboxedCommands"] is True
    assert "enableWeakerNetworkIsolation" not in box


def test_case_16_a_sealed_folder_outside_the_project_is_closed_by_its_full_path(team, tmp_path):
    project = with_sealed(team, tmp_path, ["~/heldout/p1/**", "/Volumes/vault/p1"])
    installed(team, project)
    assert sandbox_of(project)["filesystem"]["denyRead"] == ["~/heldout/p1", "/Volumes/vault/p1"]
    assert rules_of(project)[:2] == ["Read(~/heldout/p1/**)", "Read(//Volumes/vault/p1)"], \
        "a permission rule names a full path with //, the sandbox with /"


@pytest.mark.parametrize("pattern", ["~/**", "/**", "~"])
def test_case_16_a_sealed_pattern_as_wide_as_the_home_folder_or_the_computer_is_refused(team, tmp_path, pattern):
    project = with_sealed(team, tmp_path, [pattern])
    refused(team.deploy("install", project), "begins with a wildcard, or names a folder as wide as", "Nothing is changed")


def test_case_17_status_names_a_sealed_path_that_git_does_not_ignore(team, tmp_path):
    project = with_sealed(team, tmp_path, ["data/test/**"])
    installed(team, project)
    said = "note: the sealed path data/test/** is not ignored by git"
    assert said in team.deploy("status", project).stdout
    write(project, ".gitignore", read(project, ".gitignore") + "data/test/\n")
    commit(project, "the test data is ignored")
    assert said not in team.deploy("status", project).stdout


def test_case_17_status_names_a_main_folder_that_is_not_the_worktree_s_or_the_default_branch_s(team, project):
    """Issue 38: a session whose worktree the app makes takes its settings from the main folder."""
    installed(team, project)
    said = "note: the main folder %s holds the team " % project.resolve()
    assert said not in team.deploy("status", project).stdout
    pmap = json.loads(read(project, "team/project.json"))
    git(project, "update-ref", "refs/remotes/%s/%s" % (pmap["remote"], pmap["default_branch"]), "HEAD")
    assert said not in team.deploy("status", project).stdout
    other = project.parent / "other"
    git(project, "worktree", "add", "-q", str(other), "-b", "other")
    lock = json.loads(read(other, LOCK))
    lock["team_version"] = "9.9.9"
    write(other, LOCK, json.dumps(lock))
    done = team.deploy("status", other)
    assert said in done.stdout and "differs from this worktree (team 9.9.9)" in done.stdout
    commit(other, "a newer team")
    git(project, "update-ref", "refs/remotes/%s/%s" % (pmap["remote"], pmap["default_branch"]), "other")
    done = team.deploy("status", project)
    assert "as last fetched (team 9.9.9)" in done.stdout and done.returncode == 0, "a note, and not a difference"


def test_case_17_a_change_of_what_is_sealed_is_reported_and_then_written(team, project):
    installed(team, project)
    set_map(project, sealed=["data/test/**"], ci_tests="make test", project_label="p1", author_account="a", team_repository="a/t")
    commit(project, "the test data is sealed")
    done = team.deploy("status", project)
    assert done.returncode == 2
    assert "the sandbox settings no longer match `sandbox` and `sealed` in team/project.json: run `update`" in done.stdout
    ok(team.deploy("update", project))
    assert sandbox_of(project)["filesystem"]["denyRead"] == everywhere(project, "data/test")
    assert "Read(./data/test/**)" in rules_of(project)
    commit(project, "Team: the sandbox follows the map")
    assert team.deploy("status", project).returncode == 0


def test_case_17_status_names_a_sandbox_that_was_changed_in_the_settings(team, project):
    installed(team, project)
    settings = json.loads(read(project, SETTINGS))
    settings["sandbox"]["allowUnsandboxedCommands"] = True
    settings["permissions"]["deny"].remove("Edit(./team/project.json)")
    write(project, SETTINGS, json.dumps(settings, indent=2) + "\n")
    done = team.deploy("status", project)
    assert done.returncode == 2
    assert "no longer holds the setting sandbox" in done.stdout
    assert "no longer holds the deny rule Edit(./team/project.json)" in done.stdout


def test_case_18_the_switch_in_the_map_turns_the_sandbox_off_and_on(team, project):
    installed(team, project)
    data = json.loads(read(project, "team/project.json"))
    data["sandbox"]["mode"] = "off"
    write(project, "team/project.json", json.dumps(data, indent=2) + "\n")
    commit(project, "the sandbox, off")
    assert team.deploy("status", project).returncode == 2
    ok(team.deploy("update", project))
    settings = json.loads(read(project, SETTINGS))
    assert "sandbox" not in settings and "permissions" not in settings
    assert settings["autoMemoryEnabled"] is False and len(settings["hooks"]["PreToolUse"]) == 7, "the hooks stay"
    commit(project, "Team: without the sandbox")
    assert team.deploy("status", project).returncode == 0
    data["sandbox"]["mode"] = "on"
    write(project, "team/project.json", json.dumps(data, indent=2) + "\n")
    commit(project, "the sandbox, on")
    ok(team.deploy("update", project))
    assert sandbox_of(project)["enabled"] is True


def test_case_18_a_map_without_the_field_gets_no_sandbox_and_the_field_is_reported(team, tmp_path):
    data = json.loads(team.read("templates/project.json"))
    del data["sandbox"]
    project = new_project(tmp_path, files={"team/project.json": json.dumps(data, indent=2) + "\n"})
    output = ok(team.deploy("install", project))
    assert sandbox_of(project) is None and rules_of(project) == []
    assert "fields to add by hand: sandbox" in output


def test_case_18_a_map_of_the_first_design_keeps_its_values_and_is_told_the_new_fields(team, tmp_path):
    """The fixture experiment's map, as 0.1.x drafted it: GitHub's hosts only, a full path to write, no `outside`."""
    data = json.loads(team.read("templates/project.json"))
    data["sandbox"] = {"mode": "on", "write": ["/opt/cache"], "domains": ["github.com", "api.github.com"],
                       "weaker_network_for_gh": True}
    project = new_project(tmp_path, files={"team/project.json": json.dumps(data, indent=2) + "\n"})
    installed(team, project)
    box = sandbox_of(project)
    assert box["network"] == {"allowedDomains": ["github.com", "api.github.com"]}
    assert box["filesystem"]["allowWrite"][0] == "/opt/cache" and box["excludedCommands"] == NINE
    assert box["allowUnsandboxedCommands"] is False
    assert "fields to add by hand: sandbox.outside, sandbox.retry" in team.deploy("status", project).stdout


def test_case_19_a_sandbox_setting_of_the_project_s_own_stops_the_install(team, tmp_path):
    project = new_project(tmp_path, files={SETTINGS: json.dumps({"sandbox": {"enabled": False}}, indent=2) + "\n"})
    before = snapshot(project)
    refused(team.deploy("install", project), "already holds a `sandbox` setting that is not the team's",
            "set `sandbox.mode` to `off`", "Nothing is changed")
    assert snapshot(project) == before


def test_case_19_the_project_s_own_deny_rules_stay_beside_the_team_s_and_after_it(team, lived_in):
    installed(team, lived_in)
    rules = rules_of(lived_in)
    assert rules[0] == "Read(./secrets/**)" and "Edit(./team/project.json)" in rules
    ok(team.deploy("remove", lived_in))
    assert read(lived_in, SETTINGS) == SETTINGS_BEFORE


# ---------------------------------------------------------------------------
# plan


def test_plan_lists_every_path_with_its_action_and_writes_nothing(team, lived_in):
    before = snapshot(lived_in)
    done = team.deploy("plan", lived_in)
    assert done.returncode == 0 and snapshot(lived_in) == before
    lines = {path: action for action, path in re.findall(r"^  (\w+) +(\S+)", done.stdout, re.M)}
    assert lines[".claude/agents/developer.md"] == "create"
    assert lines[SETTINGS] == "merge" and lines["CLAUDE.md"] == "merge"
    assert lines[".github/CODEOWNERS"] == "skip"
    assert lines["team/project.json"] == "create" and lines[LOCK] == "create"
    assert set(lines.values()) <= {"create", "replace", "merge", "keep", "skip", "delete"}
    assert re.search(r"^\d+ paths: \d+ create, 2 merge, 1 skip$", done.stdout, re.M)


def test_plan_shows_what_an_update_would_do(team, project):
    installed(team, project)
    second_release(team)
    before = snapshot(project)
    done = team.deploy("plan", project)
    assert done.returncode == 0 and snapshot(project) == before
    lines = {path: action for action, path in re.findall(r"^  (\w+) +(\S+)", done.stdout, re.M)}
    assert lines[".claude/agents/developer.md"] == "replace"
    assert lines[".claude/agents/analyst.md"] == "keep"
    assert lines[".claude/skills/team-review-card/SKILL.md"] == "delete"
    assert lines[".claude/skills/team-review-data/SKILL.md"] == "create"
    assert lines["CLAUDE.md"] == "merge"


def test_plan_keeps_what_the_project_already_has_and_replaces_a_file_that_takes_a_team_s_name(team, tmp_path):
    project = new_project(tmp_path, files={"plan/research-plan.md": "# My plan\n", ".claude/agents/reviewer.md": "my own reviewer\n"})
    done = team.deploy("plan", project)
    lines = {path: action for action, path in re.findall(r"^  (\w+) +(\S+)", done.stdout, re.M)}
    assert lines["plan/research-plan.md"] == "keep"
    assert lines[".claude/agents/reviewer.md"] == "replace"
    assert "the project's own file of this name is replaced" in done.stdout
    installed(team, project)
    assert read(project, "plan/research-plan.md") == "# My plan\n"


def test_plan_never_refuses_it_says_what_would_be_refused(team, tmp_path):
    project = new_project(tmp_path, files={SETTINGS: json.dumps({"autoMemoryEnabled": True}) + "\n"})
    done = team.deploy("plan", project)
    assert done.returncode == 0
    assert "It would be refused:" in done.stdout and "autoMemoryEnabled" in done.stdout


# ---------------------------------------------------------------------------
# the draft of the project map


def test_the_draft_fills_in_what_it_finds_and_writes_todo_where_it_cannot_tell(team, tmp_path):
    project = new_project(tmp_path, files={"plan/path-log.md": "# Path log\n", "plan/experiment-log.md": "# Log\n",
                                           "plan/validation-plan.md": "# A plan\n", "plan/compute-plan.md": "# Another\n"})
    git(project, "remote", "add", "origin", "git@github.com:the-author/a-study.git")
    git(team.root, "remote", "add", "origin", "https://github.com/the-author/the-team.git")
    output = ok(team.deploy("install", project))
    data = json.loads(read(project, "team/project.json"))
    assert data["paths"]["decision_log"] == "plan/path-log.md" and data["decision_log_form"] == "own"
    assert data["paths"]["experiment_log"] == "plan/experiment-log.md"
    assert "plan/path-log.md" in data["writes"]["coordinator"] and "plan/decision-log.md" not in data["writes"]["coordinator"]
    assert data["paths"]["plan"] == "TODO", "two files could be the plan, so the author says which"
    assert data["author_account"] == "the-author" and data["team_repository"] == "the-author/the-team"
    assert data["ci_tests"] == "TODO" and data["project_label"] == "TODO"
    assert not (project / "plan/research-plan.md").exists() and not (project / "plan/decision-log.md").exists()
    assert read(project, "plan/path-log.md") == "# Path log\n"
    assert "fields to fill: paths.plan, ci_tests, project_label" in output
    assert "paths.plan: TODO, one of plan/compute-plan.md, plan/validation-plan.md" in output


def test_the_draft_is_the_template_of_the_release_where_the_project_has_nothing(team, project):
    installed(team, project)
    data = json.loads(read(project, "team/project.json"))
    template = json.loads(team.read("templates/project.json"))
    assert data == template, "no remote and no record yet: nothing to fill in"


def test_an_existing_project_map_is_never_changed(team, tmp_path):
    mine = json.loads(team.read("templates/project.json"))
    mine["paths"]["plan"] = "docs/the-plan.md"
    mine["ci_tests"] = "make test"
    text = json.dumps(mine, indent=4) + "\n"
    project = new_project(tmp_path, files={"team/project.json": text, "docs/the-plan.md": "# The plan\n"})
    installed(team, project)
    assert read(project, "team/project.json") == text
    assert not (project / "plan/research-plan.md").exists(), "the plan is where the map says"


def test_status_reports_a_record_that_the_map_names_and_that_is_not_there(team, project):
    installed(team, project)
    set_map(project, ci_tests="make test", project_label="p1", author_account="a", team_repository="a/team")
    (project / "team/board.md").unlink()
    commit(project, "the board, lost")
    done = team.deploy("status", project)
    assert "records that do not exist: team/board.md (paths.board)" in done.stdout
    assert done.returncode == 0 and "status:          no difference; the project map has gaps" in done.stdout


def test_status_with_a_complete_map(team, project):
    installed(team, project)
    set_map(project, ci_tests="make test", project_label="p1", author_account="a", team_repository="a/team")
    commit(project, "the map, completed")
    done = team.deploy("status", project)
    assert done.returncode == 0
    assert "Project map:     complete" in done.stdout and done.stdout.rstrip().endswith("status:          no difference")


def test_status_says_when_scratch_is_not_ignored(team, tmp_path):
    project = new_project(tmp_path, files={".gitignore": "*.pyc\n"})
    installed(team, project)
    assert "`.scratch/` is not ignored by git here" in team.deploy("status", project).stdout


def test_status_says_when_the_folder_of_workers_worktrees_is_not_ignored(team, tmp_path, project):
    installed(team, project)
    assert "is not ignored by git here" not in team.deploy("status", project).stdout
    bare = new_project(tmp_path, name="bare", files={".gitignore": ".scratch/\n"})
    installed(team, bare)
    done = team.deploy("status", bare)
    assert "note: `.claude/worktrees/` is not ignored by git here" in done.stdout and "`.scratch/`" not in done.stdout
    assert done.returncode == team.deploy("status", project).returncode


# ---------------------------------------------------------------------------
# what the script needs, and what it never does


def test_the_project_must_be_the_top_folder_of_a_git_repository(team, tmp_path, project):
    plain = tmp_path / "plain"
    plain.mkdir()
    refused(team.deploy("install", plain), "is not a git repository")
    (project / "sub").mkdir()
    refused(team.deploy("install", project / "sub"), "must name the top folder of the repository")
    refused(team.deploy("install", tmp_path / "nowhere"), "is not a folder")


def test_a_team_repository_without_a_release_deploys_nothing(tmp_path, project):
    team = Team(tmp_path)
    git(team.root, "tag", "-d", "v0.1.0")
    refused(team.deploy("install", project), "has no release tag yet")


def test_the_script_uses_only_the_standard_library_and_no_network():
    source = (spec.ROOT / "tools" / "deploy.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.add(node.module.split(".")[0])
    assert imported <= {"__future__", "sys", "argparse", "datetime", "fnmatch", "hashlib", "json", "os", "re",
                        "shlex", "subprocess", "pathlib"}
    for word in ("urllib", "http", "socket", "requests", "commit", "push", "fetch", "pull", "clone"):
        calls = re.findall(r"git\([^)]*\"%s\"" % word, source)
        assert not calls, "the script never runs git %s" % word
    assert "urllib" not in source and "socket" not in source


def test_the_script_checks_the_python_it_runs_on_before_anything_else():
    source = (spec.ROOT / "tools" / "deploy.py").read_text(encoding="utf-8")
    ast.parse(source, feature_version=(3, 8))
    assert source.index("sys.version_info < (3, 12)") < source.index("import argparse")


def test_the_commands_are_those_of_the_design():
    rows = spec.table(spec.section(spec.document("deployment.md"), "7. The script"), "Command")
    done = subprocess.run([sys.executable, str(spec.ROOT / "tools" / "deploy.py"), "--help"], capture_output=True, text=True)
    for command, _, _ in rows:
        assert command.strip("`") in done.stdout
    assert "--project" in done.stdout and "--to" in done.stdout and "--migrate" in done.stdout
