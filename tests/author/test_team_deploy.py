"""The author's command `team-deploy`: what it does after the merge, and that no project receives it (docs/deployment.md, Section 9)."""
import json
import os
import re
import subprocess
import sys

import pytest

import spec

FOLDER = spec.ROOT / "author" / "skills" / "team-deploy"
SCRIPT = FOLDER / "after_merge.py"


def git(folder, *args):
    who = ["-c", "user.name=A Test", "-c", "user.email=test@example.invalid"]  # a runner has none of its own
    return subprocess.run(["git", "-C", str(folder)] + who + list(args), check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def project(tmp_path):
    """A main folder whose name has a space, one commit behind what was merged on its remote."""
    remote, main, other = tmp_path / "remote.git", tmp_path / "a study", tmp_path / "other"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remote)], check=True)
    subprocess.run(["git", "clone", "-q", str(remote), str(main)], check=True, capture_output=True)
    git(main, "switch", "-q", "-c", "main")
    (main / "plan.md").write_text("one\n", encoding="utf-8")
    git(main, "add", "-A")
    git(main, "commit", "-q", "-m", "one")
    git(main, "push", "-q", "-u", "origin", "main")
    subprocess.run(["git", "clone", "-q", str(remote), str(other)], check=True, capture_output=True)
    (other / "team.md").write_text("the team\n", encoding="utf-8")
    git(other, "add", "-A")
    git(other, "commit", "-q", "-m", "Team: install")
    git(other, "push", "-q", "origin", "main")
    return main


def after_merge(project, *states, args=("--no-dashboard",), home=None):
    """Run the script with a `gh` that gives these states, one at each look; "" is GitHub not answering."""
    tools = project.parent / "bin"
    tools.mkdir(exist_ok=True)
    answers = tools / "answers"
    answers.write_text("\n".join(states) + "\n", encoding="utf-8")
    (tools / "gh").write_text("#!%s\nimport pathlib, sys\np = pathlib.Path(%r)\nlines = p.read_text().split('\\n')[:-1]\n"
                              "state = lines[0]\np.write_text('\\n'.join(lines[1:] or lines) + '\\n')\n"
                              "sys.exit(1) if not state else print('{\"state\": \"%%s\", \"baseRefName\": \"main\"}' %% state)\n"
                              % (sys.executable, str(answers)), encoding="utf-8")
    (tools / "gh").chmod(0o755)
    env = dict(os.environ, PATH="%s%s%s" % (tools, os.pathsep, os.environ["PATH"]), TEAM_STATUS_HOME=str(home or project.parent / "home"))
    done = subprocess.run([sys.executable, str(SCRIPT), str(project), "7", "--every", "0.05"] + list(args), capture_output=True, text=True, env=env)
    return done.returncode, done.stdout + done.stderr


def test_it_waits_for_the_merge_and_brings_the_folder_up_to_date(project):
    code, output = after_merge(project, "OPEN", "", "OPEN", "MERGED", args=("--no-dashboard", "--wait", "30"))
    assert code == 0, output
    assert (project / "team.md").is_file() and "is up to date" in output
    assert git(project, "rev-parse", "HEAD") == git(project, "rev-parse", "origin/main"), "the roles compare the folder with this"
    code, output = after_merge(project, "MERGED")
    assert code == 0 and "is up to date" in output, "a second run finds nothing to do"


@pytest.mark.parametrize("state, code, words", [("OPEN", 3, "not merged yet"), ("CLOSED", 4, "closed without a merge"), ("", 3, "not merged yet")])
def test_without_a_merge_nothing_is_changed(project, state, code, words):
    before = git(project, "rev-parse", "HEAD")
    found, output = after_merge(project, state)
    assert found == code and words in output
    assert git(project, "rev-parse", "HEAD") == before and not (project / "team.md").exists()


def test_a_folder_on_another_branch_is_not_switched(project):
    git(project, "switch", "-q", "-c", "the-author-s-work")
    code, output = after_merge(project, "MERGED")
    assert code == 5 and "the-author-s-work" in output and "Nothing was changed" in output
    assert git(project, "symbolic-ref", "--short", "HEAD") == "the-author-s-work" and not (project / "team.md").exists()


def test_a_commit_or_a_file_of_the_author_in_the_way_is_left_alone(project):
    (project / "team.md").write_text("the author's own\n", encoding="utf-8")
    code, output = after_merge(project, "MERGED")
    assert code == 5 and "in the way" in output
    assert (project / "team.md").read_text(encoding="utf-8") == "the author's own\n"
    (project / "team.md").unlink()
    (project / "plan.md").write_text("two\n", encoding="utf-8")
    git(project, "commit", "-q", "-am", "a commit of the author's")
    before = git(project, "rev-parse", "HEAD")
    code, output = after_merge(project, "MERGED")
    assert code == 5 and git(project, "rev-parse", "HEAD") == before


def test_uncommitted_work_that_is_not_in_the_way_stays_as_it_is(project):
    (project / "plan.md").write_text("not committed\n", encoding="utf-8")
    code, output = after_merge(project, "MERGED")
    assert code == 0, output
    assert (project / "plan.md").read_text(encoding="utf-8") == "not committed\n" and (project / "team.md").is_file()


def test_it_is_started_from_any_worktree_and_names_those_that_are_behind(project):
    tree = project / ".claude" / "worktrees" / "w1"
    git(project, "worktree", "add", "-q", "-b", "s1/t1", str(tree))
    code, output = after_merge(tree, "MERGED")
    assert code == 0 and (project / "team.md").is_file(), output
    assert re.search(r"behind: .*w1", output)


def test_the_status_page_is_connected_once_the_project_holds_the_team(project):
    code, output = after_merge(project, "MERGED", args=())
    assert code == 0 and "could not be connected" in output, "no project map: the folder is up to date all the same"
    (project / "team").mkdir()
    (project / "team" / "project.json").write_text((spec.ROOT / "templates" / "project.json").read_text(encoding="utf-8"), encoding="utf-8")
    home = project.parent / "home"
    code, output = after_merge(project, "MERGED", args=(), home=home)
    assert code == 0 and "now shows this project" in output, output
    assert json.loads((home / "projects.json").read_text(encoding="utf-8")) == [str(project.resolve())]
    assert (project / ".git" / "team-status").is_dir()
    assert "already shows" in after_merge(project, "MERGED", args=(), home=home)[1]


def test_only_the_author_starts_the_command_and_no_project_receives_it():
    text = (FOLDER / "SKILL.md").read_text(encoding="utf-8")
    header = text.split("---")[1]
    assert "\nname: team-deploy\n" in header and "\ndisable-model-invocation: true\n" in header
    assert not (spec.ROOT / "skills" / "team-deploy").exists(), "everything under skills/ is copied into projects"


def test_the_command_keeps_its_session_out_of_the_project():
    text = (FOLDER / "SKILL.md").read_text(encoding="utf-8")
    assert "never `cd` into `PROJECT` or the worktree" in text
    assert not re.search(r"(?m)^\s*cd ", text), "a command block that changes the session's folder"


def test_the_command_says_what_the_author_needs_at_a_stop():
    text = (FOLDER / "SKILL.md").read_text(encoding="utf-8")
    for words in ("which of the steps below is done and which is now", "what happens on a yes", "One question at a time",
                  "only once the author has approved it", "This session's folder lies in `PROJECT`", "begins with `records/`",
                  "do not exist yet"):
        assert words in text, words


def test_what_the_command_names_exists():
    text = (FOLDER / "SKILL.md").read_text(encoding="utf-8")
    script = (spec.ROOT / "tools" / "deploy.py").read_text(encoding="utf-8")
    for command in ("plan", "install", "update", "status"):
        assert '"%s"' % command in script
    for path in re.findall(r"`(docs/[a-z-]+\.md)`", text):
        assert (spec.ROOT / path).is_file(), path
    assert re.search(r"^## 4\. The project map", (spec.ROOT / "docs/deployment.md").read_text(encoding="utf-8"), re.M)
    assert re.search(r"^### 13\.6 Repository settings", (spec.ROOT / "docs/task-workflow.md").read_text(encoding="utf-8"), re.M)
    wanted = set(json.loads((spec.ROOT / "templates/project.json").read_text(encoding="utf-8")))
    named = set(re.findall(r"`([a-z_]+)(?:\.[a-z]+)?`", text[text.index("## 4."):text.index("## 5.")]))
    assert {"paths", "writes", "sealed", "guarded", "reserved", "ci_tests", "commands", "setup"} <= named & wanted
