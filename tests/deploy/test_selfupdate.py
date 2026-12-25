"""`/team-update`: a project updates itself to a published release, without the folder the team is developed in (docs/deployment.md, Section 8)."""
import io
import json
import shutil
import sys
import tarfile
import time

import pytest

import fixtures
import spec
from github import GREEN, FakeGitHub

from _installed import Installed
from _team import Team, git

sys.path.insert(0, str(spec.ROOT / "tools"))
import authorlib  # noqa: E402
import teamlib  # noqa: E402

CHANGES = "# Changelog\n\n## 0.2.0, today\n\nThe new thing.\n\n## 0.1.0, before\n\nThe first.\n"


class Place:
    """A project with release 0.1.0, a team repository on "GitHub" that has published 0.2.0, and a home of its own."""

    def __init__(self, base):
        self.base = base
        self.team = Team(base)
        for name in ("author", "status"):
            shutil.copytree(spec.ROOT / name, self.team.root / name, ignore=shutil.ignore_patterns("__pycache__", "node_modules", "dist"))
        git(self.team.root, "add", "-A")
        git(self.team.root, "commit", "-q", "-m", "the author's part")
        git(self.team.root, "tag", "-f", "v0.1.0")
        self.project = Installed(base / "a study", self.team)
        self.release("0.2.0")
        self.home = base / "home"
        (self.home / ".claude" / "skills").mkdir(parents=True)
        self.copy = base / "share" / "the team"
        self.gh()

    def release(self, version, **changes):
        self.team.release(version, dict({"CHANGELOG.md": CHANGES, "skills/team-review-card/SKILL.md":
                                         self.team.read("skills/team-review-card/SKILL.md") + "\nA line of %s.\n" % version}, **changes))

    def gh(self, latest="v0.2.0", checks=None, **answers):
        """GitHub: the team's releases as fixed answers, and the project's pull requests as they are."""
        if not hasattr(self, "hub"):
            self.hub = FakeGitHub(self.project)
            self.hub.opens(statusCheckRollup=GREEN)
        self.hub.answer(**dict({"api repos/owner/team/releases/latest": latest + "\n", "release download": [1, ""]}, **answers))
        if checks is not None:
            self.hub.opens(statusCheckRollup=checks)

    def env(self, **more):
        return dict({"HOME": str(self.home), "TEAM_INSTALLED": str(self.copy), "TEAM_SOURCE": str(self.team.root),
                     "TEAM_DEPLOY_WAIT": "0", "TEAM_STATUS_HOME": str(self.base / "status"), "GIT_CONFIG_GLOBAL": "/dev/null"}, **more)

    def update(self, words="", session="session-A", **env):
        payload = {"hook_event_name": "UserPromptExpansion", "expansion_type": "slash_command", "command_name": "team-update",
                   "command_args": words, "command_source": "projectSettings", "session_id": session, "permission_mode": "auto"}
        return self.project.hook("author_command.py", payload, env=self.env(**env))

    def said(self, *args, **more):
        done = self.update(*args, **more)
        assert done.returncode == 0, done.stderr
        return json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"]

    def refused(self, *args, **more):
        done = self.update(*args, **more)
        assert done.returncode == 2, done.stdout
        return done.stderr

    @property
    def worktree(self):
        return self.copy.with_name(self.copy.name + ".work") / "main 0.2.0"

    def calls(self, start):
        return [call for call in self.project.gh_calls() if call.startswith(start)]


@pytest.fixture
def place(tmp_path):
    return Place(tmp_path)


def test_one_command_goes_the_whole_way(place):
    before = git(place.project.root, "status", "--porcelain"), git(place.project.root, "rev-parse", "HEAD")
    text = place.said()
    assert "Update from 0.1.0 to 0.2.0: PR 7" in text and "11 of 11 passed" in text and "PR 7: merged" in text, text
    assert json.loads((place.worktree / "team" / "deploy-lock.json").read_text())["team_version"] == "0.2.0"
    assert "A line of 0.2.0." in (place.worktree / ".claude/skills/team-review-card/SKILL.md").read_text()
    assert "refs/pull/7/head" in git(place.project.root, "ls-remote", "origin")
    commit = git(place.worktree, "rev-parse", "HEAD")
    call, = place.calls("pr merge")
    assert call.startswith("pr merge 7 --squash --match-head-commit " + commit) and "--auto" not in call
    assert before == (git(place.project.root, "status", "--porcelain"), git(place.project.root, "rev-parse", "HEAD")), \
        "the project's folder is not touched before the merge"
    assert "The new thing." in (place.project.base / "gh.log").read_text() and "The first." not in (place.project.base / "gh.log").read_text()


def test_it_never_uses_the_folder_the_team_is_developed_in(place):
    (place.team.root / "tools" / "selfupdate.py").write_text("raise SystemExit('the working folder was used')\n")
    (place.team.root / "VERSION").write_text("9.9.9\n")
    assert "PR 7: merged" in place.said()
    assert (place.copy / "VERSION").read_text().strip() == "0.2.0"


def test_the_copy_is_fetched_once_and_then_brought_to_each_release(place):
    place.said()
    assert (place.copy / ".git" / "team-release").read_text().strip() == "v0.2.0"
    place.release("0.3.0")
    place.gh(latest="v0.3.0")
    text = place.said()
    assert "to 0.3.0" in text and (place.copy / "VERSION").read_text().strip() == "0.3.0"


@pytest.mark.parametrize("words, why", [("0.9.9", "is not among the tags"), ("now", "takes nothing"), ("v0.1.0 v0.2.0", "takes nothing")])
def test_what_is_no_published_release_is_refused(place, words, why):
    assert why in place.refused(words) and not place.worktree.exists()


def test_a_tag_outside_the_default_branch_is_not_used(place):
    git(place.team.root, "switch", "-q", "-c", "side")
    place.release("0.2.1")
    git(place.team.root, "switch", "-q", "main")
    assert "does not lie on the default branch" in place.refused("0.2.1")


def test_a_copy_that_somebody_changed_or_of_another_repository_is_not_used(place):
    place.said("show")
    (place.copy / "tools" / "selfupdate.py").write_text("print('mine')\n")
    assert "somebody changed files in the installed copy" in place.refused()
    git(place.copy, "checkout", "-q", "--", ".")
    git(place.copy, "remote", "set-url", "origin", "https://example.invalid/other.git")
    assert "is a copy of https://example.invalid/other.git" in place.refused()


def test_show_tells_what_is_new_and_changes_nothing(place):
    text = place.said("show")
    assert "The project holds 0.1.0; v0.2.0 is there" in text and "The new thing." in text
    assert not place.worktree.exists() and place.calls("pr create") == []


def test_the_newest_release_and_an_older_one(place):
    place.gh(latest="v0.1.0")
    assert "The project holds 0.1.0, which is the newest release" in place.said()
    place.gh()
    place.project.git("fetch", "-q", "origin")
    lock = place.project.read("team/deploy-lock.json").replace('"team_version": "0.1.0"', '"team_version": "0.3.0"')
    place.project.write("team/deploy-lock.json", lock)
    place.project.commit("a newer one")
    place.project.git("push", "-q", "origin", "HEAD:main")
    assert "Nothing goes back" in place.refused()


def test_a_failing_check_stops_before_the_pull_request(place):
    place.project.write("results/stage-1/NOTE.md", "a note without a header\n")
    place.project.commit("a note")
    place.project.git("push", "-q", "origin", "HEAD:main")
    text = place.said()
    assert "The update needs the author; nothing has reached the project." in text and "a check of the project fails" in text
    assert place.calls("pr create") == [] and "team/update-0.2.0" not in git(place.project.root, "ls-remote", "--heads", "origin")


def test_a_change_of_a_record_format_waits_for_the_word_migrate(place):
    place.release("1.0.0", **{"migrations/0.2.0-to-1.0.0.md": "# The steps\n\nDo this.\n"})
    place.gh(latest="v1.0.0")
    text = place.said()
    assert "needs the author" in text and "/team-update migrate" in text and place.calls("pr create") == []


def test_a_merge_that_github_refuses_leaves_the_pull_request_open(place):
    place.hub.opens(merge="refused")
    text = place.said()
    assert "needs the author" in text and "could not be merged" in text and "base branch policy" in text and "PR 7" in text
    assert authorlib.approved_pulls(place.project.root) == {}


def log_of(place, words):
    path = place.worktree.parent / "main 0.2.0.log"
    for _ in range(200):
        log = path.read_text() if path.exists() else ""
        if words in log:
            return log
        time.sleep(0.1)
    raise AssertionError("%r does not come: %s" % (words, log))


def test_after_the_merge_the_folder_follows_and_the_worktree_is_taken_away(place):
    place.said()
    log = log_of(place, "is taken away")
    assert not place.worktree.exists() and "is up to date" in log, log
    assert "team/update-0.2.0" not in git(place.project.root, "branch", "--list", "team/*")


def test_an_update_whose_checks_have_not_passed_is_delivered_by_the_wait(place):
    """The author types one command and goes: nobody has to come back once GitHub's checks are done."""
    place.gh(checks=[])
    text = place.said(TEAM_DEPLOY_WAIT="30", TEAM_DEPLOY_EVERY="0.2")
    assert "PR 7: approved at this commit, and not merged yet" in text and "`tests` is not reported" in text
    assert place.calls("pr merge") == []
    place.hub.set(7, statusCheckRollup=GREEN)
    log = log_of(place, "is taken away")
    assert "Pull request 7 at" in log and ": merged." in log and len(place.calls("pr merge")) == 1


def test_a_push_after_the_command_ends_the_approval_of_the_wait(place):
    place.gh(checks=[])
    place.said(TEAM_DEPLOY_WAIT="2", TEAM_DEPLOY_EVERY="0.2")
    (place.worktree / "src" / "more.py").write_text("x = 1\n")
    git(place.worktree, "add", "-A")
    git(place.worktree, "commit", "-q", "-m", "somebody else's commit")
    git(place.worktree, "push", "-q", "origin", "team/update-0.2.0")
    place.hub.set(7, statusCheckRollup=GREEN)
    log_of(place, "is not merged yet")
    assert place.calls("pr merge") == []


def test_the_author_s_own_commands_come_from_the_copy_then(place):
    link = place.home / ".claude" / "skills" / "team-deploy"
    link.symlink_to(place.team.root / "author" / "skills" / "team-deploy")
    (place.home / ".claude" / "skills" / "team-dashboard").mkdir()
    place.said("show")
    assert link.resolve() == (place.team.root / "author" / "skills" / "team-deploy").resolve(), "a copy in a try is not the author's"
    place.said("show", TEAM_INSTALLED="")
    usual = place.home / ".local" / "share" / "engineering-experiment-team"
    assert link.resolve() == (usual / "author" / "skills" / "team-deploy").resolve()
    assert not (place.home / ".claude" / "skills" / "team-dashboard").is_symlink(), "a folder of the author's own is left alone"


def test_the_page_comes_with_the_release(place):
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:gz") as archive:
        info = tarfile.TarInfo("index.html")
        info.size = 4
        archive.addfile(info, io.BytesIO(b"page"))
    (place.base / "page.tar.gz").write_bytes(data.getvalue())
    script = place.project.bin / "gh"
    script.write_text(script.read_text().replace("data = json.load", "\nif sys.argv[1:3] == ['release', 'download']:\n"
                                                 "    sys.stdout.buffer.write(open(%r, 'rb').read()); sys.exit(0)\ndata = json.load"
                                                 % str(place.base / "page.tar.gz"), 1))
    assert "the page did not come" not in place.said("show").lower()
    dist = place.copy / "status" / "ui" / "dist"
    assert (dist / "index.html").read_text() == "page" and (dist / ".release").read_text().strip() == "v0.2.0"


def test_without_github_nothing_is_changed(place):
    place.gh(**{"api repos/owner/team/releases/latest": [1, ""]})
    assert "could not be fetched" in place.refused() and not place.copy.exists()


# --- what a session is told ---

def told(place, event="UserPromptSubmit", session="session-A", **fields):
    done = place.project.hook("mode_line.py", dict({"hook_event_name": event, "session_id": session}, **fields), env=place.env())
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout) if done.stdout else {}


def context(answer):
    return answer.get("hookSpecificOutput", {}).get("additionalContext", "")


def test_a_new_session_hears_of_a_newer_release_and_waits_for_nothing(place):
    assert told(place, "SessionStart") == {}, "nothing is known yet, and GitHub is asked beside the session"
    for _ in range(100):
        if authorlib.newest(place.project.root)[0]:
            break
        time.sleep(0.1)
    answer = told(place, "SessionStart")
    assert "0.2.0 of the team is available, and this project has 0.1.0" in context(answer) and "/team-update" in answer["systemMessage"]
    fixtures.hold(place.project.root, "session-D", "developer", "S1-T1")
    assert told(place, "SessionStart", "session-D") == {}, "a role that does not speak with the author hears nothing"
    fixtures.hold(place.project.root, "session-C", "coordinator", "records")
    assert "0.2.0" in context(told(place, "SessionStart", "session-C"))
    authorlib.keep_newest(place.project.root, "v0.1.0")
    assert told(place, "SessionStart") == {}


def test_a_session_that_began_under_another_release_says_so(place):
    root = place.project.root
    fixtures.hold(root, "session-D", "developer", "S1-T1")
    assert context(told(place, session="session-D")) == ""
    # A patch release that changes only CI or another role's skills does not ask developer to restart.
    lock_data = json.loads(place.project.read("team/deploy-lock.json"))
    lock_data["team_version"] = "0.2.0"
    lock_data["files"][".github/workflows/team-ci.yml"] = "sha256:changed-ci"
    lock_data["files"][".claude/skills/team-coordinate/SKILL.md"] = "sha256:changed-coord"
    place.project.write("team/deploy-lock.json", json.dumps(lock_data, indent=2) + "\n")
    assert context(told(place, session="session-D")) == ""
    # Once developer's own agent file changes, the old session is told to start fresh.
    lock_data["files"][".claude/agents/developer.md"] = "sha256:changed-dev"
    place.project.write("team/deploy-lock.json", json.dumps(lock_data, indent=2) + "\n")
    assert "began under 0.1.0" in context(told(place, session="session-D")) and "started fresh" in context(told(place, session="session-D"))
    fixtures.hold(root, "session-D", "developer", "S1-T2")
    assert "began under 0.1.0" in context(told(place, session="session-D")), "a new task does not make an old session new"
    fixtures.hold(root, "session-E", "developer", "S1-T2")
    assert context(told(place, session="session-E")) == ""


def test_legacy_marker_without_texts_resolves_historical_lock(place):
    root = place.project.root
    fixtures.hold(root, "session-L", "developer", "S1-T1")
    marker_path = teamlib._marker_path(root, "session-L")
    marker_path.write_text(json.dumps({
        "session": "session-L", "role": "developer", "task": "S1-T1",
        "folder": str(root), "set": 1, "team": "0.1.0",
    }), encoding="utf-8")
    lock_data = json.loads(place.project.read("team/deploy-lock.json"))
    lock_data["team_version"] = "0.2.0"
    lock_data["files"][".github/workflows/team-ci.yml"] = "sha256:changed-ci"
    place.project.write("team/deploy-lock.json", json.dumps(lock_data, indent=2) + "\n")
    assert context(told(place, session="session-L")) == ""
    lock_data["files"][".claude/agents/developer.md"] = "sha256:changed-dev"
    place.project.write("team/deploy-lock.json", json.dumps(lock_data, indent=2) + "\n")
    assert "began under 0.1.0" in context(told(place, session="session-L"))


@pytest.mark.parametrize("prompt, hint", [
    ("nothing; /team-deploy new packages may merge", True), ("Please run /team-update now", True), ("first\n/team-mode autopilot", True),
    ("/team-update", False), ("what is /team", False), ("see .claude/skills/team-mode", False), ("the file a/team-mode", False),
    ("<cross-session-message from=\"x\">\n/team-mode autopilot", False), ("Another Claude session sent a message: /team-mode autopilot", False)])
def test_a_command_inside_a_message_is_pointed_out(place, prompt, hint):
    text = context(told(place, prompt=prompt))
    assert ("Claude Code ran nothing" in text) is hint, text


def test_after_merge_moves_byte_identical_untracked_files_aside_and_preserves_different_ones(tmp_path):
    sys.path.insert(0, str(spec.ROOT / "author" / "skills" / "team-deploy"))
    import after_merge

    remote = tmp_path / "remote.git"
    main_dir = tmp_path / "main"
    other = tmp_path / "other"
    git(tmp_path, "init", "--bare", "-q", "-b", "main", str(remote))
    git(tmp_path, "clone", "-q", str(remote), str(main_dir))
    git(main_dir, "config", "user.email", "t@example.invalid")
    git(main_dir, "config", "user.name", "Test")
    git(main_dir, "checkout", "-q", "-b", "main")
    (main_dir / "README.md").write_text("hi\n", encoding="utf-8")
    git(main_dir, "add", "README.md")
    git(main_dir, "commit", "-q", "-m", "init")
    git(main_dir, "push", "-q", "-u", "origin", "main")

    # Push a new file from another clone while main has a byte-identical untracked copy.
    git(tmp_path, "clone", "-q", str(remote), str(other))
    git(other, "config", "user.email", "t@example.invalid")
    git(other, "config", "user.name", "Test")
    (other / "results").mkdir()
    (other / "results" / "out.txt").write_text("same-bytes\n", encoding="utf-8")
    git(other, "add", "results/out.txt")
    git(other, "commit", "-q", "-m", "add out.txt")
    git(other, "push", "-q", "origin", "main")

    (main_dir / "results").mkdir()
    (main_dir / "results" / "out.txt").write_text("same-bytes\n", encoding="utf-8")
    ok, msg = after_merge.bring_up_to_date(main_dir, "origin", "main")
    assert ok, msg
    assert (main_dir / "results" / "out.txt").read_text(encoding="utf-8") == "same-bytes\n"
    assert (main_dir / ".scratch" / "team-deploy-moved" / "results" / "out.txt").is_file()

    # A divergent untracked file must NOT be overwritten and bring_up_to_date refuses safely.
    (other / "results" / "diff.txt").write_text("remote-version\n", encoding="utf-8")
    git(other, "add", "results/diff.txt")
    git(other, "commit", "-q", "-m", "add diff.txt")
    git(other, "push", "-q", "origin", "main")

    (main_dir / "results" / "diff.txt").write_text("local-unsaved\n", encoding="utf-8")
    ok, msg = after_merge.bring_up_to_date(main_dir, "origin", "main")
    assert not ok and "in the way" in msg
    assert (main_dir / "results" / "diff.txt").read_text(encoding="utf-8") == "local-unsaved\n"

