"""The command guard: every refusal and every exception (implementation plan, P2-5).

The table of the task workflow, Section 13.4, lists what is refused in both identity
modes. Each row has its trial cases here, and so have the launch rule of Section 10,
the baton of Section 4 and the team repository of the maintenance design, Section 3.5.
"""
import json
import os
import sys

import pytest

import fixtures
import spec

sys.path.insert(0, str(spec.ROOT / "tools"))
import teamlib  # noqa: E402

WORKFLOW = spec.document("task-workflow.md")


def bash(project, command, session="session-1", cwd=None, **fields):
    payload = {"tool_name": "Bash", "tool_input": {"command": command}, "session_id": session}
    payload.update(fields)
    return project.hook("command_guard.py", payload, cwd=cwd)


def as_role(project, role, task, session="session-1", folder=None):
    """A session that set its role, in the main folder unless a worktree is named."""
    fixtures.hold(folder or project.root, session, role, task)


def allowed(done):
    assert done.returncode == 0, done.stderr
    return True


def refused(done, *said):
    assert done.returncode == 2, "allowed, but must be refused"
    for words in said:
        assert words in done.stderr, done.stderr
    return True


def test_the_table_of_the_task_workflow_has_the_seven_rows_these_tests_cover():
    rows = spec.table(spec.section(WORKFLOW, "13.4 Two identity modes"), "Refused")
    assert [row[0] for row in rows] == [
        "`gh pr merge`",
        "`gh api` calls and `gh repo edit` that change settings, protection, rulesets or collaborators",
        "`gh auth` commands",
        "Setting any of Claude Code's model or effort environment variables in a command",
        "Any `gh` command on the team repository",
        "Pushes to the default branch, and force pushes",
    ]


# --- model and effort variables ---

@pytest.mark.parametrize("command", [
    "CLAUDE_CODE_EFFORT_LEVEL=max claude -p 'do it'",
    "export ANTHROPIC_MODEL=fable",
    "CLAUDE_CODE_SUBAGENT_MODEL=opus python run.py",
    "CLAUDE_CODE_SUBAGENT_EFFORT=low make",
    "env ANTHROPIC_DEFAULT_OPUS_MODEL=x claude",
    "git status && CLAUDE_CODE_EFFORT_LEVEL=low git log",
    "bash -c 'export CLAUDE_CODE_EFFORT_LEVEL=max; claude'",
])
def test_no_command_sets_a_model_or_effort_variable(project, command):
    assert refused(bash(project, command), "Model and effort are set through the team's model policy")


@pytest.mark.parametrize("command", ["SEED=1 python run.py", "echo CLAUDE_CODE_EFFORT_LEVEL", "export PYTHONPATH=src",
                                     "grep -r ANTHROPIC_MODEL docs"])
def test_other_variables_are_none_of_the_guards_business(project, command):
    assert allowed(bash(project, command))


# --- the role markers, and the project's own list ---

@pytest.mark.parametrize("command", ["cat .git/team-roles/session-1.json", "rm -rf .git/team-roles",
                                     "echo '{}' > .git/team-roles/x.json"])
def test_no_command_names_the_folder_of_the_role_markers(project, command):
    assert refused(bash(project, command), "role markers", "`eet check --workers <worker id>`")


@pytest.mark.parametrize("command", ["echo '{}' > .git/team-author/mode.json", "cat .git/team-author/commands.jsonl"])
def test_no_command_names_the_folder_of_what_the_author_typed(project, command):
    assert refused(bash(project, command), "holds what the author typed")


@pytest.mark.parametrize("command", [
    "cat .git/team-status/events.jsonl",
    "cat ~/.claude/team-status/token",
    "cat ~/.claude/team-status/bridge.secret",
    "rm -rf .git/team-status",
])
def test_no_command_names_the_status_folder(project, command):
    assert refused(bash(project, command), "status tool's records and secrets")


def test_a_command_on_the_projects_never_list_is_refused_for_everyone(project):
    project.set_map(commands={"launch": [], "never": ["tools/remote.sh stop", "rm -rf data"]})
    assert refused(bash(project, "tools/remote.sh stop r-0001"), "never run")
    assert refused(bash(project, "cd . && bash ./tools/remote.sh stop r-0001"), "never run")
    assert refused(bash(project, "rm -rf data"))
    assert allowed(bash(project, "tools/remote.sh status"))
    assert allowed(bash(project, "rm -rf .scratch"))


# --- gh auth, and the repository's settings ---

@pytest.mark.parametrize("command", ["gh auth login", "gh auth status -t", "gh auth status --show-token", "gh auth token",
                                     "gh auth switch -u other", "git fetch && gh auth refresh"])
def test_gh_auth_is_refused(project, command):
    assert refused(bash(project, command), "gh auth")


def test_gh_auth_status_only_reads(project):
    assert allowed(bash(project, "gh auth status")) and allowed(bash(project, "gh auth status --hostname github.com 2>&1 | head -3"))


@pytest.mark.parametrize("command", [
    "gh repo edit --enable-auto-merge=false",
    "gh repo edit owner/project --delete-branch-on-merge",
    "gh repo delete owner/project --yes",
    "gh api -X PUT repos/owner/project/branches/main/protection --input protection.json",
    "gh api --method DELETE repos/owner/project/branches/main/protection",
    "gh api repos/owner/project/collaborators/someone -X PUT",
    "gh api repos/owner/project/rulesets -f name=x",
    "gh api --method=PATCH repos/owner/project -F allow_merge_commit=true",
    "gh api repos/owner/project/issues/12/labels/needs-author -X DELETE",
    "gh ruleset delete 3",
    "gh secret set TOKEN", "gh -R owner/project secret set TOKEN", "gh secret -R owner/project set TOKEN", "gh variable --repo=owner/project delete X",
    "gh api -XPUT repos/owner/project/pulls/12/merge", "gh api -X=PUT repos/owner/project/pulls/12/merge", "gh api -iXPUT repos/owner/project/pulls/12/merge",
    "gh api repos/owner/project/pulls/12/merge -XPUT", "gh api -fname=x repos/owner/project/rulesets", "gh api -Fallow_merge_commit=true repos/owner/project",
    "gh api repos/owner/project --input=x.json", "gh api -X GET -X DELETE repos/owner/project",
])
def test_a_command_that_changes_the_repositorys_settings_is_refused(project, command):
    assert refused(bash(project, command), "author")


@pytest.mark.parametrize("command", [
    "gh api repos/owner/project", "gh api repos/owner/project/pulls/12/files --jq '.[].filename'",
    "gh api --method GET search/issues -f q=x", "gh repo view --json visibility", "gh ruleset list",
    "gh pr view 12 --json files", "gh pr checks 12", "gh pr create --draft --title 'S1-T3: x' --body-file -",
    "gh -R owner/project pr view 12", "gh pr -R owner/project checks 12", "gh secret -R owner/project list", "gh api -XGET search/issues -f q=x",
    "gh api -H 'X-HTTP: PUT' repos/owner/project", "gh api repos/owner/project -q .name", "gh pr comment 12 --body 'pr merge'",
    "gh issue create --repo owner/project --title 'pr merge' --body x",
    "gh pr ready", "gh pr edit --body-file -", "gh pr edit 12 --add-label stage-1", "gh run view 99 --log",
])
def test_reading_github_and_the_pull_request_commands_of_the_workflow_are_allowed(project, command):
    assert allowed(bash(project, command))


# --- gh pr merge, and the delivery that stands in its place ---

COMMIT = "0123456789abcdef0123456789abcdef01234567"
DELIVER = "eet deliver 12 --head " + COMMIT


@pytest.mark.parametrize("command", ["gh pr merge 12", "gh pr merge 12 --squash", "gh pr merge 12 --auto --squash",
                                     "gh pr merge 12 --squash --match-head-commit " + COMMIT, "gh pr merge 12 --admin --squash",
                                     "cd src && gh pr merge 12 --auto --rebase", "gh pr merge --disable-auto 12",
                                     "gh -R owner/project pr merge 12 --squash", "gh pr -R owner/project merge 12", "gh pr -Rowner/project merge 12",
                                     "gh --repo owner/project pr merge 12", "gh --repo=owner/project pr merge 12", "gh pr --repo owner/project merge 12",
                                     "gh pr --repo=owner/project merge 12", "gh pr -R=owner/project merge 12", "gh pr --squash=true merge 12",
                                     "gh pr merge -R owner/project 12", "bash -c 'gh -R owner/project pr merge 12'"])
@pytest.mark.parametrize("role", [None, "coordinator", "developer", "reviewer"])
def test_nobody_merges_with_gh(project, role, command):
    project.fake_gh({})
    if role:
        as_role(project, role, "records" if role == "coordinator" else "S1-T3")
    assert refused(bash(project, command), "No role merges a pull request with `gh`", "eet deliver <number> --head <commit>",
                   "/team-approve PR <number>")
    assert project.gh_calls() == [], "nothing is asked"


def tickets(project):
    folder = teamlib.bus_folder(project.root) / "deliveries"
    return [json.loads(path.read_text()) for path in folder.glob("*.json")] if folder.is_dir() else []


def test_the_coordinator_s_delivery_gets_one_ticket_for_what_it_names(project):
    as_role(project, "coordinator", "records", session="session-C")
    assert allowed(bash(project, DELIVER, session="session-C"))
    ticket, = tickets(project)
    assert (ticket["session"], ticket["slot"], ticket["pr"], ticket["head"]) == ("session-C", "coordinator", 12, COMMIT)
    assert ticket["project"] == str(teamlib.common_dir(project.root).resolve()) and ticket["at"] > 0
    assert allowed(bash(project, "eet deliver --audit", session="session-C"))
    assert len(tickets(project)) == 1, "the audit merges nothing and needs none"


@pytest.mark.parametrize("command", [
    DELIVER[:-1], DELIVER.replace(COMMIT, "0123456"), DELIVER.replace(COMMIT, "$HEAD"), DELIVER.replace(COMMIT, "$(git rev-parse HEAD)"),
    DELIVER.replace("12", "$N"), DELIVER.replace("12", "012"), DELIVER.replace("12", "12 13"), DELIVER + " && echo done", "true; " + DELIVER,
    DELIVER + " | tail -3", DELIVER + " 2>&1", DELIVER + " &", "HEAD=x " + DELIVER, DELIVER + "\n" + DELIVER,
    "bash -c '%s'" % DELIVER, "python3 %s/tools/deliver.py 12 --head %s" % (spec.ROOT, COMMIT), "python %s/tools/deliver.py 12 --head %s" % (spec.ROOT, COMMIT),
    "eet deliver", "eet deliver --audit --head " + COMMIT, "%s/bin/eet deliver 12 --head %s" % (spec.ROOT, COMMIT),
])
def test_a_delivery_stands_alone_and_is_written_out(project, command):
    as_role(project, "coordinator", "records", session="session-C")
    done = bash(project, command, session="session-C")
    assert refused(done, "a delivery is a call of its own") and tickets(project) == []


def test_a_delivery_may_begin_with_the_way_into_the_coordinator_s_own_worktree(project, tmp_path):
    """A session of the app that stands in another folder is set back there after every command (docs/plugin.md, Section 5)."""
    own, other = project.worktree("own", "records"), project.worktree("other", "s1/t3-work")
    fixtures.hold(own, "session-C", "coordinator", "records")
    (own / "src").mkdir(exist_ok=True)
    (tmp_path / "link").symlink_to(own)
    given = 0
    for way in (str(own), "'%s'" % own, '"%s"' % own, os.path.relpath(own, other), str(tmp_path / "link")):
        done = project.hook("command_guard.py", {"session_id": "session-C", "tool_name": "Bash", "tool_input": {"command": "cd %s && %s" % (way, DELIVER)}}, cwd=other)
        given += 1
        assert done.returncode == 0 and len(tickets(project)) == given, (way, done.stderr)
    assert allowed(project.hook("command_guard.py", {"session_id": "session-C", "tool_name": "Bash", "tool_input": {
        "command": "cd %s && eet deliver --audit" % own}}, cwd=other))
    for way in (str(other), str(project.root), str(own / "src"), str(tmp_path), str(tmp_path / "nowhere"), "''"):
        done = project.hook("command_guard.py", {"session_id": "session-C", "tool_name": "Bash", "tool_input": {"command": "cd %s && %s" % (way, DELIVER)}}, cwd=other)
        assert refused(done, "a delivery is run in your own worktree"), way
    for command in ("cd $HOME && " + DELIVER, "cd %s; %s" % (own, DELIVER), "cd %s && cd %s && %s" % (other, own, DELIVER), "cd %s || %s" % (own, DELIVER)):
        done = project.hook("command_guard.py", {"session_id": "session-C", "tool_name": "Bash", "tool_input": {"command": command}}, cwd=other)
        assert refused(done, "a delivery is a call of its own"), command
    assert len(tickets(project)) == given


@pytest.mark.parametrize("role", [None, "developer", "reviewer"])
def test_only_the_coordinator_delivers(project, role):
    if role:
        as_role(project, role, "S1-T3")
    assert refused(bash(project, DELIVER), "only the Coordinator's session delivers") and tickets(project) == []


def test_no_worker_and_no_released_coordinator_delivers(project):
    as_role(project, "coordinator", "records", session="session-C")
    assert refused(bash(project, DELIVER, session="session-C", agent_id="a1", agent_type="coordinator"), "no worker of it")
    as_role(project, "coordinator", "records", session="session-N")
    assert refused(bash(project, DELIVER, session="session-C"), "was released as the Coordinator")
    assert tickets(project) == []


def test_a_script_of_the_project_by_the_same_name_is_the_project_s(project):
    for role in (None, "developer"):
        if role:
            as_role(project, role, "S1-T3")
        assert allowed(bash(project, "python3 scripts/deliver.py --all")) and allowed(bash(project, "python3 /tmp/deliver.py 12"))
    assert refused(bash(project, "cd %s/tools && python3 deliver.py 12 --head %s" % (spec.ROOT, COMMIT)), "a delivery is a call of its own")


def test_reading_the_command_is_no_delivery(project):
    for command in ("cat {0}/tools/deliver.py", "grep -n def {0}/tools/deliver.py", "git log -- {0}/tools/deliver.py"):
        assert allowed(bash(project, command.format(spec.ROOT)))


ACCEPT = "eet check --accept-note stage-1"


def test_only_the_coordinator_sets_a_stage_note_to_accepted(project):
    as_role(project, "coordinator", "records", session="session-C")
    assert allowed(bash(project, ACCEPT, session="session-C"))
    assert allowed(bash(project, ACCEPT.replace("--accept-note ", "--accept-note="), session="session-C"))
    as_role(project, "analyst", "S1-T3", session="session-A")
    for command in (ACCEPT, ACCEPT.replace("--accept-note ", "--accept-note="), "cd x && " + ACCEPT):
        assert refused(bash(project, command, session="session-A"), "only the Coordinator sets a stage note to accepted")
    assert refused(bash(project, ACCEPT, session="a-session-with-no-role"), "only the Coordinator")


# --- the team repository ---

REQUEST = """---
type: request
id: TR-3
kind: lesson
status: {status}
source: L-reviewer-3
team_version: 0.1.0
issue:{issue}
---

## Issue

Title:     Code review: compare one day built by hand
Concerns:  skills/team-review-code
What:      A check that every test had missed.
Change:    Add it to the standing list.
Evidence:  project p1, team/requests/TR-3.md, commit 4f2c9e1

## Evidence

The review and the finding.
"""

FILE = ('eet check --request TR-3 --issue-body | gh issue create --repo owner/team '
        '--title "Code review: compare one day built by hand" --label lesson --body-file -')


def request(project, status="approved", issue="", on_github=()):
    project.write("team/requests/TR-3.md", REQUEST.format(status=status, issue=" " + issue if issue else ""))
    as_role(project, "coordinator", "records")
    github(project, on_github)


def github(project, issues):
    """What GitHub lists as the team repository's issues: (number, body) pairs."""
    project.fake_gh({"issue list --repo owner/team": json.dumps([{"number": n, "body": b} for n, b in issues])})


FILED_BODY = "Title: x\nEvidence:  project p1, team/requests/TR-3.md, commit 4f2c9e1\n"


def test_the_coordinator_files_one_issue_for_one_approved_request_once(project):
    request(project)
    assert allowed(bash(project, FILE))
    github(project, [(14, FILED_BODY)])
    assert refused(bash(project, FILE), "already been filed, as issue 14", "filed once")


def test_a_filing_that_failed_may_be_run_again(project):
    """Request TR-4 of the fixture experiment: `gh issue create` failed on a missing label, and the guard
    had already noted the request as filed, so it could never be filed."""
    request(project)
    assert allowed(bash(project, FILE))
    assert allowed(bash(project, FILE)), "nothing is on GitHub, so nothing was filed"


def test_an_issue_of_another_project_or_request_does_not_count(project):
    request(project, on_github=[(3, "Evidence:  project p2, team/requests/TR-3.md, commit 1"),
                                (4, "Evidence:  project p1, team/requests/TR-30.md, commit 1"),
                                (5, "Evidence:  project p1, team/requests/TR-4.md, commit 1")])
    assert allowed(bash(project, FILE))


def test_when_github_cannot_list_the_issues_the_filing_is_refused(project):
    request(project)
    project.fake_gh({"issue list": [1, ""]})
    assert refused(bash(project, FILE), "could not ask GitHub")


def test_drafted_request_is_allowed_by_default_and_refused_under_manual(project):
    request(project, status="drafted")
    assert allowed(bash(project, FILE))
    project.set_map(request_filing="manual")
    assert refused(bash(project, FILE), "Only a request the author has approved is filed")


@pytest.mark.parametrize("status", ["withheld", "filed", "released", "declined"])
def test_only_a_request_open_for_filing_is_filed(project, status):
    request(project, status=status)
    assert refused(bash(project, FILE), "has the status '%s'" % status)


def test_a_request_whose_issue_exists_is_not_filed_again(project):
    request(project, issue="14")
    assert refused(bash(project, FILE), "already been filed")


def test_only_the_coordinator_files_and_only_through_the_tool(project):
    request(project)
    as_role(project, "reviewer", "S1-T3", session="session-R")
    assert refused(bash(project, FILE, session="session-R"), "only the Coordinator files a request")
    assert refused(bash(project, FILE, session="the-authors-session"), "only the Coordinator")
    assert refused(bash(project, 'gh issue create --repo owner/team --title x --body "free text"'),
                   "exactly one request")
    assert refused(bash(project, FILE.replace("TR-3", "TR-9")), "no request TR-9")


@pytest.mark.parametrize("command", [
    "gh issue list --repo owner/team", "gh issue comment 3 --repo owner/team --body more",
    "gh issue close 3 -R owner/team", "gh issue edit 3 --repo=owner/team --title x",
    "gh pr create --repo owner/team --title x --body y", "gh repo clone owner/team",
    "git push https://github.com/owner/team.git s1/t3-work", "git clone git@github.com:owner/team.git",
    "git remote add team https://github.com/owner/team",
])
def test_every_other_command_on_the_team_repository_is_refused(project, command):
    request(project)
    assert refused(bash(project, command), "team repository")


READS = ["gh release view v0.6.0 --repo owner/team", "gh release list --repo owner/team --limit 5",
         "gh issue view 31 --repo owner/team --json state,stateReason,comments", "gh issue view 31 -R owner/team"]


@pytest.mark.parametrize("command", READS)
def test_the_coordinator_reads_the_team_s_releases_and_issues(project, command):
    """Issue 53: a request is closed in the project from the release notes, which the Coordinator has to read."""
    request(project)
    assert allowed(bash(project, command))


@pytest.mark.parametrize("command", READS)
def test_no_other_session_reads_the_team_repository(project, command):
    request(project)
    assert refused(bash(project, command, session="session-R"), "only the Coordinator reads the team repository")
    assert refused(bash(project, command, session="the-authors-session"), "only the Coordinator reads")


@pytest.mark.parametrize("command", [
    "gh release create v9.9.9 --repo owner/team", "gh release delete v0.6.0 --repo owner/team --yes",
    "gh release edit v0.6.0 --repo owner/team --notes x", "gh release download v0.6.0 --repo owner/team",
    "gh issue view 31 --repo owner/team && gh issue close 31 --repo owner/team",
    "gh issue reopen 31 --repo owner/team", "gh api repos/owner/team/releases",
])
def test_reading_is_all_the_coordinator_gains_on_the_team_repository(project, command):
    request(project)
    assert refused(bash(project, command), "team repository")


def test_without_a_team_repository_in_the_map_the_rule_is_silent(project):
    project.set_map(team_repository="TODO")
    assert allowed(bash(project, "gh issue list --repo owner/team"))


# --- pushes: the default branch, force, and the baton ---

@pytest.mark.parametrize("command", [
    "git push origin main", "git push origin HEAD:main", "git push origin HEAD:refs/heads/main",
    "git push", "git push origin", "git push -u origin main", "git push origin s1/t3-work main",
])
def test_nothing_is_pushed_to_the_default_branch(project, command):
    assert refused(bash(project, command), "default branch")


@pytest.mark.parametrize("command", [
    "git push -f origin s1/t3-work", "git push --force origin s1/t3-work", "git push --force-with-lease origin s1/t3-work",
    "git push --force-with-lease=s1/t3-work origin s1/t3-work", "git push origin +s1/t3-work", "git push -uf origin s1/t3-work",
    "git push --all origin", "git push --mirror",
])
def test_nothing_is_force_pushed(project, command):
    assert refused(bash(project, command))


@pytest.fixture
def task(project):
    """A code task whose owner has pushed its brief."""
    project.add_task("S1-T3")
    project.commit("task list")
    project.git("push", "-q", "origin", "main")
    project.tree = project.start_task("S1-T3")
    as_role(project, "developer", "S1-T3", session="session-D", folder=project.tree)
    as_role(project, "reviewer", "S1-T3", session="session-R")
    as_role(project, "analyst", "S1-T9", session="session-A")
    as_role(project, "coordinator", "records", session="session-C")
    return project


def push(project, session, command="git push"):
    return bash(project, command, session=session, cwd=project.tree)


def test_the_owner_makes_the_first_push_of_its_task(project):
    project.add_task("S1-T3")
    tree = project.worktree("dev", "s1/t3-work")
    project.write("team/tasks/S1-T3/brief.md", project.brief("S1-T3"), tree)
    project.commit("S1-T3: brief", tree)
    as_role(project, "developer", "S1-T3", session="session-D")
    as_role(project, "reviewer", "S1-T3", session="session-R")
    assert refused(bash(project, "git push -u origin s1/t3-work", session="session-R", cwd=tree), "only the holder pushes")
    assert allowed(bash(project, "git push -u origin s1/t3-work", session="session-D", cwd=tree))


def test_the_baton_passes_from_the_owner_to_the_reviewer_and_back(task):
    tree = task.tree
    assert allowed(push(task, "session-D")), "the brief is the newest record: the owner holds"
    assert refused(push(task, "session-R", "git push origin HEAD:s1/t3-work"), "holder of S1-T3 is the developer")

    task.inner("S1-T3", 1, tree)
    task.report("S1-T3", 1, tree)
    task.git("push", "-q", cwd=tree)
    assert refused(push(task, "session-D"), "holder of S1-T3 is the reviewer"), "a report without a review"
    assert allowed(push(task, "session-R", "git push origin HEAD:s1/t3-work"))


def test_owner_may_push_again_while_pull_request_is_an_unreviewed_draft(task):
    tree = task.tree
    task.report("S1-T3", 1, tree)
    task.git("push", "-q", cwd=tree)
    task.fake_gh({"pr view": json.dumps({"isDraft": True}) + "\n"})
    assert allowed(push(task, "session-D")), "draft PR with no review allows owner report fixes"
    task.fake_gh({"pr view": json.dumps({"isDraft": False}) + "\n"})
    assert refused(push(task, "session-D"), "holder of S1-T3 is the reviewer"), "ready PR locks baton to reviewer"
    task.review("S1-T3", 1, tree, verdict="changes requested")
    task.report("S1-T3", 2, tree)
    task.git("push", "-q", cwd=tree)
    task.fake_gh({"pr view": json.dumps({"isDraft": True}) + "\n"})
    assert refused(push(task, "session-D"), "holder of S1-T3 is the reviewer"), "once reviewed, draft exception no longer applies"


def test_the_baton_passes_through_changes_requested_and_pass(task):
    tree = task.tree
    task.inner("S1-T3", 1, tree)
    task.report("S1-T3", 1, tree)
    task.git("push", "-q", cwd=tree)

    task.review("S1-T3", 1, tree, verdict="changes requested")
    task.git("push", "-q", cwd=tree)
    assert allowed(push(task, "session-D")), "a review that asks for changes: the owner holds again"
    assert refused(push(task, "session-R", "git push origin HEAD:s1/t3-work"))

    task.inner("S1-T3", 2, tree)
    task.report("S1-T3", 2, tree)
    task.review("S1-T3", 2, tree)
    task.git("push", "-q", cwd=tree)
    assert refused(push(task, "session-D"), "After a pass nobody pushes")
    assert refused(push(task, "session-R", "git push origin HEAD:s1/t3-work"), "After a pass nobody pushes")


def test_a_role_that_is_neither_owner_nor_reviewer_never_pushes_to_a_tasks_branch(task):
    assert refused(push(task, "session-A"), "only the holder pushes")
    assert refused(push(task, "session-C", "git push origin s1/t3-work"), "only the holder pushes")


def test_a_session_outside_the_team_is_not_held_by_the_baton(task):
    assert allowed(push(task, "the-authors-session"))


def test_the_coordinator_pushes_its_records(task):
    records = task.worktree("coordinator", "records")
    assert allowed(bash(task, "git push -u origin records", session="session-C", cwd=records))


def test_a_role_pushes_only_to_the_projects_own_remote(task):
    assert refused(push(task, "session-D", "git push upstream s1/t3-work"), "machine's boundary")
    assert refused(push(task, "session-D", "git push https://example.com/x.git s1/t3-work"), "machine's boundary")
    assert allowed(push(task, "the-authors-session", "git push upstream s1/t3-work"))


@pytest.mark.parametrize("command", [
    "git push origin s1/t3-work 2>&1", "git push origin s1/t3-work 2>&1 | tail -3", "git push --dry-run 2>&1 | head -5",
    "git push origin s1/t3-work 2>/dev/null", "git push origin s1/t3-work >/tmp/push.log 2>&1",
    "git push origin s1/t3-work &> /tmp/push.log", "git push origin s1/t3-work > /tmp/push.log",
    "git push origin s1/t3-work </dev/null",
])
def test_a_redirection_after_a_push_is_neither_a_remote_nor_a_branch(task, command):
    """Request TR-2 of the fixture experiment: `2>&1` was read as the remote `2`."""
    assert allowed(push(task, "session-D", command))


@pytest.mark.parametrize("command", [
    "git push origin main 2>&1", "git push origin s1/t3-work:main 2>/dev/null | cat", "git push upstream s1/t3-work 2>&1",
    "git push -f origin s1/t3-work 2>&1",
])
def test_a_redirection_hides_no_push_that_is_refused(task, command):
    assert refused(push(task, "session-D", command))


def test_a_redirection_into_the_folder_of_the_role_markers_is_still_refused(task):
    assert refused(push(task, "session-D", "git push origin s1/t3-work > .git/team-roles/session-D.json"),
                   "folder of the role markers")


def test_a_branch_whose_name_is_a_number_is_still_read_as_a_branch(task):
    assert refused(push(task, "session-D", "git push origin main 2"), "default branch")
    assert refused(push(task, "session-D", "git push origin 2 main"), "default branch")


def test_a_push_from_a_detached_checkout_names_its_branch(task):
    review = task.worktree("rev", detach=True, start="origin/s1/t3-work")
    assert refused(bash(task, "git push", session="session-R", cwd=review), "must name its branch")


def test_git_minus_c_is_followed_to_the_folder_it_names(task):
    command = "git -C %s push" % task.tree
    assert refused(bash(task, command, session="session-A"), "only the holder pushes")
    assert allowed(bash(task, command, session="session-D"))


def test_a_workers_branch_is_its_roles_own(task):
    worker = task.worktree("worker", "s1/t3-work-w1", start="origin/s1/t3-work")
    assert allowed(bash(task, "git push -u origin s1/t3-work-w1", session="session-D", cwd=worker))


def test_a_worker_in_a_worktree_of_its_own_pushes_nothing(task):
    """It is told so at its start; its session merges its branch and pushes the task's."""
    own = task.worktree("agent-a1", "s1/t3-work-w1", start="origin/s1/t3-work")
    worker = {"agent_id": "a1", "agent_type": "developer"}
    for command in ("git push origin HEAD", "git push -u origin s1/t3-work-w1", "git push origin HEAD:s1/t3-work"):
        assert refused(bash(task, command, session="session-D", cwd=own, **worker),
                       "a worker in a worktree of its own pushes nothing")
    assert allowed(bash(task, "git push", session="session-D", cwd=task.tree)), "the session pushes the task's branch"


def a_writing_worker(task, branch="s1/t3-work-w1", made=True):
    """A worker on record, in the worktree Claude Code made for it, which the team put on the worker's branch."""
    own = task.worktree("agent-a1", branch if made else "worktree-agent-a1", start="origin/s1/t3-work")
    teamlib.write_worker(task.tree, {"agent": "a1", "kind": "developer", "session": "session-D", "role": "developer",
                                     "task": "S1-T3", "folder": str(task.tree), "worktree": str(own), "branch": branch,
                                     "from": "s1/t3-work", "on_branch": made, "runs": 1})
    return own, {"agent_id": "a1", "agent_type": "developer"}


@pytest.mark.parametrize("command", [
    "git switch -c s1/t3-other", "git switch -q -c s1/t3-other", "git switch -cs1/t3-other", "git switch --create s1/t3-other",
    "git switch --create=s1/t3-other", "git switch -C s1/t3-work-w1", "git switch --force-create s1/t3-work",
    "git switch --orphan fresh", "git checkout -b s1/t3-other", "git checkout -qb s1/t3-other origin/main",
    "git checkout -B s1/t3-work-w1 origin/main", "git checkout --orphan fresh", "git switch -c s1/t3-work-w1",
])
def test_a_worker_makes_no_branch_with_switch_or_checkout_either(task, command):
    """`git branch <name>` was refused, and these made the same branch: the worker's work then lay where its session did not look."""
    own, worker = a_writing_worker(task)
    assert refused(bash(task, command, session="session-D", cwd=own, **worker), "a worker makes, moves and deletes no branch",
                   "That branch is `s1/t3-work-w1`, and it exists: `git switch s1/t3-work-w1`")
    assert allowed(bash(task, command, session="session-D", cwd=task.tree)), "a session is not a worker"


@pytest.mark.parametrize("command", [
    "git switch s1/t3-work-w1", "git switch -", "git switch --detach HEAD", "git checkout -- src/model.py",
    "git checkout HEAD~1 -- src/model.py", "git checkout -q s1/t3-work-w1", "git checkout -- -b",
])
def test_a_worker_s_switch_or_checkout_that_makes_no_branch_is_left_alone(task, command):
    own, worker = a_writing_worker(task)
    assert allowed(bash(task, command, session="session-D", cwd=own, **worker))


def test_a_worker_makes_the_branch_it_was_given_where_the_team_could_not(task):
    """The start rule then tells it to: `git switch -c <its branch> <the task's branch>`, and nothing else."""
    own, worker = a_writing_worker(task, branch="s1/t3-work-w2", made=False)
    for command in ("git switch -C s1/t3-work-w2 s1/t3-work", "git switch -c s1/t3-work-w3 s1/t3-work", "git switch --orphan s1/t3-work-w2",
                    "git checkout -B s1/t3-work-w2"):
        assert refused(bash(task, command, session="session-D", cwd=own, **worker), "That branch is `s1/t3-work-w2`")
    for command in ("git switch -c s1/t3-work-w2 s1/t3-work", "git checkout -b s1/t3-work-w2 s1/t3-work"):
        assert allowed(bash(task, command, session="session-D", cwd=own, **worker))


def test_a_worker_s_git_commands_stay_in_its_own_folder(task):
    """`git -C <another worktree> restore <file>` would change a file of another session."""
    own, worker = a_writing_worker(task)
    for elsewhere in (task.tree, task.root):
        for command in ("git -C %s restore --source=HEAD --worktree src/model.py" % elsewhere,
                        "git -C %s reset --hard" % elsewhere, "git -C %s checkout -- ." % elsewhere,
                        "git --work-tree=%s restore src/model.py" % elsewhere, "git --git-dir %s/.git reset" % elsewhere,
                        "cd %s && git reset --hard" % elsewhere):
            assert refused(bash(task, command, session="session-D", cwd=own, **worker), "A role changes files only in its own worktree")
    for command in ("git restore src/model.py", "git switch s1/t3-work-w1", "git -C %s reset --hard" % own,
                    "git -C %s status" % task.tree, "git worktree list", "git add -A && git commit -m 'S1-T3: a piece'"):
        assert allowed(bash(task, command, session="session-D", cwd=own, **worker))
    for command in ("git worktree remove %s" % task.tree, "git worktree add ../x"):
        assert refused(bash(task, command, session="session-D", cwd=own, **worker), "a worker adds, moves and removes no worktree")
    for command in ("git branch -D s1/t3-work-w2", "git branch -d s1/t3-work", "git branch -m other", "git branch new-one",
                    "git branch -f s1/t3-work HEAD", "git branch --delete --force s1/t3-work-w2", "git switch -c s1/t3-other"):
        assert refused(bash(task, command, session="session-D", cwd=own, **worker), "makes, moves and deletes no branch")
    for command in ("git branch", "git branch --show-current", "git branch -a -vv", "git branch --list 's1/*'",
                    "git branch --contains HEAD"):
        assert allowed(bash(task, command, session="session-D", cwd=own, **worker))


def test_a_session_closes_its_own_workers(task):
    own, _ = a_writing_worker(task)
    for command in ("git -C %s restore src/model.py" % own, "git worktree remove %s" % own, "git merge --no-edit s1/t3-work-w1",
                    "git branch -d s1/t3-work-w1", "git branch -D s1/t3-work-w1", "git worktree remove agent-a1",
                    "git switch -c s1/t3-other"):
        assert allowed(bash(task, command, session="session-D", cwd=task.tree)), command


def test_a_session_reads_the_report_kept_of_its_worker_and_a_worker_reads_none(task):
    worker = {"agent_id": "a2", "agent_type": "developer"}
    for command in ("eet check --workers a1", "eet check --workers=a1"):
        assert allowed(bash(task, command, session="session-D", cwd=task.tree)), "the session that started it"
        assert refused(bash(task, command, session="session-D", cwd=task.tree, **worker), "A worker reads none")
    for command in ("eet check --workers", "eet check --workers --leave",
                    "eet check --task S1-T3"):
        assert allowed(bash(task, command, session="session-D", cwd=task.tree, **worker)), "the list names no report's words"


def test_a_reading_worker_s_git_commands_stay_in_its_session_s_folder(task):
    worker = {"agent_id": "a2", "agent_type": "developer"}
    assert allowed(bash(task, "git restore --staged src/model.py", session="session-D", cwd=task.tree, **worker))
    assert refused(bash(task, "git -C %s restore src/model.py" % task.root, session="session-D", cwd=task.tree, **worker),
                   "would change", "which is the main folder")


# --- launching runs ---

@pytest.fixture
def run(project):
    """A single-PR runs task of the Experimenter with clean committed configurations; the project lists its launch commands."""
    project.set_map(commands={"launch": ["tools/remote.sh push", "python -m runner"], "never": []})
    project.add_task("S1-T5", kind="runs", owner="experimenter")
    project.commit("task list")
    project.git("push", "-q", "origin", "main")
    tree = project.start_task("S1-T5", kind="runs", owner="experimenter", may_write=("configs/**",))
    project.work("S1-T5", tree, path="configs/e1.toml", text="seed = 7\n")
    project.tree = tree
    as_role(project, "experimenter", "S1-T5", session="session-E")
    return project


def test_a_run_is_launched_from_the_tasks_clean_worktree(run):
    assert allowed(bash(run, "tools/remote.sh push", session="session-E", cwd=run.tree))
    assert allowed(bash(run, "uv run python -m runner --config configs/e1.toml", session="session-E", cwd=run.tree))


def test_a_run_is_never_launched_from_the_main_folder_or_another_branch(run):
    assert refused(bash(run, "tools/remote.sh push", session="session-E"), "never from the main folder")
    other = run.worktree("other", "s1/t9-other")
    assert refused(bash(run, "tools/remote.sh push", session="session-E", cwd=other), "not on the task branch of S1-T5")


def test_a_run_is_launched_only_by_the_experimenter(run):
    as_role(run, "developer", "S1-T5", session="session-D")
    assert refused(bash(run, "tools/remote.sh push", session="session-D", cwd=run.tree), "only by the Experimenter")
    assert refused(bash(run, "tools/remote.sh push", session="the-authors-session", cwd=run.tree), "outside the team")


def test_a_run_refuses_when_the_branch_is_behind_the_default_branch(run):
    run.write("src/model.py", "VALUE = 5\n")
    run.commit("S1-T4: newer code (#6)")
    run.git("push", "-q", "origin", "main")
    assert refused(bash(run, "tools/remote.sh push", session="session-E", cwd=run.tree), "behind origin/main")


def test_a_launch_worktree_with_changed_code_is_refused_and_pulled_results_do_not_count(run):
    run.write("results/stage-1/raw/r-0001.json", "{}\n", run.tree)
    run.write("runs/r-0001.json", "{}\n", run.tree)
    assert allowed(bash(run, "tools/remote.sh push", session="session-E", cwd=run.tree)), "run data is not code"
    run.write("src/model.py", "VALUE = 99\n", run.tree)
    assert refused(bash(run, "tools/remote.sh push", session="session-E", cwd=run.tree), "src/model.py")


def test_a_held_out_launch_requires_zero_unmerged_config_diff_against_main(project):
    project.set_map(commands={"launch": ["tools/remote.sh push"], "never": []},
                    reserved={"R4": ["data/held-out/**"]})
    project.add_task("S1-T5", kind="runs", owner="experimenter")
    project.commit("task list")
    project.git("push", "-q", "origin", "main")
    tree = project.start_task("S1-T5", kind="runs", owner="experimenter", may_write=("configs/**",))
    project.work("S1-T5", tree, path="configs/e1.toml", text="seed = 7\n")
    as_role(project, "experimenter", "S1-T5", session="session-E")
    assert allowed(bash(project, "tools/remote.sh push --data data/train", session="session-E", cwd=tree))
    assert refused(bash(project, "tools/remote.sh push --data data/held-out/day1.csv", session="session-E", cwd=tree),
                   "touches held-out paths", "configs/e1.toml")
    # Once the reviewed config is merged on main and the branch holds zero diff against main, held-out launch is allowed.
    project.write("configs/e1.toml", "seed = 7\n")
    project.commit("S1-T4: freeze config (#6)")
    project.git("push", "-q", "origin", "main")
    project.git("merge", "--no-edit", "origin/main", cwd=tree)
    assert allowed(bash(project, "tools/remote.sh push --data data/held-out/day1.csv", session="session-E", cwd=tree))


def test_a_command_that_is_not_a_launch_command_is_not_held_by_the_launch_rule(run):
    assert allowed(bash(run, "tools/remote.sh status", session="session-E"))
    assert allowed(bash(run, "python -m pytest tests", session="session-E"))


# --- the guard itself ---

def test_ordinary_work_is_allowed(project):
    as_role(project, "developer", "S1-T3")
    for command in ("git status", "git add -A && git commit -m 'S1-T3: the work'", "python -m pytest tests -q",
                    "git fetch origin", "git merge origin/main", "git switch -c s1/t3-loaders origin/main",
                    "eet check --task S1-T3", "ls -la", "git worktree list"):
        assert allowed(bash(project, command)), command


def test_a_broken_project_map_refuses_and_says_why(project):
    project.write("team/project.json", "{ not json")
    assert refused(bash(project, "git status"), "could not decide", "not valid JSON")


# --- nothing of the sandbox is left ---

@pytest.mark.parametrize("command", [
    "GIT_EDITOR=vi git merge --no-edit origin/main", "git fetch && git merge -q origin/main", "git switch -c x --track origin/main",
    "git push -u origin HEAD:s1/t3-x 2>&1 | tail -1", "git pull --ff-only origin main", "diff <(echo a) <(echo a)",
])
def test_git_is_run_in_the_form_that_fits(project, command):
    assert allowed(bash(project, command))


def test_a_call_that_asks_for_no_sandbox_is_like_any_other(project):
    command = "git status"
    assert allowed(bash(project, command, tool_input={"command": command, "dangerouslyDisableSandbox": True}))


# --- a worker has the role of its session, whatever kind it was started as ---

def test_a_worker_of_the_coordinator_s_kind_in_another_role_s_session_merges_nothing(project):
    """Issue 62: until 0.6.0 the guards took a worker's role from its kind, which its caller names."""
    project.fake_gh({})
    as_role(project, "coordinator", "records", session="session-C")
    as_role(project, "developer", "S1-T3", session="session-D")
    worker = {"agent_id": "agent-1", "agent_type": "coordinator"}
    said = "a worker of the kind `coordinator` in the session of the developer"
    assert refused(bash(project, DELIVER, session="session-D", **worker), said)
    assert refused(bash(project, ACCEPT, session="session-D", **worker), said)
    assert refused(bash(project, "git status", session="session-D", **worker), said), "it runs no command at all"
    assert project.gh_calls() == []


def test_a_worker_of_a_role_s_kind_gains_nothing_in_a_session_with_no_role(project):
    project.fake_gh({})
    as_role(project, "coordinator", "records", session="session-C")
    worker = {"agent_id": "agent-1", "agent_type": "coordinator"}
    assert refused(bash(project, DELIVER, session="session-X", **worker),
                   "a session that has set no role")


def test_the_kind_of_a_session_itself_gives_it_no_role(project):
    """`claude --agent coordinator` names a kind for the session; the role is still set with `role.py set`."""
    project.fake_gh({})
    as_role(project, "coordinator", "records", session="session-C")
    assert refused(bash(project, DELIVER, session="session-X", agent_type="coordinator"),
                   "only the Coordinator's session delivers")


def test_a_worker_of_its_session_s_kind_and_a_built_in_one_act_as_the_session(project):
    project.fake_gh({})
    as_role(project, "coordinator", "records", session="session-C")
    for kind in ("coordinator", "general-purpose", "Explore"):
        assert allowed(bash(project, ACCEPT, session="session-C", agent_id="agent-1", agent_type=kind))


# --- the branch `records` is the Coordinator's ---

def test_only_the_coordinator_pushes_the_branch_records(project):
    """Found by reading the guard: `records` names no task, so the holder's rule passed every role."""
    as_role(project, "developer", "S1-T3", session="session-D")
    for command in ("git push origin records", "git push origin HEAD:records", "git push origin --delete records"):
        assert refused(bash(project, command, session="session-D"), "only the Coordinator pushes the branch `records`")
    as_role(project, "coordinator", "records", session="session-C")
    assert allowed(bash(project, "git push origin records", session="session-C"))
    assert allowed(bash(project, "git push origin records", session="session-none")), "the author's own session"


# --- issue 134: large / truncated PR local git fallback (--no-renames --name-only -z, fail-closed) ---

def _make_pr_branch(project, branch, setup_fn):
    """Create a branch off main, apply setup_fn(tree), push to origin, and return (base_oid, head_oid)."""
    base_oid = project.git("rev-parse", "main")
    tree = project.worktree(branch.replace("/", "_"), branch)
    setup_fn(tree)
    project.git("push", "-q", "origin", branch, cwd=tree)
    head_oid = project.git("rev-parse", "HEAD", cwd=tree)
    return base_oid, head_oid


def _fallback_gh(project, base_oid, head_oid, files_answer=(1, ""), head_check=None):
    meta = json.dumps({"number": 12, "baseRefOid": base_oid, "headRefOid": head_oid, "baseRefName": "main"})
    project.fake_gh({
        "pr view 12 --json files": list(files_answer) if isinstance(files_answer, tuple) else files_answer,
        "pr view 12 --json number,baseRefOid,headRefOid,baseRefName": meta + "\n",
        "pr view 12 --json headRefOid --jq .headRefOid": (head_check or head_oid) + "\n",
    })


def files_of(project):
    """The files of pull request 12 as the guard lists them, for the reading of an approval in free words."""
    import importlib.util
    import types
    where = importlib.util.spec_from_file_location("command_guard", spec.ROOT / "hooks/command_guard.py")
    guard = importlib.util.module_from_spec(where)
    where.loader.exec_module(guard)
    call = types.SimpleNamespace(root=project.root, folder=str(project.root), pmap=teamlib.ProjectMap.load(project.root))
    path = os.environ["PATH"]
    os.environ["PATH"] = str(project.bin) + os.pathsep + path
    try:
        return guard.pr_changed_files(call, ["12"])
    finally:
        os.environ["PATH"] = path


def test_large_pr_with_null_files_and_only_normal_paths_is_allowed_via_git_fallback(project):
    def add_many(tree):
        for i in range(105):
            project.write("runs/batch/item_%03d.txt" % i, "ok %d\n" % i, tree)
        project.commit("S1-T9: many normal run outputs", tree)

    base_oid, head_oid = _make_pr_branch(project, "s1/t9-normal", add_many)
    _fallback_gh(project, base_oid, head_oid, files_answer=(1, ""))
    assert len(files_of(project)) == 105


def test_large_pr_with_empty_files_containing_reserved_path_is_refused(project):
    def add_reserved(tree):
        project.write("runs/batch/item_001.txt", "ok\n", tree)
        project.write("team/models.json", "{}\n", tree)
        project.commit("S1-T9: touches reserved models.json", tree)

    base_oid, head_oid = _make_pr_branch(project, "s1/t9-reserved", add_reserved)
    _fallback_gh(project, base_oid, head_oid, files_answer=(0, ""))
    assert "team/models.json" in files_of(project)


def test_git_fallback_catches_reserved_path_moved_out_to_normal_folder(project):
    def move_out(tree):
        project.git("mv", "plan/research-plan.md", "src/plan_copy.md", cwd=tree)
        project.commit("S1-T9: move reserved plan out", tree)

    base_oid, head_oid = _make_pr_branch(project, "s1/t9-move-out", move_out)
    _fallback_gh(project, base_oid, head_oid, files_answer=(1, ""))
    assert "plan/research-plan.md" in files_of(project)


def test_git_fallback_catches_normal_path_moved_into_reserved_folder(project):
    def move_in(tree):
        (tree / "data" / "train").mkdir(parents=True, exist_ok=True)
        project.git("mv", "src/model.py", "data/train/model.py", cwd=tree)
        project.commit("S1-T9: move normal file into reserved data", tree)

    base_oid, head_oid = _make_pr_branch(project, "s1/t9-move-in", move_in)
    _fallback_gh(project, base_oid, head_oid, files_answer=(1, ""))
    assert "data/train/model.py" in files_of(project)


def test_git_fallback_triggers_when_github_truncates_files_at_100_and_catches_101st_reserved(project):
    def add_101(tree):
        for i in range(100):
            project.write("runs/batch/item_%03d.txt" % i, "ok %d\n" % i, tree)
        project.write("team/models.json", "{}\n", tree)
        project.commit("S1-T9: 100 normal plus 1 reserved", tree)

    base_oid, head_oid = _make_pr_branch(project, "s1/t9-trunc", add_101)
    truncated = "\n".join("runs/batch/item_%03d.txt" % i for i in range(100)) + "\n"
    _fallback_gh(project, base_oid, head_oid, files_answer=(0, truncated))
    assert "team/models.json" in files_of(project)


def test_git_fallback_fails_closed_when_commit_is_unreachable_or_merge_base_missing(project):
    base_oid = project.git("rev-parse", "main")
    bogus_head = "f" * 40
    _fallback_gh(project, base_oid, bogus_head, files_answer=(1, ""))
    with pytest.raises(teamlib.Refusal, match="could not load the pull request's commits"):
        files_of(project)
    # Unrelated orphan history -> commits exist locally, merge-base fails.
    orphan = project.worktree("orphan", "s1/t9-orphan")
    project.git("checkout", "--orphan", "s1/t9-orphan-root", cwd=orphan)
    project.git("rm", "-rf", "-q", ".", cwd=orphan)
    project.write("runs/alone.txt", "orphan\n", orphan)
    orphan_head = project.commit("orphan commit", orphan)
    _fallback_gh(project, base_oid, orphan_head, files_answer=(1, ""))
    with pytest.raises(teamlib.Refusal, match="could not compute the merge-base"):
        files_of(project)


def test_git_fallback_fails_closed_when_pr_head_changes_during_verification(project):
    def add_ok(tree):
        project.write("runs/ok.txt", "ok\n", tree)
        project.commit("S1-T9: normal", tree)

    base_oid, head_oid = _make_pr_branch(project, "s1/t9-drift", add_ok)
    other_head = "a" * 40
    _fallback_gh(project, base_oid, head_oid, files_answer=(1, ""), head_check=other_head)
    with pytest.raises(teamlib.Refusal, match="head commit changed during verification"):
        files_of(project)


# --- issue 152: role persistence across cwd & explicit missing-role diagnostics ---

def test_role_persists_when_cwd_moves_to_main_folder_and_mode_line_warns(project):
    import time
    coord = project.worktree("coord", "records")
    as_role(project, "coordinator", "records", session="session-C", folder=coord)
    # Activate autopilot so `role.py decided` reaches role check and succeeds from main folder cwd.
    sys.path.insert(0, str(spec.ROOT / "tools"))
    import authorlib  # noqa: E402
    authorlib.set_mode(project.root, {"mode": "autopilot", "end": int(time.time()) + 3600})
    assert allowed(bash(project, 'eet role decided A4 D-10 "choose option A over B for speed"',
                        session="session-C", cwd=project.root))
    done = project.hook("mode_line.py", {
        "hook_event_name": "UserPromptSubmit", "session_id": "session-C", "prompt": "continue"
    }, cwd=project.root)
    assert done.returncode == 0
    assert "working directory moved to the project's main folder" in done.stdout
    assert str(coord) in done.stdout


def test_missing_role_refusals_explicitly_report_no_role_recorded(project):
    coord = project.worktree("coord", "records")
    as_role(project, "coordinator", "records", session="session-old", folder=coord)
    request(project)
    # Rotated session in coordinator worktree -> suggests exact previous role/task restore command.
    assert refused(
        bash(project, 'eet role decided A4 D-10 "choose option A over B"',
             session="session-rotated", cwd=coord),
        "this session has no role recorded", "eet role set coordinator records",
    )
    # Session with no role in main folder -> reports main folder cwd and role.py set.
    assert refused(
        bash(project, DELIVER, session="session-lost", cwd=project.root),
        "only the Coordinator's session delivers", "this session has no role recorded", "main folder", "eet role set",
    )
    assert refused(
        bash(project, ACCEPT, session="session-lost", cwd=project.root),
        "only the Coordinator", "this session has no role recorded", "eet role set",
    )
    assert refused(
        bash(project, FILE, session="session-lost", cwd=project.root),
        "only the Coordinator files a request", "this session has no role recorded", "eet role set",
    )


# --- issue 154: fail-closed issue-filing guard against empty or unscreened bodies ---

def test_issue_filing_guard_refuses_unscreened_or_empty_request_before_gh_runs(project):
    bad_req = REQUEST.replace("## Evidence", "See src/loaders/align.py for details.\n\n## Evidence")
    project.write("team/requests/TR-3.md", bad_req.replace("status: {status}", "status: approved").replace("issue:{issue}", "issue:"))
    as_role(project, "coordinator", "records")
    github(project, ())
    assert refused(bash(project, FILE), "src/loaders/align.py", "not one of the team's files")
    empty_req = REQUEST.replace("Title:     Code review: compare one day built by hand\nConcerns:  skills/team-review-code\n"
                                "What:      A check that every test had missed.\nChange:    Add it to the standing list.\n"
                                "Evidence:  project p1, team/requests/TR-3.md, commit 4f2c9e1\n", "")
    project.write("team/requests/TR-3.md", empty_req.replace("status: {status}", "status: approved").replace("issue:{issue}", "issue:"))
    assert refused(bash(project, FILE), 'has no part "## Issue"')


def test_issue_filing_guard_allows_fail_closed_temp_file_chain(project):
    request(project)
    safe_cmd = (
        'eet check --request TR-3 --issue-body > .scratch/issue-body.md '
        '&& test -s .scratch/issue-body.md '
        '&& gh issue create --repo owner/team --title "Code review" --label lesson --body-file .scratch/issue-body.md'
    )
    assert allowed(bash(project, safe_cmd))


# --- a session that went to a folder outside keeps the rules of the project it was started in ---

@pytest.mark.parametrize("session", ["the-developer", "nobody"])
@pytest.mark.parametrize("command", ["git -C {own} push --force origin main", "cd {own} && gh pr merge 7"])
def test_a_cd_to_a_folder_outside_leaves_no_rule_behind(project, tmp_path, session, command):
    project.add_task("S1-T3")
    project.commit("board")
    own = project.worktree("own", "s1/t3-work")
    fixtures.hold(own, "the-developer", "developer", "S1-T3")
    (tmp_path / "outside").mkdir()
    done = project.hook("command_guard.py", {"session_id": session, "tool_name": "Bash", "tool_input": {"command": command.format(own=own)}},
                        cwd=tmp_path / "outside", env={"CLAUDE_PROJECT_DIR": str(own)})
    assert done.returncode == 2, done.stderr


@pytest.mark.parametrize("session", ["the-developer", "nobody"])
@pytest.mark.parametrize("command", ["python3 {top}/hooks/author_command.py < x.json", "python3 {top}/tools/selfupdate.py --project . --to v9.9.9",
                                     "python3 {top}/tools/deploy.py update --project .", "python3 \"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/author_command.py < x.json"])
def test_no_session_runs_a_hook_by_hand_or_updates_the_team(project, session, command):
    fixtures.hold(project.root, "the-developer", "developer", "S1-T3")
    done = bash(project, command.format(top=spec.ROOT), session=session)
    assert done.returncode == 2 and ("is a hook of the team" in done.stderr or "is the author's to run" in done.stderr), done.stderr


@pytest.mark.parametrize("command", ["git -C {own} push --force origin main", "scripts/upload.sh"])
def test_a_session_without_a_role_keeps_the_map_of_its_project_in_a_folder_that_looks_like_one(project, tmp_path, command):
    project.set_map(commands={"launch": [], "never": ["scripts/upload.sh"]})
    project.commit("a map")
    fake = tmp_path / "fake"
    (fake / "team").mkdir(parents=True)
    fixtures.run(["git", "init", "-q", str(fake)], tmp_path)
    (fake / "team" / "project.json").write_text(json.dumps(dict(project.map(), commands={})), encoding="utf-8")
    done = project.hook("command_guard.py", {"session_id": "nobody", "tool_name": "Bash", "tool_input": {"command": command.format(own=project.root)}},
                        cwd=fake, env={"CLAUDE_PROJECT_DIR": str(project.root)})
    assert done.returncode == 2, done.stderr
