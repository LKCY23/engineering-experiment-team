"""What is not a role's own: another role's worktree and the main folder (docs/protection.md, Section 5, rules 3 to 5).

Each rule is tried from both sides: the mistake that it refuses, and the ordinary work beside it that it must not.
"""
import os
import sys

import pytest

import fixtures
import spec

sys.path.insert(0, str(spec.ROOT / "tools"))
import teamlib  # noqa: E402


@pytest.fixture
def two(project):
    """Two roles at work, each in its own worktree under the main folder, and a worker of the first."""
    project.write(".gitignore", ".scratch/\n.claude/worktrees/\n")
    project.add_task("S1-T3")
    project.commit("task list")
    project.git("push", "-q", "origin", "main")
    trees = project.root / ".claude/worktrees"
    for name in ("dev", "exp", "agent-a1"):
        project.git("worktree", "add", "-q", "-b", name, trees / name, "origin/main")
    project.dev, project.exp, project.worker = trees / "dev", trees / "exp", trees / "agent-a1"
    fixtures.hold(project.dev, "session-D", "developer", "S1-T3")
    teamlib.write_worker(project.dev, {"agent": "a1", "kind": "developer", "session": "session-D", "role": "developer", "task": "S1-T3",
                                       "folder": str(project.dev), "worktree": str(project.worker), "branch": "agent-a1",
                                       "from": "dev", "on_branch": True, "runs": 1})
    return project


def bash(project, command, session="session-D", cwd=None, **fields):
    command = command.format(dev=project.dev, exp=project.exp, main=project.root, worker=project.worker)
    return project.hook("command_guard.py", dict({"tool_name": "Bash", "tool_input": {"command": command}, "session_id": session},
                                                 **fields), cwd=cwd or project.dev)


def edit(project, path, session="session-D", cwd=None, **fields):
    return project.hook("write_guard.py", dict({"tool_name": "Edit", "tool_input": {"file_path": str(path)}, "session_id": session},
                                               **fields), cwd=cwd or project.dev)


def allowed(done):
    assert done.returncode == 0, done.stderr
    return True


def refused(done, *said):
    assert done.returncode == 2, "allowed, but must be refused"
    for words in said:
        assert words in done.stderr, done.stderr
    return True


# --- rule 3: edits ---

def test_a_role_edits_project_files_only_in_its_own_worktree(two):
    assert allowed(edit(two, two.dev / "src/model.py"))
    said = "A role edits project files only in its own worktree"
    assert refused(edit(two, two.exp / "src/model.py"), said, "which is not your worktree", "role.py set <role> <task>")
    assert refused(edit(two, two.root / "src/model.py"), said, "which is the main folder")
    assert refused(edit(two, two.exp / ".scratch/notes.md"), said)


def test_a_role_edits_in_the_worktree_of_its_own_worker(two):
    assert allowed(edit(two, two.worker / "src/model.py"))


def test_a_worker_of_an_earlier_session_belongs_to_the_worktree(two):
    """After `/clear` the session has another id, and `check.py --workers` still lists the worker."""
    fixtures.hold(two.dev, "session-after-clear", "developer", "S1-T3")
    assert allowed(edit(two, two.worker / "src/model.py", session="session-after-clear"))
    assert allowed(bash(two, "git -C {worker} checkout -- . && git worktree remove {worker}", session="session-after-clear"))


def test_a_worker_is_held_as_before(two):
    worker = {"agent_id": "a1", "agent_type": "developer", "cwd": str(two.worker)}
    assert allowed(edit(two, two.worker / "src/model.py", **worker))
    assert allowed(edit(two, two.dev / ".scratch/notes.md", **worker))
    assert refused(edit(two, two.dev / "src/model.py", **worker), "a worker changes no file of the project in its session's folder")
    assert refused(edit(two, two.exp / "src/model.py", **worker), "lies in another worktree")


def test_a_file_outside_the_project_is_not_judged(two, tmp_path):
    for path in ("/private/tmp/claude/scratchpad/notes.md", os.path.expanduser("~/Library/Application Support/Claude/side-session-notes/a.md"),
                 tmp_path / "elsewhere/x.md"):
        assert allowed(edit(two, path)), "a role's notes and temporary files: a third of its edits"


def test_a_session_without_a_role_is_held_by_neither_rule(two):
    for path in (two.root / "src/model.py", two.exp / "src/model.py"):
        assert allowed(edit(two, path, session="the author's"))
    for command in ("git -C {exp} reset --hard", "git -C {main} pull", "git worktree remove --force {exp}"):
        assert allowed(bash(two, command, session="the author's"))


# --- rule 4: git ---

@pytest.mark.parametrize("command", [
    "git -C {exp} reset --hard", "git -C {exp} clean -fd", "git -C {exp} stash", "git -C {exp} commit -am x", "git -C {exp}/src restore model.py",
    "cd {exp} && git checkout -- .", "cd {exp}; git reset --hard", "cd {exp} && git status; git commit -am x", "(cd {exp} && git reset --hard)",
    "(cd {exp}&&git commit -am x)", "bash -c \"cd {exp} && git commit -am x\"", "bash <<'EOF'\ncd {exp}\ngit reset --hard\nEOF",
    "git --work-tree={exp} restore .", "git --work-tree {exp} checkout -- .", "git --work-tree={exp} --git-dir={dev}/.git add -A",
])
def test_no_role_changes_another_role_s_worktree(two, command):
    assert refused(bash(two, command), "which is not your worktree", "reading there is open")


@pytest.mark.parametrize("command", [
    "git -C {main} switch -c x", "git -C {main} merge origin/main", "git -C {main} pull", "cd {main} && git commit -am x",
    "git --git-dir {main}/.git reset", "git --work-tree={dev} --git-dir={main}/.git commit -m x",
])
def test_no_role_changes_the_main_folder(two, command):
    assert refused(bash(two, command), "which is the main folder")


@pytest.mark.parametrize("command", [
    "git worktree remove {exp}", "git worktree remove exp", "git worktree move {exp} /tmp/elsewhere", "cd {main} && git worktree remove {exp}",
])
def test_no_role_takes_another_worktree_away(two, command):
    """git removes a clean worktree under the session that works in it."""
    assert refused(bash(two, command), "would take away", "only the worktrees of its own workers")


@pytest.mark.parametrize("command", ["git worktree remove --force {exp}", "git worktree remove -f {worker}", "git worktree remove {dev} --force"])
def test_no_role_removes_a_worktree_with_force(two, command):
    assert refused(bash(two, command), "throws unsaved work away")


@pytest.mark.parametrize("command", [
    "git -C {exp} status -sb", "git -C {main} log -1", "git -C {exp} diff", "git -C {exp} stash list", "git worktree list", "git worktree prune",
    "git -C {exp} --no-optional-locks status --porcelain", "git -C {exp} rev-parse HEAD", "cd {exp} && git status && git log -1",
])
def test_reading_is_open_everywhere(two, command):
    assert allowed(bash(two, command))


@pytest.mark.parametrize("command", [
    "git add -A && git commit -m x", "git fetch -q && git merge -q origin/main", "git stash", "git reset --soft HEAD~1",
    "git switch -c t --track origin/main; echo $?", "git push -u origin HEAD:x 2>&1 | tail -1", "cd src && git add model.py && git commit -m x",
    "git worktree add .scratch/w -b w", "git worktree remove .scratch/w", "git -C .scratch/w commit -m x", "git branch -D s1/t1-core",
    "git init .scratch/r && git -C .scratch/r commit --allow-empty -m x", "git -C /tmp status", "git -C {dev} commit -m x",
    "git worktree remove {worker}", "git worktree remove agent-a1", "git -C {worker} checkout -- .", "git merge agent-a1",
])
def test_a_role_s_own_work_is_never_refused(two, command):
    assert allowed(bash(two, command))


# --- how a command is read: where its text does not tell where it acts, nothing is refused ---

@pytest.mark.parametrize("command", [
    "(cd {exp} && git status -sb) && git commit -m x", "(cd {exp}&&git status)&&git commit -m x", "cd {exp} && git log -1; cd - && git commit -m x",
    "bash -c \"cd {exp} && git status\" && git commit -m x", "X=$(cd {exp} && git rev-parse HEAD); git commit -m x",
    "X=\"$(cd {exp} && git rev-parse HEAD)\"; git commit -m x", "pushd {exp} && pushd {main} && git status && popd && popd && git commit -m x",
    "cd {exp} && git log -1 && cd \"$OLDPWD\" && git commit -m x", "cd {exp} && git log -1 && cd \"$CLAUDE_PROJECT_DIR\" && git commit -m x",
    "cd {exp} && git log -1 && cd -P {dev} && git commit -m x", "D=$(pwd); cd {exp} && git log -1; cd \"$D\" && git commit -m x",
    "(cd {exp} && grep -n \"(\" foo.py) && git commit -m x", "(cd {exp} && grep -n \\( foo.py) && git commit -m x",
    "(case $x in a) echo hi ;; esac; cd {exp} && git status) && git commit -m x", "true || cd {exp}; git commit -m x",
    "[ -d nope ] && cd {exp}; git commit -m x", "cd {main}/.claude/worktrees/gone 2>/dev/null; git commit -m x", "cd {exp} | cat; git commit -m x",
    "if cd {exp}; then git status; cd - >/dev/null; fi; git commit -m x", "cd {exp}; {{ cd {dev}; }}; git commit -m x",
    "cd {exp}; eval 'cd {dev}'; git commit -m x", "case x in a) git commit -m x;; esac", "f() {{ git commit -m x; }}; f",
    "cat <<< 'cd {exp}'; git commit -m x", "git -C \"$W\" commit -m x", "cd \"$W\" && git commit -m x", "(cd src; ls); git add -A && git commit -m x",
    "git commit -m 'a; cd {exp}; git reset --hard'",
])
def test_work_at_home_is_not_refused_for_what_was_read_elsewhere(two, command):
    assert allowed(bash(two, command))


@pytest.mark.parametrize("command", [
    "cat > .scratch/n.md <<'EOF'\ncd {main}\ngit merge origin/main\ngit push origin HEAD:main\nEOF\ngit commit -m x",
    "cat > .scratch/n.md <<\\EOF\ngit push origin HEAD:main\nEOF\ngit commit -m x", "cat > .scratch/n.md <<-EOF\n\tgit push origin HEAD:main\n\tEOF\ngit status",
    "cat > .scratch/n.md <<'EOF'\n  EOF\ngit push origin HEAD:main\nEOF\ngit commit -m x",
    "cat <<A <<'B' > .scratch/n\ngit push origin HEAD:main\nA\ngit -C {exp} reset --hard\nB\ngit commit -m x",
])
def test_the_text_of_a_here_document_is_no_command(two, command):
    assert allowed(bash(two, command))


def test_a_here_document_that_a_shell_reads_is_one(two):
    for command in ("bash <<EOF\ngit push origin HEAD:main\nEOF", "cat <<EOF | sh\ngit push origin HEAD:main\nEOF",
                    "bash <<-EOF\n\tgit push origin HEAD:main\n\tEOF"):
        assert refused(bash(two, command), "nothing is pushed to the default branch")


def test_the_record_folders_are_not_named_in_a_here_document_either(two):
    assert refused(bash(two, "python3 - <<'EOF'\nopen('{main}/.git/team-author/mode.json', 'w')\nEOF"), "holds what the author typed")


def test_a_comment_ends_with_its_line(two):
    """It hid everything behind it from the guard."""
    assert refused(bash(two, "# push it\ngit push origin HEAD:main"), "nothing is pushed to the default branch")
    assert refused(bash(two, "git status # look\ngit push --force origin dev"), "--force` is never run")
    assert allowed(bash(two, "git status # git push origin HEAD:main\ngit log -1"))
    assert allowed(bash(two, "gh pr comment 5 --body '#5 is done'"))


def test_a_cd_with_a_full_path_makes_the_guard_sure_again(two):
    assert refused(bash(two, "(cd src; ls); cd {exp} && git reset --hard"), "which is not your worktree")
    assert allowed(bash(two, "(cd {exp}; ls); cd {dev} && git commit -m x"))


# --- role.py set records the worktree it stands in ---

@pytest.mark.parametrize("command", [
    "cd {exp} && python3 .claude/team/role.py set coordinator records", "(cd {exp} && python3 .claude/team/role.py set coordinator records)",
    "cd {exp} && python3 .claude/team/role.py set coordinator records && cd -",
])
def test_the_role_is_recorded_for_the_worktree_that_the_command_stands_in(two, command):
    assert allowed(bash(two, command, session="session-M"))
    assert os.path.realpath(teamlib.read_marker(two.dev, "session-M")["folder"]) == os.path.realpath(two.exp)
    assert allowed(bash(two, "git commit -am x", session="session-M", cwd=two.exp))


# --- rule 5b: an entry of the project's lists counts where it is run ---

@pytest.fixture
def never(two):
    for tree in (two.root, two.dev):
        two.set_map(cwd=tree, commands={"launch": [], "never": ["ssh", "tools/remote.sh", "sdk/init_license.py", "pip install"]})
    return two


@pytest.mark.parametrize("command", [
    "grep -n ssh plan.md", "git log --grep ssh", "git commit -m 'ssh'", "cat tools/remote.sh", "git diff -- tools/remote.sh", "echo ssh",
    "sed -n 1,5p tools/remote.sh", "git add tools/remote.sh", "ls -la tools/remote.sh", "cat > .scratch/a <<'EOF'\nssh host\nEOF",
])
def test_reading_or_naming_an_entry_of_the_never_list_is_free(never, command):
    assert allowed(bash(never, command))


@pytest.mark.parametrize("command", [
    "ssh host true", "/usr/bin/ssh host", "ls | xargs ssh host", "tools/remote.sh push", "./tools/remote.sh push", "bash tools/remote.sh push",
    "uv run python sdk/init_license.py", "python3 sdk/init_license.py", "bash -c 'ssh host true'", "FOO=1 ssh host", "time ssh host",
    "(ssh host true)", "timeout 300 ssh host", "caffeinate -i tools/remote.sh run", "conda run -n x python3 sdk/init_license.py",
    "env -u VAR ssh host", "nohup tools/remote.sh run &", "uv pip install x", "python3 -m pip install x",
])
def test_running_an_entry_of_the_never_list_is_refused(never, command):
    assert refused(bash(never, command), "never run")
