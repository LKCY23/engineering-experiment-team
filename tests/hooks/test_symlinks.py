"""A path that runs through a symbolic link has two names: the one that was written, and the one of
the file it leads to. The guards judge both (teamlib.places), so a link is neither a way around a
rule nor a reason for a guard to fail.

Found on 28 Nov 2026: a project reached through a linked folder made the write guard fail, and a
link inside the project that led to sealed data was read as if it were open.
"""
import os
import sys
from pathlib import Path

import pytest

import spec

sys.path.insert(0, str(spec.ROOT / "tools"))
import teamlib  # noqa: E402


def write_call(project, path, session="session-1"):
    """An edit of a file, named by an absolute path exactly as given."""
    payload = {"tool_name": "Edit", "tool_input": {"file_path": str(path)}, "session_id": session}
    return project.hook("write_guard.py", payload)


def read_call(project, tool, **tool_input):
    return project.hook("sealed_guard.py", {"tool_name": tool, "tool_input": tool_input})


def allowed(done):
    assert done.returncode == 0, done.stderr
    return True


def refused(done, *said):
    assert done.returncode == 2, "allowed, but must be refused"
    assert "could not decide" not in done.stderr, "refused for a rule, not because the guard failed: " + done.stderr
    for words in said:
        assert words in done.stderr, done.stderr
    return True


@pytest.fixture
def linked(project):
    """The project, also reachable through a linked folder beside it, with sealed data in it."""
    project.set_map(sealed=["data/test/**"])
    project.write("data/test/day1.csv", "x\n")
    project.write("data/train/day1.csv", "x\n")
    project.write("README.md", "A project.\n")
    project.link = project.base / "link-to-project"
    os.symlink(project.root, project.link)
    return project


# --- teamlib.places ---


def test_a_plain_path_has_one_place(linked):
    assert teamlib.places(linked.root / "src/model.py") == [(linked.root, "src/model.py")]
    assert teamlib.places(linked.root / "src/not-there-yet/new.py") == [(linked.root, "src/not-there-yet/new.py")]
    assert teamlib.places(linked.root) == [(linked.root, ".")]


def test_a_path_outside_every_project_has_none(linked, tmp_path):
    assert teamlib.places(tmp_path / "elsewhere.txt") == []


def test_a_project_reached_through_a_link_is_one_place_under_one_name(linked):
    found = teamlib.places(linked.link / "src/model.py")
    assert found == [(linked.link, "src/model.py")], "the same project and the same name: judged once"


def test_a_link_inside_the_project_gives_the_path_two_names(linked):
    os.symlink(linked.root / "data/test", linked.root / "data/shortcut")
    found = teamlib.places(linked.root / "data/shortcut/day1.csv")
    assert [name for _, name in found] == ["data/shortcut/day1.csv", "data/test/day1.csv"]


def test_a_link_into_another_project_gives_the_path_a_place_in_each(linked):
    tree = linked.worktree("wt", "s1/t9-work")
    os.symlink(linked.root / "data", tree / "data")
    found = teamlib.places(tree / "data/test/day1.csv")
    assert found == [(tree, "data/test/day1.csv"), (Path(os.path.realpath(linked.root)), "data/test/day1.csv")]


# --- a project reached through a linked folder ---


def test_through_a_linked_folder_a_session_outside_the_team_edits_what_it_could_edit_directly(linked):
    assert allowed(write_call(linked, linked.root / "README.md"))
    assert allowed(write_call(linked, linked.link / "README.md")), "the guard must not fail on the link"


def test_through_a_linked_folder_the_team_s_files_are_as_closed_as_ever(linked):
    assert refused(write_call(linked, linked.link / ".claude/agents/developer.md"), "one of the team's deployed files")
    assert refused(write_call(linked, linked.link / "team/project.json"), "the project map")


def test_through_a_linked_folder_sealed_data_is_as_sealed_as_ever(linked):
    assert refused(read_call(linked, "Read", file_path=str(linked.link / "data/test/day1.csv")), "may not be read")
    assert refused(read_call(linked, "Grep", pattern="x", path=str(linked.link / "data")), "sealed")
    assert allowed(read_call(linked, "Read", file_path=str(linked.link / "data/train/day1.csv")))


def test_through_a_linked_folder_a_role_keeps_its_own_folders(linked):
    teamlib.write_marker(linked.root, "session-1", "developer", "S1-T3")
    assert allowed(write_call(linked, linked.link / "src/model.py"))
    assert refused(write_call(linked, linked.link / "configs/e1.toml"), "outside what the developer may write")


# --- a link inside the project ---


def test_a_link_to_sealed_data_does_not_open_it(linked):
    os.symlink(linked.root / "data/test", linked.root / "data/shortcut")
    assert refused(read_call(linked, "Read", file_path=str(linked.root / "data/shortcut/day1.csv")),
                   "data/test/day1.csv may not be read")
    assert refused(read_call(linked, "Grep", pattern="x", path=str(linked.root / "data/shortcut")), "may not be searched")


def test_a_link_to_a_sealed_file_does_not_open_it(linked):
    linked.set_map(sealed=["data/heldout.csv"])
    linked.write("data/heldout.csv", "x\n")
    os.symlink(linked.root / "data/heldout.csv", linked.root / "notes.csv")
    assert refused(read_call(linked, "Read", file_path=str(linked.root / "notes.csv")), "data/heldout.csv may not be read")


def test_a_link_to_the_team_s_files_does_not_make_them_editable(linked):
    os.symlink(linked.root / ".claude/agents", linked.root / "notes")
    assert refused(write_call(linked, linked.root / "notes/developer.md"),
                   ".claude/agents/developer.md is one of the team's deployed files")


def test_a_link_out_of_a_role_s_folder_does_not_widen_what_the_role_may_write(linked):
    teamlib.write_marker(linked.root, "session-1", "developer", "S1-T3")
    os.symlink(linked.root / "configs", linked.root / "src/settings")
    assert refused(write_call(linked, linked.root / "src/settings/e1.toml"),
                   "configs/e1.toml is outside what the developer may write")
    assert allowed(write_call(linked, linked.root / "src/model.py"))


# --- a worktree whose data is linked from the main folder ---


@pytest.fixture
def worktree(linked):
    """A worktree set up as a project's set-up command does it: its data folder is a link."""
    tree = linked.worktree("wt", "s1/t9-work")
    linked.set_map(tree, sealed=["data/test/**"])
    os.symlink(linked.root / "data", tree / "data")
    return tree


def test_in_a_worktree_with_linked_data_the_sealed_data_stays_sealed(linked, worktree):
    done = linked.hook("sealed_guard.py", {"tool_name": "Read", "tool_input": {"file_path": str(worktree / "data/test/day1.csv")}},
                       cwd=worktree)
    assert refused(done, "data/test/day1.csv may not be read")


def test_in_a_worktree_with_linked_data_the_open_data_is_read_and_the_guard_does_not_fail(linked, worktree):
    done = linked.hook("sealed_guard.py", {"tool_name": "Read", "tool_input": {"file_path": str(worktree / "data/train/day1.csv")}},
                       cwd=worktree)
    assert allowed(done)
    done = linked.hook("write_guard.py", {"tool_name": "Write", "tool_input": {"file_path": str(worktree / "data/train/new.csv")}},
                       cwd=worktree)
    assert allowed(done), "a session outside the team; the write guard must not fail on the link"


def test_a_worktree_cannot_open_sealed_data_by_unsealing_it_in_its_own_map(linked, worktree):
    """The linked data belongs to the main folder too, and the main folder's map still seals it."""
    linked.set_map(worktree, sealed=[])
    done = linked.hook("sealed_guard.py", {"tool_name": "Read", "tool_input": {"file_path": str(worktree / "data/test/day1.csv")}},
                       cwd=worktree)
    assert refused(done, "may not be read")


def test_a_command_run_from_a_linked_folder_is_judged_like_any_other(linked):
    done = linked.hook("sealed_guard.py", {"tool_name": "Bash", "tool_input": {"command": "cat data/test/day1.csv"}},
                       cwd=linked.link)
    assert refused(done, "the command names data/test")
    done = linked.hook("sealed_guard.py", {"tool_name": "Bash", "tool_input": {"command": "ls src"}}, cwd=linked.link)
    assert allowed(done)


# --- a shell command that names a link ---


def shell(project, command, cwd=None):
    return project.hook("sealed_guard.py", {"tool_name": "Bash", "tool_input": {"command": command}}, cwd=cwd)


@pytest.fixture
def shortcut(linked):
    os.symlink(linked.root / "data/test", linked.root / "data/shortcut")
    os.symlink(linked.root / "data/test/day1.csv", linked.root / "notes.csv")
    return linked


@pytest.mark.parametrize("command", [
    "cat data/shortcut/day1.csv",
    "ls data/shortcut",
    "head -n 5 notes.csv",
    "python analyse.py --input=data/shortcut/day1.csv",
    "wc -l < notes.csv",
    "cat 'data/shortcut/day1.csv' | sort",
    "cp data/shortcut/*.csv /tmp/",
    "cd data && cat shortcut/day1.csv",
])
def test_a_command_that_names_a_link_to_sealed_data_is_refused(shortcut, command):
    done = shell(shortcut, command)
    assert refused(done, "which is or leads to data/test", "sealed by the project map")


def test_a_command_run_from_inside_a_folder_names_the_link_as_the_shell_would_find_it(shortcut):
    assert refused(shell(shortcut, "cat shortcut/day1.csv", cwd=shortcut.root / "data"), "leads to data/test/day1.csv")


@pytest.mark.parametrize("command", [
    "cat data/train/day1.csv",
    "ls data",
    "python -m pytest tests",
    "grep -rn shortcut src",
    "echo 'the shortcut is gone' > README.md",
    "git status --short",
    "cat data/missing/day1.csv",
])
def test_a_command_that_names_no_sealed_path_is_allowed_as_before(shortcut, command):
    assert allowed(shell(shortcut, command))


def test_a_link_to_open_data_is_no_reason_to_refuse(linked):
    os.symlink(linked.root / "data/train", linked.root / "data/latest")
    assert allowed(shell(linked, "cat data/latest/day1.csv"))


def test_a_command_with_quotes_that_do_not_close_is_still_read(shortcut):
    assert refused(shell(shortcut, "cat data/shortcut/day1.csv 'unclosed"), "leads to data/test")

