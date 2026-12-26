"""Releases side by side, the one that a project uses, and what refuses to mix two of them (docs/plugin.md, Section 2)."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import fixtures
from _plugin import ROOT, copy_of_the_plugin

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "deploy"))
from _team import Team, git, new_project, snapshot  # noqa: E402

import deploy  # noqa: E402
import installed  # noqa: E402
import selfupdate  # noqa: E402
import slots  # noqa: E402
import teamlib  # noqa: E402

CHANGES = "# Changelog\n\n## 0.27.0, today\n\nThe new thing.\n\n## 0.26.0, before\n\nThe plugin.\n\n## 0.1.0, long ago\n\nThe first.\n"


def manifest(version):
    return json.dumps(dict(json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8")), version=version))


@pytest.fixture
def team(tmp_path, monkeypatch):
    """The team repository with a release from before the plugin and two that are one; and a computer of its own."""
    team = Team(tmp_path / "source")
    for name in ("author", "status", "bin"):
        shutil.copytree(ROOT / name, team.root / name, ignore=shutil.ignore_patterns("__pycache__", "node_modules", "dist"))
    for version in ("0.26.0", "0.27.0"):
        team.release(version, {".claude-plugin/plugin.json": manifest(version), "CHANGELOG.md": CHANGES})
    home = tmp_path / "home"
    (home / ".claude" / "skills").mkdir(parents=True)
    share = tmp_path / "share"
    (share / "bin").mkdir(parents=True)
    gh = share / "bin" / "gh"
    gh.write_text("#!/bin/sh\ncase \"$*\" in *releases/latest*) echo v0.27.0;; *) echo no such release >&2; exit 1;; esac\n", encoding="utf-8")
    gh.chmod(0o755)
    for name, value in {"HOME": home, "TEAM_INSTALLED": share / "team", "TEAM_SOURCE": team.root, "TEAM_STATUS_HOME": home / "status",
                        "PATH": str(gh.parent) + os.pathsep + os.environ["PATH"]}.items():
        monkeypatch.setenv(name, str(value))
    team.home = home
    return team


def refused(call, *arguments, says):
    with pytest.raises(installed.Missing, match=says):
        call(*arguments)


@pytest.fixture
def both(team):
    for tag in ("v0.26.0", "v0.27.0"):
        installed.install("owner/team", tag)
    return team


def run_tool(folder, name, *arguments, cwd=None):
    return subprocess.run([sys.executable, str(Path(folder) / "tools" / name), *map(str, arguments)], capture_output=True, text=True,
                          cwd=cwd, env=fixtures.clean_environment())


# --- a release is put beside the others, whole, and stays what it is ---

def test_two_releases_lie_side_by_side_and_each_is_whole(team):
    first, said = installed.install("owner/team", "v0.26.0")
    before = snapshot(first)
    second, _ = installed.install("owner/team", "v0.27.0")
    assert installed.versions() == ["0.26.0", "0.27.0"] and first != second
    assert snapshot(first) == before, "the release that was there is not touched"
    for folder, version in ((first, "0.26.0"), (second, "0.27.0")):
        assert (folder / "VERSION").read_text() == version + "\n" and installed.changed_files(folder) == []
        assert os.access(folder / "bin" / "eet", os.X_OK) and (folder / "hooks" / "hooks.json").is_file()
        assert installed.manifest(folder)["record_format"] == teamlib.RECORD_FORMAT
        assert not [path for path in folder.rglob("*") if path.is_file() and path.name != ".installed.json" and path.stat().st_mode & 0o222]
    assert "The page did not come with v0.26.0" in said[0], "said, and no reason to stop"
    before = snapshot(second)
    assert installed.install("owner/team", "v0.27.0")[0] == second and snapshot(second) == before, "a second time it changes nothing"
    assert not list((team.home / ".claude" / "skills").iterdir()), "installing moves no command of the author's"


def closed(folder):
    return not [place for place, _, _ in os.walk(folder) if Path(place).stat().st_mode & 0o222]


@pytest.mark.parametrize("name, arguments", [("tools/deploy.py", ["status", "--project", "."]), ("tools/deploy.py", ["setup", "--project", "."]),
                                             ("tools/selfupdate.py", ["--project", ".", "--to", "v0.27.0", "--show"]), ("-m", ["status.server", "list"])])
def test_nothing_that_is_run_from_a_release_leaves_a_file_in_it(both, tmp_path, name, arguments):
    folder, project = installed.version_folder("0.27.0"), plugin_project(tmp_path)
    assert closed(folder)
    before = sorted(folder.rglob("*"))
    env = {key: value for key, value in fixtures.clean_environment().items() if key != "PYTHONDONTWRITEBYTECODE"}
    done = subprocess.run([sys.executable, *(["-m"] if name == "-m" else [str(folder / name)]), *arguments], cwd=folder if name == "-m" else project,
                          env=env, capture_output=True, text=True)
    assert "Traceback" not in done.stderr, done.stderr
    assert sorted(folder.rglob("*")) == before


def test_a_page_that_did_not_come_is_fetched_by_installing_again(both):
    import io
    import tarfile
    folder = installed.version_folder("0.27.0")
    data = both.home / "page.tar.gz"
    with tarfile.open(data, "w:gz") as archive:
        entry = tarfile.TarInfo("index.html")
        entry.size = 4
        archive.addfile(entry, io.BytesIO(b"page"))
    gh = both.home.parent / "share" / "bin" / "gh"
    gh.write_text("#!/bin/sh\necho x >> %s\ncat '%s'\n" % (both.home / "asked", data), encoding="utf-8")
    assert "is there now" in installed.install("owner/team", "v0.27.0")[1][0]
    assert (folder / "status/ui/dist/index.html").read_text() == "page" and closed(folder) and installed.changed_files(folder) == []
    asked = (both.home / "asked").read_text()
    assert installed.install("owner/team", "v0.27.0") == (folder, []) and (both.home / "asked").read_text() == asked, "once is enough"


@pytest.mark.parametrize("uv, says", [(None, "`uv` was not found"), ("echo no such package >&2; exit 1", "no such package"),
                                      ("mkdir -p .venv/bin; touch .venv/bin/python; exit 0", "made no `team-status`")])
def test_a_release_without_its_environment_is_not_installed_and_the_next_try_begins_anew(team, monkeypatch, uv, says):
    monkeypatch.delenv("TEAM_SKIP_VENV_SYNC")
    monkeypatch.setattr(installed, "UV_PLACES", ())
    program = team.home.parent / "share" / "bin" / "uv"
    if uv:
        program.write_text("#!/bin/sh\n%s\n" % uv, encoding="utf-8")
        program.chmod(0o755)
    else:
        real = installed.shutil.which
        monkeypatch.setattr(installed.shutil, "which", lambda name, **more: None if name == "uv" else real(name, **more))
    refused(installed.install, "owner/team", "v0.27.0", says=says)
    assert installed.versions() == [] and not installed.version_folder("0.27.0").exists()
    program.write_text("#!/bin/sh\nmkdir -p .venv/bin && touch .venv/bin/python .venv/bin/team-status\n", encoding="utf-8")
    program.chmod(0o755)
    monkeypatch.setattr(installed, "UV_PLACES", (str(program),))
    installed.install("owner/team", "v0.27.0")
    assert installed.versions() == ["0.27.0"]


def test_a_closed_folder_that_an_interrupted_installation_left_is_done_again(team):
    folder = installed.version_folder("0.26.0")
    (folder / "tools").mkdir(parents=True)
    (folder / "tools" / "old.py").write_text("")
    installed.let_write(installed.folders_of(folder), False)
    installed.install("owner/team", "v0.26.0")
    assert not (folder / "tools" / "old.py").exists() and installed.versions() == ["0.26.0"]


def test_the_page_names_the_release_that_the_project_uses(both, loaded, monkeypatch):
    """The server may run with another one, and has no `EET_PLUGIN` that would say so."""
    from status.server import build
    monkeypatch.delenv("EET_PLUGIN", raising=False)
    project = loaded.root
    assert build.project_record(project, ask_github=False)["team"] == "none"
    installed.switch(project, "0.26.0")
    assert build.project_record(project, ask_github=False)["team"] == "0.26.0"
    installed.switch(project, "0.27.0")
    assert build.project_record(project, ask_github=False)["team"] == "0.27.0"


def test_a_release_from_before_the_plugin_is_not_installed_as_one(team):
    refused(installed.install, "owner/team", "v0.1.0", says="is not a plugin")
    assert installed.versions() == [] and not installed.version_folder("0.1.0").exists()


def test_what_an_interrupted_installation_left_is_used_by_nobody_and_done_again(team):
    folder = installed.version_folder("0.26.0")
    folder.mkdir(parents=True)
    (folder / "VERSION").write_text("half")
    assert installed.versions() == []
    refused(installed.usable, "0.26.0", says="is not installed here")
    installed.install("owner/team", "v0.26.0")
    assert (folder / "VERSION").read_text() == "0.26.0\n"


def test_a_release_that_somebody_changed_is_not_used(both, tmp_path):
    guard = installed.version_folder("0.27.0") / "hooks" / "write_guard.py"
    guard.chmod(0o644)
    guard.write_text("# nothing\n")
    refused(installed.install, "owner/team", "v0.27.0", says=r"somebody changed .*write_guard\.py")
    refused(installed.switch, plugin_project(tmp_path), "0.27.0", says="somebody changed")


def test_a_release_takes_over_the_program_and_the_commands_that_lead_to_an_old_one_go(both, tmp_path, monkeypatch):
    """`/team-deploy` of an old release would put the team's files into a project again. What is the author's own stays."""
    program, skills = both.home / ".local/bin/team-status", both.home / ".claude/skills"
    old = installed.place() / "author/skills"
    for name in ("team-deploy", "team-dashboard"):
        (skills / name).symlink_to(old / name)
    (skills / "mine").symlink_to(tmp_path)
    folder = installed.version_folder("0.27.0")
    installed.let_write([folder], True)
    (folder / ".venv/bin").mkdir(parents=True)
    (folder / ".venv/bin/team-status").write_text("")
    project = plugin_project(tmp_path)
    monkeypatch.setattr(installed, "place", lambda where=installed.place(): where)
    monkeypatch.delenv("TEAM_INSTALLED")  # with it a copy is a try's, and moves no link; the home folder is the test's own all the while
    said = deploy.put_on(deploy.Project(project), "v0.27.0")
    assert "`team-status` in a terminal is now the one of this release" in said and os.readlink(program) == str(folder / ".venv/bin/team-status")
    assert "/team-dashboard led to an old release" in said and "/team-deploy led to an old release" in said
    assert [path.name for path in skills.iterdir()] == ["mine"]
    (skills / "team-deploy").mkdir()
    (skills / "team-dashboard").symlink_to(tmp_path / "a checkout of the author's/author/skills/team-dashboard")
    assert installed.without_the_old_commands() == [] and len(list(skills.iterdir())) == 3


def test_the_old_commands_go_with_an_installation_and_with_an_update_that_finds_nothing_new(both, tmp_path, monkeypatch):
    link, old = both.home / ".claude/skills/team-deploy", installed.place() / "author/skills/team-deploy"
    project = plugin_project(tmp_path)
    installed.switch(project, "0.27.0")
    monkeypatch.setattr(installed, "place", lambda where=installed.place(): where)
    monkeypatch.delenv("TEAM_INSTALLED")
    gone = "Your command /team-deploy led to an old release, and is taken away."
    link.symlink_to(old)
    assert gone in installed.install("owner/team", "v0.27.0")[1] and not link.is_symlink(), "a release that is there already"
    installed.take_away(installed.version_folder("0.26.0"))
    link.symlink_to(old)
    assert gone in installed.install("owner/team", "v0.26.0")[1] and not link.is_symlink(), "one that is new here"
    link.symlink_to(old)
    assert selfupdate.update(str(project), "v0.27.0", True).endswith("which is the newest release.") and link.is_symlink(), "to show changes nothing"
    assert gone in selfupdate.update(str(project), "v0.27.0", False) and not link.is_symlink()


@pytest.mark.parametrize("name", ["installed", "deploy", "selfupdate"])
def test_a_tool_that_is_loaded_or_run_compiles_nothing_beside_itself(tmp_path, name):
    folder = copy_of_the_plugin(tmp_path / "release", "1.0.0")
    env = {key: value for key, value in fixtures.clean_environment().items() if key != "PYTHONDONTWRITEBYTECODE"}
    words = {"installed": ["list"], "deploy": ["status", "--project", str(tmp_path)], "selfupdate": ["--help"]}[name]
    subprocess.run([sys.executable, str(folder / "tools" / (name + ".py")), *words], cwd=tmp_path, capture_output=True, env=env)
    assert list(folder.rglob("__pycache__")) == []
    subprocess.run([sys.executable, "-c", "import %s, teamlib, authorlib, slots" % name], cwd=folder / "tools", check=True, env=env)
    assert {path.name.split(".")[0] for path in folder.rglob("*.pyc")} <= {name}, "Python compiles what is imported before a line of it runs"


# --- the project's release: a link that moves only while nobody holds a role ---

def plugin_project(base, name="a study"):
    folder = new_project(base, name)
    (folder / "team").mkdir()
    (folder / "team" / "project.json").write_text(json.dumps({"team_repository": "owner/team", "paths": {}}), encoding="utf-8")
    return folder


def link_of(project):
    return installed.project_place(project) / "current"


def test_a_project_is_switched_by_its_link_and_its_host_names_the_same(both, tmp_path):
    project = plugin_project(tmp_path)
    other = plugin_project(tmp_path / "elsewhere")
    assert installed.chosen(project) is None
    assert "uses the release 0.26.0 from now on" in installed.switch(project, "v0.26.0")
    host = teamlib.bus_folder(project) / "host.json"
    host.parent.mkdir(exist_ok=True)
    host.write_text(json.dumps({"host_mode": "desktop", "active": False, "version": "0.26.0"}))
    assert "and no longer 0.26.0" in installed.switch(project, "0.27.0")
    assert Path(os.readlink(link_of(project))) == installed.version_folder("0.27.0") and installed.chosen(project) == "0.27.0"
    assert json.loads(host.read_text())["version"] == "0.27.0" and json.loads(host.read_text())["host_mode"] == "desktop"
    assert "already" in installed.switch(project, "0.27.0")
    assert installed.chosen(other) is None and link_of(other) != link_of(project), "another project of the same name is another project"
    assert [path.name for path in link_of(project).parent.iterdir() if "partial" in path.name] == []


@pytest.mark.parametrize("state", ["active", "ended", "starting"])
def test_a_project_is_not_switched_while_a_role_is_held(both, tmp_path, state):
    project = plugin_project(tmp_path)
    installed.switch(project, "0.26.0")
    if state == "starting":
        with slots.change(project) as registry:
            slots.reserve(registry, "developer", "developer", "S1-T3")
    else:
        fixtures.hold(project, "session-1", "developer", "S1-T3")
        if state == "ended":  # it can be opened again, and still holds its role
            slots.note_end(project, "session-1")
    refused(installed.switch, project, "0.27.0", says="developer on S1-T3 is held now")
    assert installed.chosen(project) == "0.26.0"
    slots.release_all(project, "the author")
    installed.switch(project, "0.27.0")
    assert installed.chosen(project) == "0.27.0"


def test_a_project_is_not_switched_by_a_registry_that_cannot_be_read(both, tmp_path):
    project = plugin_project(tmp_path)
    slots.place(project).parent.mkdir()
    slots.place(project).write_text("{")
    refused(installed.switch, project, "0.27.0", says="cannot be read")
    assert installed.chosen(project) is None


def test_a_project_is_not_switched_to_a_release_that_does_not_read_its_records(both, tmp_path):
    project = plugin_project(tmp_path)
    (project / "team" / "project.json").write_text(json.dumps({"record_format": 2}))
    refused(installed.switch, project, "0.27.0", says="the form 2, and the release 0.27.0 reads the form 1")


def test_a_project_that_holds_the_team_s_files_is_put_on_no_release(both, project):
    project.hold_the_files()
    refused(installed.switch, project.root, "0.27.0", says="holds the team's own files")


# --- what a hook makes of another release ---

@pytest.fixture
def two(tmp_path):
    return copy_of_the_plugin(tmp_path / "one", "1.0.0"), copy_of_the_plugin(tmp_path / "two", "2.0.0")


def test_a_session_goes_on_with_the_release_it_began_with_and_no_other(loaded, two):
    one, other = two
    assert loaded.shell("eet role set developer S1-T3", cwd=loaded.own, plugin=one)[0] == 0
    model = str(loaded.own / "src/model.py")
    assert loaded.call("Write", cwd=loaded.own, plugin=one, file_path=model) == ""
    for said in (loaded.call("Write", cwd=loaded.own, plugin=other, file_path=model),
                 loaded.shell("git push origin HEAD", cwd=loaded.own, plugin=other)[1],
                 loaded.shell("eet role set developer S1-T3", cwd=loaded.own, plugin=other)[1],
                 loaded.told("UserPromptSubmit", cwd=loaded.own, plugin=other, prompt="go on"),
                 loaded.call("SendMessage", cwd=loaded.own, plugin=other, to="x", message="done")):
        assert "this session began with the release 1.0.0 of the team, and the plugin that is loaded now is 2.0.0" in said
    assert loaded.shell("git status", cwd=loaded.own, plugin=other)[0] == 0, "it may read"
    assert loaded.call("Write", cwd=loaded.own, plugin=one, file_path=model) == "", "with its own release it goes on"


def test_a_link_that_was_moved_under_an_open_session_stops_it(loaded, two, tmp_path):
    """The app names the link to the session, and Claude Code runs whatever lies behind it at that moment."""
    link = tmp_path / "current"
    link.symlink_to(two[0])
    assert loaded.shell("eet role set developer S1-T3", cwd=loaded.own, plugin=link)[0] == 0
    link.unlink()
    link.symlink_to(two[1])
    assert "began with the release 1.0.0" in loaded.call("Write", cwd=loaded.own, plugin=link, file_path=str(loaded.own / "src/model.py"))


def test_a_role_is_taken_up_only_with_the_release_that_the_project_uses(loaded, two, monkeypatch):
    place = installed.project_place(loaded.root)
    place.mkdir(parents=True)
    (place / "current").symlink_to(installed.version_folder("2.0.0"))
    code, said = loaded.shell("eet role set developer S1-T3", cwd=loaded.own, plugin=two[0])
    assert code == 2 and "this project uses the release 2.0.0 of the team, and this session has 1.0.0" in said
    assert loaded.shell("eet role set developer S1-T3", cwd=loaded.own, plugin=two[1])[0] == 0


def test_a_role_is_not_taken_up_where_the_records_have_another_form(loaded):
    loaded.set_map(cwd=loaded.own, record_format=2)
    assert "the project's records have the form 2" in loaded.shell("eet role set developer S1-T3", cwd=loaded.own)[1]


def test_a_project_is_known_from_the_first_role_that_is_set_in_it(loaded):
    assert installed.projects() == []
    loaded.shell("eet role set developer S1-T3", cwd=loaded.own)
    assert [folder for _, folder in installed.projects()] == [loaded.root.resolve()]


# --- taking a release away ---

def test_a_release_is_taken_away_only_where_nothing_refers_to_it(both, tmp_path):
    project = plugin_project(tmp_path)
    installed.switch(project, "0.26.0")
    refused(installed.prune, "0.26.0", says="the project .* uses it")
    fixtures.hold(project, "session-1", "developer", "S1-T3")
    marker = teamlib.marker_dir(project) / "session-1.json"
    marker.write_text(json.dumps(dict(json.loads(marker.read_text()), team="0.26.0")))
    link_of(project).unlink()
    refused(installed.prune, "0.26.0", says="developer on S1-T3 is held by a session of it")
    with slots.change(project) as registry:
        registry["slots"].clear()
    refused(installed.prune, "0.26.0", says="the session session- names it, and was not released")
    with slots.change(project) as registry:
        registry["released"]["session-1"] = {"role": "developer", "task": "S1-T3"}
    (team_status := both.home / ".local/bin/team-status").parent.mkdir(parents=True)
    team_status.symlink_to(installed.version_folder("0.26.0") / ".venv/bin/team-status")
    refused(installed.prune, "0.26.0", says="team-status leads to it")
    team_status.unlink()
    assert installed.prune("0.26.0") == "The release 0.26.0 is taken away."
    assert installed.versions() == ["0.27.0"] and not installed.version_folder("0.26.0").exists()
    refused(installed.prune, "0.26.0", says="is not installed here")


def test_a_release_stays_while_nobody_can_tell_what_a_project_uses(both, tmp_path):
    project = plugin_project(tmp_path)
    installed.remember(project)
    slots.place(project).parent.mkdir()
    slots.place(project).write_text("[]")
    refused(installed.prune, "0.26.0", says="cannot be read")
    shutil.rmtree(project)
    refused(installed.prune, "0.26.0", says="nobody can tell what its sessions use")


def test_a_release_stays_while_the_server_runs_from_it_or_this_program_does(both):
    state = both.home / "status" / "server.json"
    state.parent.mkdir()
    state.write_text(json.dumps({"pid": os.getpid(), "port": 1, "version": "0.26.0"}))
    refused(installed.prune, "0.26.0", says="the status server runs from it")
    done = run_tool(installed.version_folder("0.27.0"), "installed.py", "prune", "0.27.0")
    assert done.returncode == 2 and "this very program runs from it" in done.stderr


def test_the_script_lists_installs_and_prunes(both, tmp_path):
    project = plugin_project(tmp_path)
    installed.switch(project, "0.27.0")
    script = installed.version_folder("0.27.0")
    said = run_tool(script, "installed.py", "list").stdout
    assert "0.26.0" in said and "0.27.0\n  used by %s" % project.resolve() in said
    assert run_tool(script, "installed.py", "prune", "0.26.0").returncode == 0
    assert run_tool(script, "installed.py", "install", "v0.26.0", "--repository", "owner/team").returncode == 0
    assert installed.versions() == ["0.26.0", "0.27.0"]
    assert run_tool(script, "installed.py", "prune").returncode == 1
    assert installed.changed_files(script) == [] and not list((script / "tools").glob("__pycache__")), "running it leaves nothing in it"


def test_nothing_prunes_by_itself():
    callers = [path for folder in ("hooks", "tools", "status/server", "author") for path in (ROOT / folder).rglob("*.py")
               if "prune(" in path.read_text(encoding="utf-8")]
    assert callers == [ROOT / "tools" / "installed.py"]


# --- the author's update ---

def update(project, plugin, words="", session="session-A"):
    from _plugin import Loaded
    one = Loaded.__new__(Loaded)
    one.root, one.bin, one.plugin = Path(project), Path(project) / "no-bin", plugin
    return one.typed("eet:team-update", words, session=session, plugin=plugin)


def test_the_update_installs_the_release_beside_the_others_and_puts_the_project_on_it(both, tmp_path):
    project = plugin_project(tmp_path)
    installed.switch(project, "0.26.0")
    before = snapshot(project), git(project, "rev-parse", "HEAD")
    refused_, said = update(project, link_of(project), "show")
    assert not refused_ and "The project uses 0.26.0; v0.27.0 is there" in said and "The new thing." in said and "The plugin." not in said
    assert installed.chosen(project) == "0.26.0"
    refused_, said = update(project, link_of(project))
    assert not refused_ and "uses the release 0.27.0 from now on, and no longer 0.26.0" in said
    assert installed.chosen(project) == "0.27.0"
    assert (snapshot(project), git(project, "rev-parse", "HEAD")) == before, "no file of the project, no commit and no pull request"
    assert "which is the newest release" in update(project, link_of(project))[1]


def test_the_update_waits_for_the_author_while_a_role_is_held(both, tmp_path):
    project = plugin_project(tmp_path)
    installed.switch(project, "0.26.0")
    fixtures.hold(project, "session-1", "coordinator", "records")
    refused_, said = update(project, link_of(project))
    assert not refused_ and "The update needs the author; nothing has changed for this project" in said
    assert "coordinator on records is held now" in said and installed.chosen(project) == "0.26.0"


# --- a project that begins with the plugin ---

def setup(project, plugin=None):
    return run_tool(plugin or installed.version_folder("0.27.0"), "deploy.py", "setup", "--project", project)


def test_a_new_project_is_set_up_without_a_file_of_the_team(both, tmp_path):
    project = new_project(tmp_path, "new study")
    done = setup(project)
    assert done.returncode == 0, done.stderr
    files = snapshot(project)
    assert not [path for path in files if path.startswith(".claude/") or "team-ci" in path or path in ("CLAUDE.md", "team/deploy-lock.json")]
    data = json.loads((project / "team/project.json").read_text())
    assert data["record_format"] == 1 and data["guarded"] == ["team/project.json"]
    assert data["delivery"]["checks"] == ["project-tests", "project-integrity"]
    assert {"team/board.md", "team/lessons/all.md", "plan/research-plan.md", "team/models.json"} <= set(files)
    assert teamlib.tracked_installation(project) is None and installed.chosen(project) == "0.27.0"
    assert "CLAUDE_CODE_PLUGIN_DIRS=%s" % link_of(project) in done.stdout and "team-status cli-start" in done.stdout
    assert git(project, "log", "--oneline").count("\n") == 0, "nothing is committed"


PROJECT_CI = (".github/workflows/project-ci.yml", "ci/integrity.py", "ci/integrity.json")


def test_a_new_project_gets_checks_of_its_own_that_name_nothing_of_the_team(both, tmp_path):
    project = new_project(tmp_path)
    done = setup(project)
    for path in PROJECT_CI:
        assert (project / path).read_bytes() == (ROOT / "templates/project-ci" / path).read_bytes(), path
        assert ".claude" not in (project / path).read_text() and "team/" not in (project / path).read_text()
    assert "names no test command yet" in done.stdout
    data = json.loads((project / "team/project.json").read_text())
    assert "ci/**" in data["reserved"]["R1"] and not [path for path in snapshot(project) if "team-ci" in path]


@pytest.mark.parametrize("path", PROJECT_CI)
def test_setup_never_writes_over_a_check_of_the_project(both, tmp_path, path):
    project = new_project(tmp_path, files={path: "mine\n"})
    for _ in range(2):
        assert setup(project).returncode == 0
        git(project, "add", "-A")
        git(project, "commit", "-q", "--allow-empty", "-m", "set up")
        assert (project / path).read_text() == "mine\n"
        assert all((project / other).is_file() for other in PROJECT_CI)


def test_the_workflow_runs_on_the_project_s_own_default_branch(both, tmp_path):
    project = new_project(tmp_path)
    git(project, "branch", "-m", "trunk")
    setup(project)
    import yaml
    assert yaml.safe_load((project / PROJECT_CI[0]).read_text())[True]["push"] == {"branches": ["trunk"]}


def test_a_second_setup_changes_nothing_but_adds_what_the_map_asks_for(both, tmp_path):
    project = new_project(tmp_path, files={".claude/settings.json": '{"permissions": {"deny": ["Read(./mine/**)"]}, "model": "x"}\n',
                                           "plan/research-plan.md": "# mine\n"})
    setup(project)
    assert (project / "plan/research-plan.md").read_text() == "# mine\n"
    data = json.loads((project / "team/project.json").read_text())
    data["sealed"] = ["data/test/**"]
    (project / "team/project.json").write_text(json.dumps(data))
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", "the map")
    before = snapshot(project)
    done = setup(project)
    assert done.returncode == 0 and ".claude/settings.json" in done.stdout
    after = snapshot(project)
    assert {path for path in after if after[path] != before.get(path)} == {".claude/settings.json"}
    settings = json.loads((project / ".claude/settings.json").read_text())
    assert settings["model"] == "x" and settings["permissions"]["deny"][0] == "Read(./mine/**)"
    assert "Read(./data/test/**)" in settings["permissions"]["deny"] and "hooks" not in settings and "env" not in settings
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", "the rules")
    setup(project)
    assert snapshot(project) == after
    done = run_tool(installed.version_folder("0.27.0"), "deploy.py", "status", "--project", project)
    assert done.returncode == 0 and "0.27.0, as a plugin" in done.stdout, done.stdout


def test_setup_keeps_the_release_that_a_project_uses(both, tmp_path):
    project = new_project(tmp_path)
    setup(project, installed.version_folder("0.26.0"))
    assert installed.chosen(project) == "0.26.0"
    assert "0.26.0, as before" in setup(project).stdout and installed.chosen(project) == "0.26.0"
    done = run_tool(installed.version_folder("0.27.0"), "deploy.py", "switch", "--project", project, "--to", "v0.27.0")
    assert done.returncode == 0 and installed.chosen(project) == "0.27.0", done.stderr


# --- one release of the server on a computer ---

def test_no_server_of_another_release_takes_over_while_roles_are_held(loaded, project_list, monkeypatch):
    from status.server import background, build
    stopped = []
    monkeypatch.setattr(background, "stop", lambda: stopped.append(True))
    ours, theirs = {"version": background.version()}, {"version": "0.0.1"}
    fixtures.hold(loaded.own, "session-1", "developer", "S1-T3")
    assert background.give_way(None) is False and background.give_way(ours) is False
    with pytest.raises(build.teamlib.TeamError, match="It is not replaced while roles are held: main: developer on S1-T3"):
        background.give_way(theirs)
    assert stopped == []
    slots.release_all(loaded.root, "the author")
    assert background.give_way(theirs) is True and stopped == [True]


@pytest.fixture
def project_list(request):
    from status.server import web
    name = "loaded" if "loaded" in request.fixturenames else "project"
    web.Projects().save([str(request.getfixturevalue(name).root)])


def test_a_session_uses_no_bus_of_another_release(loaded, monkeypatch, capsys):
    import bus
    home = Path(os.environ["TEAM_STATUS_HOME"])
    home.mkdir(parents=True, exist_ok=True)
    (home / "bridge.secret").write_text("s")
    (home / "server.json").write_text(json.dumps({"pid": os.getpid(), "port": 9, "reach": "local", "version": "0.0.1"}))
    monkeypatch.setenv("EET_PLUGIN", str(ROOT))
    monkeypatch.chdir(loaded.own)
    assert bus.main(["status"]) == 2
    assert "the status server that runs is of the release 0.0.1" in capsys.readouterr().err


def test_the_command_line_starts_a_project_only_with_the_release_it_uses(loaded, capsys):
    from status.server import __main__ as program
    place = installed.project_place(loaded.root)
    place.mkdir(parents=True)
    (place / "current").symlink_to(installed.version_folder("9.9.9"))
    assert program.main(["cli-start", str(loaded.root), "--headless"]) == 2
    assert "uses the release 9.9.9 of the team" in capsys.readouterr().err


def test_the_checks_named_for_a_new_project_are_the_ones_of_its_own_workflow():
    import yaml
    jobs = yaml.safe_load((ROOT / "templates/project-ci/.github/workflows/project-ci.yml").read_text(encoding="utf-8"))["jobs"]
    named = json.loads((ROOT / "templates/project.json").read_text(encoding="utf-8"))["delivery"]["checks"]
    assert named == list(teamlib.DELIVERY_CHECKS) == [job["name"] for job in jobs.values()]
