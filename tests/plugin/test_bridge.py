"""A project that holds the team's files, over to the plugin: `deploy.py bridge` (docs/plugin.md, Section 7).

The project is one that `deploy.py install` of an earlier release wrote. The bridge runs from an installed release, as the author
runs it, on a branch of the project; its pull request is then merged, and the sessions that follow load the plugin.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import fixtures
from _plugin import ROOT, Loaded

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "deploy"))
from _installed import Installed  # noqa: E402
from _team import Team, git, new_repository  # noqa: E402
from github import GREEN, FakeGitHub  # noqa: E402

import installed  # noqa: E402
import teamlib  # noqa: E402

BEFORE, NOW, LATER = "0.26.0", "0.27.0", "0.28.0"
STAYS = [".claude/team/authorlib.py", ".claude/team/check.py", ".claude/team/teamlib.py", ".github/workflows/team-ci-check.yml",
         ".github/workflows/team-ci-default.yml", ".github/workflows/team-ci.yml"]
OWN_SETTINGS = {"permissions": {"allow": ["Bash(ls:*)"], "deny": ["Read(./private/**)"]},
                "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo mine"}]}]}, "env": {"MINE": "1"}}
MACHINE = {"github_identity": "machine", "machine_account": "bot"}


class Crossing(Loaded, Installed):
    """A project with the team's files, whose sessions load the plugin once it is over the bridge."""

    def __init__(self, base, team, **fields):
        Installed.__init__(self, base, team, **fields)
        self.plugin = installed.version_folder(NOW)

    def bridge(self, *args, cwd=None, release=NOW):
        folder = installed.version_folder(release)
        return subprocess.run([sys.executable, str(folder / "tools/deploy.py"), "bridge", "--project", str(cwd or self.over), *args],
                              capture_output=True, text=True, env=fixtures.clean_environment())

    def deploy(self, command, *args, cwd=None, release=NOW):
        folder = installed.version_folder(release)
        return subprocess.run([sys.executable, str(folder / "tools/deploy.py"), command, "--project", str(cwd or self.root), *args],
                              capture_output=True, text=True, env=fixtures.clean_environment())

    def cross(self):
        """The whole way: the bridge on its branch, its pull request merged, the main folder brought up to date, and the switch."""
        done = self.bridge()
        assert done.returncode == 0, done.stdout + done.stderr
        self.commit("Team: over to the plugin", cwd=self.over)
        self.squash("team/bridge", "Team: over to the plugin (#5)")
        done = self.deploy("switch", "--to", "v" + NOW)
        assert done.returncode == 0, done.stdout + done.stderr
        return done.stdout


def releases(team, *versions):
    for name in ("author", "status", "bin"):
        shutil.copytree(ROOT / name, team.root / name, ignore=shutil.ignore_patterns("__pycache__", "node_modules", "dist"))
    named = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
    for version in versions:
        team.release(version, {".claude-plugin/plugin.json": json.dumps(dict(named, version=version))})


@pytest.fixture
def team(tmp_path, monkeypatch):
    team = Team(tmp_path / "source")
    releases(team, BEFORE)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("TEAM_INSTALLED", str(tmp_path / "share" / "team"))
    monkeypatch.setenv("TEAM_SOURCE", str(team.root))
    monkeypatch.setattr(installed, "page", lambda *_: None)
    yield team
    for folder in (tmp_path / "share" / "team" / "versions").glob("*"):
        installed.let_write(installed.folders_of(folder), True)  # else pytest cannot take its own temporary folder away


def released(team):
    """The releases that came after the one that the project holds."""
    named = json.loads(team.read(".claude-plugin/plugin.json"))
    for version in (NOW, LATER):
        team.release(version, {".claude-plugin/plugin.json": json.dumps(dict(named, version=version)),
                               "ci/team-ci.yml": team.read("ci/team-ci.yml") + "# of %s\n" % version})
        installed.install("owner/team", "v" + version)


def built(tmp_path, team, own=None, **fields):
    project = Crossing(tmp_path / "p", team, own=dict({"CLAUDE.md": "# Mine\n\nMy words.\n", ".claude/settings.json": json.dumps(OWN_SETTINGS, indent=2) + "\n"},
                                                    **(own or {})), complete=False, commit=False)
    project.set_map(author_account="author", ci_tests="python -m pytest tests", team_repository="owner/team", project_label="p1",
                    sealed=["data/test/**"], **fields)
    done = team.deploy("update", project.root, "--to", "v" + BEFORE)
    assert done.returncode == 0, done.stdout + done.stderr
    project.commit("the team")
    project.git("push", "-q", "origin", "main")
    released(team)
    project.over = project.worktree("over", "team/bridge")
    return project


@pytest.fixture
def project(tmp_path, team):
    return built(tmp_path, team)


def settings(project, cwd=None):
    return json.loads(project.read(".claude/settings.json", cwd=cwd or project.over))


# --- what the bridge writes ---

def test_of_the_team_s_files_only_what_github_runs_stays(project):
    records = {path: project.read(path) for path in project.git("ls-files", "team", "plan").split("\n") if path != "team/deploy-lock.json"}
    done = project.bridge()
    assert done.returncode == 0, done.stdout + done.stderr
    here = [path for path in project.git("ls-files", "-co", "--exclude-standard", cwd=project.over).split("\n") if (project.over / path).is_file()]
    assert sorted(path for path in here if teamlib.is_deployed(path)) == STAYS
    lock = json.loads(project.read("team/deploy-lock.json", cwd=project.over))
    assert lock["bridge"] is True and lock["team_version"] == NOW and lock["source_tag"] == "v" + NOW and sorted(lock["files"]) == STAYS
    assert lock["source_commit"] == git(project.team.root, "rev-parse", "v" + NOW) and not any(lock["settings_entries"].values())
    assert project.read(".github/workflows/team-ci.yml", cwd=project.over).endswith("# of %s\n" % NOW), "the checks are this release's"
    assert {path: project.read(path, cwd=project.over) for path in records} == records, "the records and the map are the project's"
    assert "close every session of Claude Code" in done.stdout and "switch --project %s --to v%s" % (project.root, NOW) in done.stdout


def test_the_settings_keep_what_is_the_project_s_and_the_deny_rules_become_it(project):
    before = settings(project)
    rules = [rule for rule in before["permissions"]["deny"] if "data/test" in rule]
    assert len(rules) == 3 and "PreToolUse" in before["hooks"]
    assert project.bridge().returncode == 0
    assert settings(project) == dict(OWN_SETTINGS, permissions=dict(OWN_SETTINGS["permissions"], deny=["Read(./private/**)"] + rules))
    assert list(settings(project)) == list(OWN_SETTINGS), "in the order it had"
    assert project.read("CLAUDE.md", cwd=project.over) == "# Mine\n\nMy words.\n"


def test_what_the_script_had_made_alone_goes_with_the_team(tmp_path, team):
    project = Crossing(tmp_path / "p", team)
    released(team)
    project.over = project.worktree("over", "team/bridge")
    assert project.bridge().returncode == 0
    for name in ("CLAUDE.md", ".claude/settings.json", ".claude/agents", ".claude/skills", ".claude/hooks"):
        assert not (project.over / name).exists(), name


def test_a_sealed_path_that_the_settings_do_not_close_yet_is_closed(project):
    project.set_map(cwd=project.over, sealed=["data/test/**", "data/held/**"])
    project.commit("the map", cwd=project.over)
    assert project.bridge().returncode == 0
    assert "Read(./data/held/**)" in settings(project)["permissions"]["deny"] and "Read(./data/test/**)" in settings(project)["permissions"]["deny"]


def test_a_second_time_it_changes_nothing_and_a_later_release_renews_the_checks(project):
    assert project.bridge().returncode == 0
    project.commit("over", cwd=project.over)
    assert project.bridge().returncode == 0 and project.git("status", "--porcelain", cwd=project.over) == ""
    done = project.bridge(release=LATER)
    assert done.returncode == 0, done.stderr
    assert sorted(line[3:] for line in project.git("status", "--porcelain", cwd=project.over).split("\n")) == \
        [".github/workflows/team-ci.yml", "team/deploy-lock.json"]
    done = project.bridge(release=NOW)
    assert done.returncode == 2 and "holds the release %s" % LATER in done.stderr


def test_shown_it_writes_nothing(project):
    done = project.bridge("--show")
    assert done.returncode == 0 and "delete   .claude/hooks/team/command_guard.py" in done.stdout and "the plugin has it" in done.stdout
    assert project.git("status", "--porcelain", cwd=project.over) == ""
    assert project.deploy("status", "--show").returncode == 1


def test_code_owners_hold_the_team_s_own_account_and_say_nothing_with_one_account(tmp_path, team):
    project = built(tmp_path, team, **MACHINE)
    owners = project.read(".github/CODEOWNERS", cwd=project.over)
    assert project.bridge().returncode == 0
    assert project.read(".github/CODEOWNERS", cwd=project.over) == owners and "@author" in owners
    assert project.deploy("status", cwd=project.over).returncode == 0
    project.set_map(cwd=project.over, github_identity="single")
    assert "does not match" not in project.deploy("status", cwd=project.over).stdout
    project.commit("over", cwd=project.over)
    assert project.bridge().returncode == 0 and not (project.over / ".github/CODEOWNERS").exists()


def test_the_project_s_own_files_that_name_what_leaves_are_said(tmp_path, team):
    project = built(tmp_path, team, own={"scripts/nightly.sh": "python3 .claude/team/role.py show\n", "docs/how.md": "see .claude/team/check.py\n"})
    done = project.bridge()
    assert done.returncode == 0 and "name a file that leaves: scripts/nightly.sh\n" in done.stdout


# --- what stands against it ---

def hand_edit(project):
    project.write(".claude/hooks/team/write_guard.py", "# mine\n", cwd=project.over)
    return "were edited by hand"


def an_entry_of_its_own(project):
    found = settings(project)
    found["hooks"]["Stop"].append({"hooks": [{"type": "command", "command": "python3 .claude/hooks/team/mode_line.py"}]})
    project.write(".claude/settings.json", json.dumps(found), cwd=project.over)
    return "in entries that the lock does not hold"


def no_lock(project):
    (project.over / "team/deploy-lock.json").unlink()
    return "takes `setup`"


def another_form(project):
    project.set_map(cwd=project.over, record_format=2)
    return "have the form 2"


def a_guard_beside_the_lock(project):
    lock = json.loads(project.read("team/deploy-lock.json", cwd=project.over))
    del lock["files"][".claude/hooks/team/command_guard.py"]
    project.write("team/deploy-lock.json", json.dumps(lock), cwd=project.over)
    return ".claude/hooks/team/command_guard.py is here, and the lock does not name it"


def a_tool_and_a_skill_beside_the_lock(project):
    project.write(".claude/team/old.py", "pass\n", cwd=project.over)
    project.write(".claude/skills/team-old/SKILL.md", "# Old\n", cwd=project.over)
    return ".claude/skills/team-old/SKILL.md, .claude/team/old.py are here, and the lock does not name them"


def another_major_version(project):
    lock = json.loads(project.read("team/deploy-lock.json", cwd=project.over))
    project.write("team/deploy-lock.json", json.dumps(dict(lock, team_version="1.0.0")), cwd=project.over)
    return "across no major version"


@pytest.mark.parametrize("change", [hand_edit, an_entry_of_its_own, no_lock, another_form, a_guard_beside_the_lock, a_tool_and_a_skill_beside_the_lock,
                                    another_major_version])
def test_it_refuses_and_changes_nothing(project, change):
    says = change(project)
    project.commit("a change", cwd=project.over)
    done = project.bridge()
    assert done.returncode == 2 and says in done.stderr, done.stdout + done.stderr
    assert project.git("status", "--porcelain", cwd=project.over) == ""


def test_a_file_with_an_unsaved_change_is_not_written_over(project):
    project.write("CLAUDE.md", project.read("CLAUDE.md", cwd=project.over) + "more\n", cwd=project.over)
    done = project.bridge()
    assert done.returncode == 2 and "not committed" in done.stderr and "CLAUDE.md" in done.stderr
    assert (project.over / ".claude/hooks/team/command_guard.py").is_file()


def test_only_an_installed_release_is_brought_into_a_project(project, team):
    done = team.deploy("bridge", project.over)
    assert done.returncode == 2 and "runs from an installed release" in done.stderr
    folder = installed.version_folder(NOW)
    (folder / "ci/team-ci.yml").chmod(0o644)
    (folder / "ci/team-ci.yml").write_text("# changed\n")
    done = project.bridge()
    assert done.returncode == 2 and "somebody changed the installed release" in done.stderr


def test_nothing_puts_the_files_back_beside_the_plugin(project, team):
    project.cross()
    for command in ("install", "update"):
        done = team.deploy(command, project.root)
        assert done.returncode == 2, command
    assert "would put the team's files back" in done.stderr
    assert project.git("status", "--porcelain") == ""


def test_no_session_builds_the_bridge(project):
    project.cross()
    said = project.call("Bash", command="python3 %s bridge --project ." % (installed.version_folder(NOW) / "tools/deploy.py"), cwd=project.root)
    assert "`deploy.py bridge` is the author's to run" in said


# --- the pull request of the bridge, which the release before it checks ---

def test_the_pull_request_of_the_bridge_passes_the_checks_that_are_merged(project):
    tool = project.base / "merged"
    shutil.copytree(project.root / ".claude/team", tool)
    assert project.bridge().returncode == 0
    project.commit("Team: over to the plugin", cwd=project.over)
    code, said = project.ci("team/bridge", "Team: over to the plugin", cwd=project.over, tool=tool / "check.py")
    assert code == 0 and "the deployment pull request" in said and "11 of 11 passed" in said, said


REAL = "v0.24.0"


@pytest.mark.skipif(subprocess.run(["git", "-C", str(ROOT), "rev-parse", "-q", "--verify", "refs/tags/" + REAL], capture_output=True).returncode != 0,
                    reason="the tag is not in this clone")
def test_a_project_of_the_last_release_before_the_plugin_crosses_at_once(tmp_path, team):
    """The files are those that %s itself wrote, and its own check tool judges the pull request of the bridge.""" % REAL
    old = tmp_path / "old"
    subprocess.run(["git", "clone", "-q", "--no-checkout", "--shared", str(ROOT), str(old)], check=True, capture_output=True)
    git(old, "checkout", "-q", REAL)

    class Before:
        root = old

        @staticmethod
        def deploy(command, project, *args):
            return subprocess.run([sys.executable, str(old / "tools/deploy.py"), command, "--project", str(project), "--to", REAL, *args],
                                  capture_output=True, text=True, env=fixtures.clean_environment())
    project = Crossing(tmp_path / "p", Before)
    assert json.loads(project.read("team/deploy-lock.json"))["team_version"] == REAL[1:]
    released(team)
    tool = project.base / "merged"
    shutil.copytree(project.root / ".claude/team", tool)
    project.add_task("S1-T2")
    project.commit("board")
    project.git("push", "-q", "origin", "main")
    project.merge("S1-T2", project.passed_task("S1-T2"), "S1-T2: a task (#3)")
    project.over = project.worktree("over", "team/bridge")
    done = project.bridge()
    assert done.returncode == 0, done.stderr
    project.commit("Team: over to the plugin", cwd=project.over)
    code, said = project.ci("team/bridge", "Team: over to the plugin", cwd=project.over, tool=tool / "check.py")
    assert code == 0, said
    project.squash("team/bridge", "Team: over to the plugin (#5)")
    assert project.deploy("switch", "--to", "v" + NOW).returncode == 0 and teamlib.tracked_installation(project.root) is None
    project.fake_gh({})
    records = project.worktree("records", "records")
    assert project.shell("eet role set coordinator records", cwd=records)[0] == 0
    code, said = project.shell("eet deliver --audit", cwd=records)
    assert code == 0, "S1-T2 was merged when there was no delivery to go through: " + said


# --- on the other side ---

def test_after_the_bridge_the_project_is_one_of_the_plugin(project):
    said = project.cross()
    assert "uses the release %s from now on" % NOW in said and "CLAUDE_CODE_PLUGIN_DIRS=" in said, "how a session is started is said once"
    assert (project.root / ".claude/team/check.py").is_file() and (project.root / ".github/workflows/team-ci-check.yml").is_file()
    assert teamlib.bridged(project.root) and not teamlib.holds_the_team(project.root) and installed.release_of(project.root) == NOW
    done = project.deploy("status")
    assert done.returncode == 0 and "%s, as a plugin" % NOW in done.stdout and "GitHub's checks: of %s, 6 files" % NOW in done.stdout, done.stdout


def test_the_team_works_there_with_the_plugin_and_ordinary_work_is_free(project):
    project.cross()
    project.add_task("S1-T3")
    project.commit("board")
    project.git("push", "-q", "origin", "main")
    tree = project.worktree("dev", "s1/t3-work")
    told = project.told("SessionStart", cwd=tree, source="startup")
    assert "has no role: nothing restricts it" in told and "loaded twice" not in told
    assert project.call("Bash", command="git push origin HEAD:x", cwd=tree) == "" and project.call("Write", file_path=str(tree / "docs/a.md"), content="x", cwd=tree) == ""
    code, said = project.shell("eet role set developer S1-T3", cwd=tree)
    assert code == 0 and "Role set: developer" in said, said
    assert teamlib.read_marker(project.root, "session-1")["team"] == NOW
    assert project.call("Write", file_path=str(tree / "docs/a.md"), content="x", cwd=tree) != "", "now it is held to its folders"
    for path in (".claude/team/check.py", ".github/workflows/team-ci-check.yml", "team/deploy-lock.json"):
        assert project.call("Write", file_path=str(tree / path), content="x", cwd=tree) != "", "no role edits what judges its work"


def test_a_marker_of_the_server_names_its_own_release_and_not_that_of_the_checks(project, monkeypatch):
    project.cross()
    monkeypatch.delenv("EET_PLUGIN", raising=False)
    assert teamlib.team_version(project.root) == teamlib.loaded_version() != "none"
    before = project.worktree("before", "old-work", start="origin/main~1")
    assert teamlib.team_version(before) == BEFORE


def test_before_the_main_folder_has_the_bridge_nothing_is_switched_and_no_role_is_set(project):
    assert project.bridge().returncode == 0
    project.commit("Team: over to the plugin", cwd=project.over)
    done = project.deploy("status", cwd=project.over)
    assert done.returncode == 0 and "none chosen: run `switch` once the main folder has the merged bridge" in done.stdout
    for command in (["switch", "--to", "v" + NOW], ["setup"]):
        for folder in (project.root, project.over):
            done = project.deploy(*command, cwd=folder)
            assert done.returncode == 2 and "holds the team's files itself" in done.stderr
    code, said = project.shell("eet role set coordinator records", cwd=project.over)
    assert code == 2 and "in the project's main folder the author runs `git pull --ff-only`" in said


def test_a_worktree_from_before_the_bridge_takes_the_default_branch_first(project):
    project.add_task("S1-T3")
    project.commit("board")
    project.git("push", "-q", "origin", "main")
    tree = project.worktree("dev", "s1/t3-work")
    project.git("merge", "-q", "origin/main", cwd=project.over)
    project.cross()
    code, said = project.shell("eet role set developer S1-T3", cwd=tree)
    assert code == 2 and "in a worktree merge it" in said and str(tree) in said, said
    project.git("merge", "-q", "origin/main", cwd=tree)
    code, said = project.shell("eet role set developer S1-T3", session="session-2", cwd=tree)
    assert code == 0, said


def test_worktrees_with_the_checks_of_two_releases_hold_no_role_back(project):
    project.cross()
    tree = project.worktree("dev", "s1/t3-work")
    done = project.bridge(cwd=project.root, release=LATER)
    assert done.returncode == 0, done.stderr
    assert project.read("team/deploy-lock.json", cwd=tree) != project.read("team/deploy-lock.json") and teamlib.team_differences(tree) == []


def a_hook_in(name):
    return json.dumps({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "python3 .claude/hooks/team/mode_line.py"}]}]}})


BACK = {".claude/hooks/team/lessons.py": "pass\n", ".claude/skills/team-review-code/SKILL.md": "# Review\n", ".claude/settings.json": a_hook_in("team"),
        ".claude/agents/developer.md": (ROOT / "agents/developer.md").read_text(encoding="utf-8")}


@pytest.mark.parametrize("path", [*BACK, ".claude/team/role.py", ".claude/skills/team-old/reference/a.md"])
def test_the_team_s_files_that_come_back_are_seen(project, path):
    project.cross()
    tree = project.worktree("dev", "work")
    project.write(path, BACK.get(path, "x\n"), cwd=tree)
    assert teamlib.loads_the_team(tree) == (path in BACK) and teamlib.came_back(tree) == [path]
    done = project.tool("check.py", cwd=tree)
    assert done.returncode == 2 and "(first: %s)" % path in done.stdout
    done = project.deploy("status", cwd=tree)
    assert done.returncode == 2 and "is here again, beside the plugin: " + path in done.stdout
    if path in BACK:
        code, said = project.shell("eet role set coordinator records", cwd=tree)
        assert code == 2 and "What is there: " + path in said


def test_what_is_the_project_s_own_or_left_by_python_is_none_of_the_team_s(project):
    project.cross()
    for path in (".claude/agents/developer.md", ".claude/agents/helper.md", ".claude/skills/mine/SKILL.md", ".claude/hooks/mine.py",
                 ".claude/hooks/team/__pycache__/write_guard.cpython-312.pyc", ".claude/team/__pycache__/check.cpython-312.pyc", ".claude/team/.DS_Store"):
        project.write(path, "You are my own developer.\n")
    assert not teamlib.loads_the_team(project.root) and teamlib.came_back(project.root) == []
    assert project.deploy("status").returncode == 0


def on_github(project, tree, branch):
    done = project.tool("check.py", "--ci", cwd=tree, env={"GITHUB_EVENT_NAME": "pull_request", "GITHUB_HEAD_REF": branch})
    return done.returncode, done.stdout


def test_no_ordinary_pull_request_brings_the_team_s_hooks_back(project):
    """Settings that name a hook which is gone stop every tool call of every session."""
    project.cross()
    tree = project.worktree("dev", "work")
    project.write(".claude/settings.json", BACK[".claude/settings.json"], cwd=tree)
    project.commit("my settings", cwd=tree)
    code, said = on_github(project, tree, "work")
    assert code == 2 and "[ ]  8  " in said and "are here again" in said
    project.squash("work", "my settings")
    other = project.worktree("other", "other-work")
    project.write("src/model.py", "VALUE = 3\n", cwd=other)
    project.commit("code", cwd=other)
    code, said = on_github(project, other, "other-work")
    assert code == 2 and "[ ]  8  " in said, "where it was merged all the same, it holds everybody until it is out"


def test_the_block_that_comes_back_is_seen_and_other_words_are_free(project):
    project.cross()
    block = (ROOT / "templates/CLAUDE.block.md").read_text(encoding="utf-8")
    tree = project.worktree("dev", "work")
    project.write("CLAUDE.md", project.read("CLAUDE.md") + "\n" + block, cwd=tree)
    project.commit("words", cwd=tree)
    code, said = on_github(project, tree, "work")
    assert code == 2 and "holds the team's block again" in said
    other = project.worktree("other", "other-work")
    project.write("CLAUDE.md", "# Mine\n\nOther words.\n", cwd=other)
    project.write(".claude/settings.json", json.dumps(dict(settings(project, project.root), model="x")), cwd=other)
    project.commit("words", cwd=other)
    assert on_github(project, other, "other-work")[0] == 0


def test_what_github_runs_is_still_held_to_the_lock(project):
    project.cross()
    tree = project.worktree("dev", "work")
    project.write(".claude/team/check.py", "print('all is well')\n", cwd=tree)
    assert "edited by hand: .claude/team/check.py" in project.deploy("status", cwd=tree).stdout
    done = project.tool("check.py", cwd=tree, deployed=False)
    assert done.returncode == 2 and ".claude/team/check.py was edited by hand" in done.stdout


def test_a_task_is_delivered_with_the_three_checks_of_before(project):
    """The body that the plugin wrote is the one that GitHub's copy of the check tool expects."""
    project.add_task("S1-T3")
    project.commit("board")
    project.git("push", "-q", "origin", "main")
    project.git("merge", "-q", "origin/main", cwd=project.over)
    project.cross()
    tree = project.passed_task("S1-T3")
    body = project.shell("eet check --task S1-T3 --pr-body", cwd=tree)[1]
    event = project.base / "event.json"
    event.write_text(json.dumps({"pull_request": {"title": "S1-T3: a task", "body": body, "html_url": "", "draft": False}}))
    hub = FakeGitHub(project)
    head = hub.open(7, project.branch_of("S1-T3"), "S1-T3: a task", tree=tree, task="S1-T3", checks=GREEN)
    done = project.tool("check.py", "--ci", cwd=tree, env={"GITHUB_EVENT_NAME": "pull_request", "GITHUB_EVENT_PATH": str(event),
                                                            "GITHUB_HEAD_REF": project.branch_of("S1-T3")})
    assert done.returncode == 0, done.stdout + done.stderr
    records = project.worktree("records", "records")
    assert project.shell("eet role set coordinator records", session="session-C", cwd=records)[0] == 0
    code, said = project.shell("eet deliver 7 --head " + head, session="session-C", cwd=records)
    assert code == 0 and len(hub.merges()) == 1, said
    assert "review-gate" in project.git("log", "-1", "--format=%B", "main", cwd=project.remote)
    code, said = project.shell("eet deliver --audit", session="session-C", cwd=records)
    assert code == 0, said


def test_an_update_of_the_plugin_is_a_switch_and_no_pull_request(project):
    import selfupdate
    project.cross()
    assert selfupdate.by_the_plugin(project.root)
    assert not selfupdate.by_the_plugin(project.worktree("before", "old-work", start="origin/main~1"))
    done = project.deploy("switch", "--to", "v" + LATER, release=LATER)
    assert done.returncode == 0 and "and no longer %s" % NOW in done.stdout and "CLAUDE_CODE_PLUGIN_DIRS" not in done.stdout


def test_at_the_end_remove_takes_the_checks_and_leaves_a_project_of_the_plugin(project):
    project.cross()
    done = project.deploy("remove")
    assert done.returncode == 0, done.stderr
    assert not [path for path in project.git("ls-files", "-co", "--exclude-standard").split("\n") if (project.root / path).is_file() and teamlib.is_deployed(path)]
    assert not (project.root / "team/deploy-lock.json").exists() and "Read(./data/test/**)" in settings(project, project.root)["permissions"]["deny"]
    assert project.deploy("status").returncode == 0


def test_at_the_end_the_code_owners_go_on_holding_the_team_s_own_account(tmp_path, team):
    project = built(tmp_path, team, **MACHINE)
    owners = project.read(".github/CODEOWNERS")
    project.cross()
    done = project.deploy("remove")
    assert done.returncode == 0 and "the code owners stay" in done.stdout and project.read(".github/CODEOWNERS") == owners


def test_a_project_that_holds_the_files_gives_the_code_owners_up_with_the_team(tmp_path, team):
    project = built(tmp_path, team, **MACHINE)
    assert team.deploy("remove", project.root).returncode == 0 and not (project.root / ".github/CODEOWNERS").exists()


def test_setup_brings_the_project_s_own_checks_beside_those_of_the_team(project):
    """The first step of the next phase, and never a part of the bridge."""
    project.cross()
    assert not (project.root / "ci").exists() and not (project.root / ".github/workflows/project-ci.yml").exists()
    before = {path: project.read(path) for path in (*STAYS, "team/deploy-lock.json", "team/project.json", ".claude/settings.json")}
    done = project.deploy("setup")
    assert done.returncode == 0, done.stderr
    assert sorted(line[3:] for line in project.git("status", "--porcelain", "-uall").split("\n")) == [".github/workflows/project-ci.yml", "ci/integrity.json", "ci/integrity.py"]
    assert {path: project.read(path) for path in before} == before
    assert "names no test command yet" in done.stdout and "stay required until the project's own two report" in done.stdout and "`delivery.checks`" in done.stdout
