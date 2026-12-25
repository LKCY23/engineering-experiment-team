"""How the team brings its own work to the default branch: checked, merged at one commit, and looked at after it landed
(docs/task-workflow.md, Section 13.4).

Every merge of the team goes through `deliver`: the Coordinator's command `deliver.py`, the author's `/team-approve`, the
page, and an update of the team. It promises something about the team's own deliveries and nothing about anybody else's:
a pull request that is none of the team's is judged by the project's own checks and by the author.

What is asked of GitHub is asked of the project's own folder. What is checked is checked in a scratch repository that
borrows the project's objects: no worktree, no branch and no remote-tracking branch of the project changes.

`check.py`, `teamlib.py` and `authorlib.py` do not import this file at load: CI runs them from a folder of their own.
"""
from __future__ import annotations

import contextlib
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path

import authorlib
import check
import slots
import teamlib

SHA = re.compile(r"[0-9a-f]{40}")
VIEW = ("number,title,state,isDraft,headRefOid,headRefName,baseRefName,statusCheckRollup,mergeCommit")
TICKETS = "deliveries"
LOOK_WAIT = 40        # seconds that a guard gives the look at the default branch as work begins
TICKET_LIFE = 60.0   # seconds between the guard that saw the command and the command itself
QUIET = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull, "GIT_LFS_SKIP_SMUDGE": "1", "GIT_TERMINAL_PROMPT": "0"}


class Refused(teamlib.TeamError):
    """Why a pull request is not delivered. Nothing was merged."""


class Pending(Refused):
    """Nothing stands against it but a check that has not finished: the same delivery may pass later."""


class Pull:
    """A pull request as GitHub has it at one moment."""

    def __init__(self, data):
        self.number = int(data.get("number") or 0)
        self.title = data.get("title") or ""
        self.state = (data.get("state") or "").upper()
        self.draft = bool(data.get("isDraft"))
        self.head = data.get("headRefOid") or ""
        self.branch = data.get("headRefName") or ""
        self.base = data.get("baseRefName") or ""
        self.checks = authorlib.check_states(data.get("statusCheckRollup") or [])
        self.landed = (data.get("mergeCommit") or {}).get("oid") or ""


def gh(root, *args, run=subprocess.run, timeout=120):
    return authorlib._gh(root, *args, run=run, timeout=timeout)


def look(root, number, run=subprocess.run):
    pull = Pull(json.loads(gh(root, "pr", "view", str(number), "--json", VIEW, run=run)))
    if pull.number != int(number) or not SHA.fullmatch(pull.head):
        raise Refused("GitHub's answer on PR %s names no pull request and commit that can be used" % number)
    return pull


# ---------------------------------------------------------------------------
# the scratch repository


class Scratch:
    """A repository of its own in a temporary folder, which reads the project's objects and writes none of its refs."""

    def __init__(self, root, pmap, place):
        self.root, self.pmap, self.place = Path(root), pmap, Path(place)
        self.main = "refs/remotes/%s/%s" % (pmap.remote, pmap.default_branch)

    def git(self, *args, check=True):
        done = subprocess.run(["git", "-C", str(self.place), "-c", "core.quotePath=false", "-c", "core.hooksPath=" + os.devnull,
                               "-c", "advice.detachedHead=false", *args], capture_output=True, encoding="utf-8",
                              errors="surrogateescape", env=dict(os.environ, **QUIET))
        if check and done.returncode != 0:
            raise Refused("git %s: %s" % (" ".join(args[:3]), done.stderr.strip()[-300:]))
        return done

    def out(self, *args, check=True):
        return self.git(*args, check=check).stdout.rstrip("\n")

    def begin(self):
        done = subprocess.run(["git", "init", "-q", "--template=", str(self.place)], capture_output=True, text=True)
        if done.returncode != 0:
            raise Refused("no scratch repository could be made: " + done.stderr.strip())
        objects = teamlib.common_dir(self.root).resolve() / "objects"
        (self.place / ".git" / "objects" / "info").mkdir(parents=True, exist_ok=True)
        (self.place / ".git" / "objects" / "info" / "alternates").write_text(str(objects) + "\n", encoding="utf-8")
        if (objects.parent / "shallow").is_file():
            shutil.copyfile(objects.parent / "shallow", self.place / ".git" / "shallow")
        url = teamlib.git(self.root, "remote", "get-url", self.pmap.remote)
        self.git("remote", "add", self.pmap.remote, url)
        return self

    def bring(self, *refs):
        """Fetch refs of the remote into the project's objects, and write no ref there. Returns {ref: commit}."""
        listed = teamlib.git(self.root, "ls-remote", self.pmap.remote, *refs)
        found = {ref: commit for commit, ref in (line.split("\t", 1) for line in listed.split("\n") if "\t" in line) if ref in refs}
        if found:
            teamlib.git(self.root, "fetch", "--quiet", "--no-tags", "--no-write-fetch-head", "--refmap=", self.pmap.remote, *sorted(found))
        for ref, commit in found.items():
            if self.git("cat-file", "-e", commit + "^{commit}", check=False).returncode != 0:
                raise Refused("%s moved while it was fetched. Run the delivery again" % ref)
        return found

    def default_tip(self):
        """The tip of the default branch as the remote has it now."""
        ref = "refs/heads/" + self.pmap.default_branch
        tip = self.bring(ref).get(ref)
        if not tip:
            raise Refused("the remote has no branch %s" % self.pmap.default_branch)
        self.git("update-ref", self.main, tip)
        return tip

    def check_out(self, pull):
        """The pull request's own state, on a branch of its name, beside the default branch and `records` as they are."""
        ref, records = "refs/pull/%d/head" % pull.number, "refs/heads/records"
        found = self.bring(ref, records)
        if found.get(ref) != pull.head:
            raise Refused("PR %d is at %s on GitHub, and its commit there is %s. Run the delivery again"
                          % (pull.number, pull.head[:12], str(found.get(ref))[:12]))
        if records in found:
            self.git("update-ref", "refs/remotes/%s/records" % self.pmap.remote, found[records])
        self.git("update-ref", "refs/remotes/%s/%s" % (self.pmap.remote, pull.branch), pull.head)
        self.git("checkout", "-q", "-B", pull.branch, pull.head)

    def changed(self, first, second):
        """The files that differ between two commits, a renamed one under both its names."""
        return [name for name in self.git("diff", "--no-renames", "--name-only", "-z", first, second).stdout.split("\0") if name]

    def fork(self, first, second):
        found = self.out("merge-base", first, second, check=False)
        if not SHA.fullmatch(found):
            raise Refused("%s and %s share no commit" % (first[:12], second[:12]))
        return found

    def merged_tree(self, onto, head):
        """The tree of a clean merge, or None where the two are in conflict."""
        done = self.git("merge-tree", "--write-tree", onto, head, check=False)
        tree = done.stdout.split("\n")[0].strip()
        if done.returncode == 1:
            return None
        if done.returncode != 0 or not SHA.fullmatch(tree):
            raise Refused("git could not compute the merge (git 2.38 or later is needed): " + done.stderr.strip()[-300:])
        return tree


@contextlib.contextmanager
def scratch(root, pmap):
    place = tempfile.mkdtemp(prefix="team-delivery-")
    try:
        yield Scratch(root, pmap, place).begin()
    finally:
        shutil.rmtree(place, ignore_errors=True)


# ---------------------------------------------------------------------------
# what kind of pull request it is


def task_folders(pmap, files):
    """The task folders that a list of files lies in."""
    tasks = pmap.path("tasks").rstrip("/") + "/"
    return sorted({name[len(tasks):].split("/", 1)[0] for name in files if name.startswith(tasks) and "/" in name[len(tasks):]})


def kind_of(place, pmap, branch, files):
    """("task", its id), or ("records" | "deployment" | "ordinary", None): by what it changes, and not by what it is called.

    The one name that counts is the branch `records`, which only the Coordinator pushes; and there every file has to be
    one of the Coordinator's records. So work that was not reviewed is a task's under any name.
    """
    if branch == "records":
        outside = check.outside_the_records(check.Project(place.place), files)
        if outside:
            raise Refused("this is the branch `records`, and %s is not one of the Coordinator's records" % ", ".join(outside[:4]))
        return "records", None
    folders = task_folders(pmap, files)
    if len(folders) > 1:
        raise Refused("it changes the folders of %d tasks (%s), and one pull request brings one task" % (len(folders), ", ".join(folders[:4])))
    if folders:
        if not teamlib.TASK_ID.fullmatch(folders[0]):
            raise Refused("it changes %s/%s, which is no task's folder" % (pmap.path("tasks"), folders[0]))
        return "task", folders[0]
    if any(teamlib.is_deployed(name) or name == teamlib.LOCK_FILE for name in files):
        return "deployment", None
    return "ordinary", None


# ---------------------------------------------------------------------------
# what stands against it


def judge_checks(pull, names):
    """The project's checks that a delivery waits for. One that GitHub does not show has not passed."""
    failed, waiting = [], []
    for name in names:
        state = pull.checks.get(name)
        if state == "SUCCESS":
            continue
        if not state or state in authorlib.UNFINISHED_CODES:
            waiting.append("`%s` %s" % (name, "is not reported" if not state else "has not finished"))
        else:
            failed.append("`%s` says %s" % (name, state.lower()))
    if failed:
        raise Refused("a check has not passed: %s" % ", ".join(failed + waiting))
    if waiting:
        raise Pending("a check has not passed yet: %s" % ", ".join(waiting))


def judge_task(place, task_id):
    """The review, and the checks of the task: on the pull request's own state, by the tool of the installed team."""
    try:
        project = check.Project(place.place)
        gate = check.merge_gate(project, task_id)
        if not gate.ok():
            raise Refused("the review does not cover it: " + _first_failures(gate))
        checked = check.task_checks(project, task_id)
    except Refused:
        raise
    except teamlib.TeamError as why:
        raise Refused("the records of %s cannot be checked: %s" % (task_id, why)) from why
    checked.failures[10] = []  # GitHub's checks are judged by `judge_checks`, which tells failed from unfinished
    if not checked.ok():
        raise Refused("a check of the task fails: " + _first_failures(checked))


def _first_failures(report):
    found = ["%d. %s" % (number, message) for number, messages in sorted(report.failures.items()) for message in messages]
    return "; ".join(found[:3]) + (" (and %d more)" % (len(found) - 3) if len(found) > 3 else "")


def inputs_of(place, pmap, task_id):
    """(the paths, the tasks, what is named and cannot be followed) that the brief in force names under `inputs`."""
    return teamlib.Task.in_worktree(place.place, pmap, task_id).follow_inputs(pmap)


def moved_over(place, since, tip, files, inputs):
    """What the default branch changed since the branch point that the review rests on: the pull request's own files, by
    either name of a renamed one, and the declared inputs. Where nothing is, the review stands."""
    if since == tip:
        return []
    own, found = set(files), []
    for name in place.changed(since, tip):
        if name in own or any(name == path or name.startswith(path + "/") or teamlib.matches_any(name, [path]) for path in inputs):
            found.append(name)
    return found


def judge_rules(root, place, pull, files):
    """What the Coordinator may not merge without the author, and what it decides in the author's place.

    Raises where the author is asked; returns the sentence of rule A3 for the author's review, or None. The rules are
    read from the default branch, so that a pull request does not change the rules it is judged by.
    """
    pmap = teamlib.ProjectMap.at(place.place, place.main)
    touched = sorted({name + " (" + ", ".join(classes) + ")" for name in files for classes in [pmap.reserved_classes(name)] if classes})
    decided = None
    if touched:
        decided = _open_to_the_coordinator(root, pmap, pull, files, touched)
    path = pmap.data.get("paths", {}).get("delegations")
    if path in files:
        found = teamlib.delegation_edits(teamlib.show(place.place, place.main, path) or "", teamlib.show(place.place, pull.head, path) or "",
                                         lambda text: authorlib.approved(root, text))
        if found:
            raise Refused("this pull request is reserved: in the delegations file, %s. The author merges it. Put it on the author's "
                          "list: /team-approve G-<number> approves an entry" % "; ".join(found[:6]))
    _standing_lessons(place, pmap, pull, files)
    notes = [name for name in files if teamlib.is_stage_note(pmap, name)]
    if notes and pull.branch == "records":
        raise Refused("this pull request is reserved: it sets a stage note to accepted (%s), and the author's merge is the "
                      "acceptance. Put it on the author's list" % ", ".join(notes[:3]))
    return decided


def _open_to_the_coordinator(root, pmap, pull, files, touched):
    """Rule A3 (autopilot) or standing allow-reserved (manual). What waits is what touches a hard limit (R1, R4, sealed),
    what the project map keeps waiting, and in manual mode a `records` pull request that changes the research plan."""
    kept = authorlib.autopilot_of(pmap).get("wait", [])
    closed = [name for name in files if teamlib.matches_any(name, pmap.sealed) or pmap.reserved_classes(name)
              and (set(authorlib.NEVER_AUTOPILOT) & set(pmap.reserved_classes(name)) or teamlib.matches_any(name, kept))]
    why = "it changes %s" % "; ".join(touched[:8])
    current = authorlib.mode(root)
    why_not = current.rule("A3", pmap)
    classes = {group for name in files for group in pmap.reserved_classes(name)}
    standing = not current.autopilot and bool(current.allowed_reserved) and classes <= set(current.allowed_reserved)
    if closed or (why_not and not standing):
        raise Refused("this pull request is reserved: %s. The author merges it%s. Put it on the author's list with its classes and "
                      "the log entries it rests on"
                      % (why, " in every mode, because of %s" % ", ".join(sorted(closed)[:4]) if closed else ": " + why_not))
    if standing and pull.branch == "records" and any(teamlib.is_the_plan(pmap, name) for name in files):
        raise Refused("this pull request is reserved: %s. In manual mode a `records` pull request that changes the research plan "
                      "waits for the author" % why)
    return "\"%s\" at %s%s; it changes %s" % (pull.title, pull.head[:7], " (manual allow-reserved)" if standing else "", "; ".join(touched[:4]))


def _standing_lessons(place, pmap, pull, files):
    try:
        folder = pmap.path("lessons")
    except teamlib.TeamError:
        return
    problems = []
    for path in files:
        if path.startswith(folder + "/") and path.endswith(".md"):
            before, after = teamlib.show(place.place, place.main, path) or "", teamlib.show(place.place, pull.head, path) or ""
            problems += ["%s: %s" % (path, item) for item in teamlib.standing_lesson_edits(before, after)]
    if problems:
        raise Refused("this pull request is reserved: %s. Standing lessons are the author's rules, so the author merges it in every "
                      "mode. Put it on the author's list" % "; ".join(problems[:4]))


# ---------------------------------------------------------------------------
# delivering


class Outcome:
    """What came of a delivery that reached the default branch."""

    def __init__(self, pull, kind, tasks, commit, problem):
        self.pull, self.kind, self.tasks, self.commit, self.problem = pull, kind, tasks, commit, problem

    @property
    def certified(self):
        return self.problem is None

    def line(self):
        said = "PR %d \"%s\" is merged at %s, as %s" % (self.pull.number, self.pull.title, self.pull.head[:7], self.commit[:7])
        if self.certified:
            return said + ". What landed is exactly what was checked"
        return said + ", and it is UNCERTIFIED: %s. Tasks that name it as an input wait until the author accepts it with " \
                      "`/team-approve PR %d`" % (self.problem, self.pull.number)


def message(root, pull, kind, task, reviewed, authority, checks):
    """The squash commit: its title is the pull request's, and its fields say what the merge rests on."""
    fields = [("Kind", kind)] + ([("Task", task), ("Review", reviewed[0]), ("Reviewed-Commit", reviewed[1])] if task else [])
    fields += [("Delivered-Head", pull.head), ("Checks", ", ".join(checks) or "none, by the project map"), ("Authority", authority),
               ("Team-Version", teamlib.team_version(root))]
    return "%s (#%d)" % (pull.title, pull.number), "\n".join("%s: %s" % field for field in fields)


def fields_of(text):
    """The fields that a delivery wrote into a squash commit."""
    return {name: value.strip() for name, value in re.findall(r"(?m)^([A-Z][A-Za-z-]+): (.+)$", text)}


def _review_of(place, pmap, task_id):
    this = teamlib.Task.in_worktree(place.place, pmap, task_id)
    name = "review-%d.md" % this.rounds("review")[-1]
    return name, str(this.record(name)[0].get("commit") or "")


def deliver(root, number, head, by="coordinator", session="", still_mine=None, run=subprocess.run):
    """Check a pull request, merge it at exactly `head`, and compare what landed with what was checked.

    `by` is who stands behind it: the Coordinator, held by the rules on what is reserved, or the author, whose own word it
    is. Neither merges a task that the Reviewer has not passed. `still_mine` is asked once more right before the merge and
    raises where the caller may not deliver any more. Raises `Refused`, or `Pending`, where nothing was merged.
    """
    root = Path(root)
    if not SHA.fullmatch(str(head or "")):
        raise Refused("a delivery names the whole commit, 40 characters")
    pmap = teamlib.ProjectMap.load(root)
    pull = look(root, number, run)
    word = authorlib.approved_pulls(root).get(pull.number)
    if word and (word != pull.head or pull.state == "CLOSED"):  # the author's word was for another commit, or for nothing any more
        authorlib.drop_pull(root, pull.number, word)
    if pull.head != head:
        raise Refused("PR %d is at %s, and not at %s: it changed since it was looked at" % (pull.number, pull.head[:12], head[:12]))
    with scratch(root, pmap) as place:
        if pull.state == "MERGED":
            return settle(root, place, pull, session)
        if pull.state != "OPEN" or pull.draft:
            raise Refused("PR %d is %s" % (pull.number, "a draft" if pull.draft and pull.state == "OPEN" else pull.state.lower() or "not open"))
        if pull.base != pmap.default_branch:
            raise Refused("PR %d would be merged into %s, and not into %s" % (pull.number, pull.base or "?", pmap.default_branch))
        tip = place.default_tip()
        place.check_out(pull)
        point = place.fork(tip, pull.head)
        files = place.changed(point, pull.head)
        if not files:
            raise Refused("PR %d changes no file" % pull.number)
        try:
            rules = teamlib.ProjectMap.at(place.place, place.main)
        except teamlib.TeamError:
            rules = teamlib.ProjectMap.load(place.place)  # the first installation: only the pull request has a map
        kind, task = kind_of(place, rules, pull.branch, files)
        approved = by == "author" or authorlib.approved_pull(root, pull.number, pull.head)
        if kind in ("ordinary", "deployment") and not approved:
            raise Refused("PR %d is %s, so the Coordinator does not deliver it: the author merges it" % (
                pull.number, "none of the team's deliveries: it changes no task's folder" if kind == "ordinary" else "a change of the team's own files"))
        reviewed, inputs = None, []
        if kind == "task":
            judge_task(place, task)
            reviewed = _review_of(place, rules, task)
            inputs, needed, _ = inputs_of(place, rules, task)
            if needed:
                look_over(root, place, tip, run)  # what it rests on may have been merged by hand a minute ago
            held = holds(root, needed)
            if held:
                raise Refused("it rests on work that is not certified: %s" % "; ".join(held))
        elif kind == "records":
            report = check.team_check(check.Project(place.place))
            if not report.ok():
                raise Refused("a check of the project fails: " + _first_failures(report))
        decided = None if approved else judge_rules(root, place, pull, files)

        def settled_against(now):
            """What depends on the default branch: whether the review stands, and whether the merge is clean."""
            over = moved_over(place, point, now, files, inputs) if kind == "task" else []
            if over:
                raise Refused("%s changed %s since the branch was cut, which this work changes or rests on. The owner merges %s in, "
                              "and the Reviewer looks again" % (pmap.default_branch, ", ".join(over[:4]), pmap.default_branch))
            if place.merged_tree(now, pull.head) is None:
                raise Refused("it is in conflict with %s. The owner merges %s in%s" % (
                    pmap.default_branch, pmap.default_branch, ", and the Reviewer looks again" if kind == "task" else ""))
        settled_against(tip)
        judge_checks(pull, rules.delivery_checks)

        # Once more, right before the merge: minutes may have passed. GitHub itself holds the merge to this commit.
        if still_mine is not None:
            still_mine()
        again = look(root, number, run)
        if (again.head, again.state, again.draft, again.base) != (pull.head, "OPEN", False, pull.base):
            raise Refused("PR %d changed while it was checked. Nothing was merged" % pull.number)
        judge_checks(again, rules.delivery_checks)
        settled_against(place.default_tip())
        authority = "the author" if by == "author" else "the Coordinator, approved by the author" if approved else \
            "the Coordinator, by rule A3" if decided else "the Coordinator"
        subject, body = message(root, pull, kind, task, reviewed, authority, rules.delivery_checks)
        done = authorlib._run_cmd(root, ["gh", "pr", "merge", str(pull.number), "--squash", "--match-head-commit", pull.head,
                                         "--subject", subject, "--body", body], run=run, timeout=180)
        after = _after_the_merge(root, number, run) if done.returncode == 0 else look(root, number, run)
        if after.state != "MERGED":
            raise Refused("GitHub did not merge PR %d: %s" % (pull.number, (done.stderr or done.stdout or "no reason given").strip()[-300:]))
        if decided:
            authorlib.decided(root, "A3", "PR %d" % pull.number, decided, session)
        return settle(root, place, after, session)


def _after_the_merge(root, number, run):
    """The pull request once GitHub shows the commit it was merged as: that may come a moment later."""
    for attempt in range(6):
        pull = look(root, number, run)
        if pull.state == "MERGED" and pull.landed:
            break
        time.sleep(0.5 * attempt)
    return pull


def settle(root, place, pull, session=""):
    """After the merge, however often: compare what landed with what was delivered, and keep the answer."""
    if not SHA.fullmatch(pull.landed):
        raise Refused("PR %d is merged, and GitHub does not name its commit yet. Run the same delivery again: it merges nothing twice"
                      % pull.number)
    place.default_tip()
    found = place.bring("refs/pull/%d/head" % pull.number)
    kind, tasks, problem = judge_landed(place, pull.landed, pull.number, found.get("refs/pull/%d/head" % pull.number), pull.branch)
    fields = fields_of(place.out("show", "-s", "--format=%B", pull.landed, check=False))
    if "rule A3" in fields.get("Authority", "") and not authorlib.was_decided(root, "A3", "PR %d" % pull.number):
        authorlib.decided(root, "A3", "PR %d" % pull.number, "\"%s\" at %s" % (pull.title, pull.head[:7]), session)
    authorlib.drop_pull(root, pull.number)
    keep_landed(root, {pull.landed: landed_entry(pull.number, kind, tasks, problem)})
    return Outcome(pull, kind, tasks, pull.landed, problem)


def deliver_for_the_author(root, number, head, session="", run=subprocess.run):
    """(what came of it, the outcome or None where it waits): the author's word, kept before anything else is done.

    Where only an unfinished check stands against it, or GitHub cannot be reached, the word stays, and the Coordinator, or the
    wait after an update of the team, delivers with it. Where the pull request itself is refused, it is taken back.
    """
    authorlib.approve_pull(root, number, head)
    try:
        outcome = deliver(root, number, head, by="author", session=session, run=run)
    except teamlib.TeamError as why:
        if isinstance(why, Refused) and not isinstance(why, Pending):
            authorlib.drop_pull(root, number)
            raise
        return ("approved at this commit, and not merged yet: %s. It is delivered once every check has passed; a further commit ends "
                "the approval" % why), None
    return ("merged" if outcome.certified else "merged, and UNCERTIFIED: " + outcome.problem), outcome


# ---------------------------------------------------------------------------
# what landed: certified, or not


def kind_landed(place, files, branch):
    """(what it was, the tasks whose folders it changed): by the files alone. A commit's own text says nothing here, since a
    merge by hand carries whatever its author or its commits wrote."""
    pmap = place.pmap
    folders = task_folders(pmap, files)
    records = pmap.writes("coordinator") + [pmap.data["paths"][name].rstrip("/") + "/**" for name in ("tasks", "archive")
                                            if pmap.data.get("paths", {}).get(name)]
    if branch == "records" and all(teamlib.matches_any(name, records) or teamlib.is_the_plan(pmap, name)
                                   or teamlib.is_stage_note(pmap, name) for name in files):
        return "records", []
    if folders:
        return "task", folders
    return "deployment" if any(teamlib.is_deployed(name) or name == teamlib.LOCK_FILE for name in files) else "ordinary", []


def judge_landed(place, commit, number, head, branch=None):
    """(kind, tasks, why it is not certified or None) of a commit on the default branch that a pull request became."""
    pmap = place.pmap
    if place.git("merge-base", "--is-ancestor", commit, place.main, check=False).returncode != 0:
        return "unknown", [], "its commit %s is not on %s" % (commit[:12], pmap.default_branch)
    parents = place.out("show", "-s", "--format=%P", commit).split()
    kind, tasks = kind_landed(place, place.changed(parents[0], commit) if parents else [], branch)
    fields = fields_of(place.out("show", "-s", "--format=%B", commit))
    if not fields.get("Delivered-Head"):
        return kind, tasks, "it was merged by hand, and not by a delivery of the team" if kind == "task" else None
    if len(parents) != 1:
        return kind, tasks, "it did not land as one squash commit"
    if kind == "task" and tasks != [fields.get("Task")]:
        return kind, tasks, "the commit names %s, and changes the folder of %s" % (fields.get("Task") or "no task", ", ".join(tasks))
    if head != fields["Delivered-Head"]:
        return kind, tasks, "its commit names %s as delivered, and the pull request is at %s" % (fields["Delivered-Head"][:12], str(head)[:12])
    if place.merged_tree(parents[0], head) != place.out("rev-parse", commit + "^{tree}"):
        return kind, tasks, "what landed differs from what was checked and merged"
    return kind, tasks, None


def landed_entry(number, kind, tasks, problem):
    return {"pr": number, "kind": kind, "tasks": tasks, "problem": problem}


landed, uncertified, holds = authorlib.landed, authorlib.uncertified, authorlib.holds  # read by the hooks and the page as well


def keep_landed(root, entries, upto=None, since=None):
    """Add what was found out. A record that cannot be read is kept beside a new one, which is `unknown` until the default
    branch was looked at from the beginning (`upto`)."""
    with authorlib.changing(root):
        data = landed(root)
        if data.pop("damaged", False):
            place = authorlib.folder(root) / authorlib.LANDED
            os.replace(place, place.with_name("delivered.damaged-%d.json" % int(time.time())))
        now = int(time.time())
        data["commits"].update({commit: dict(entry, t=now) for commit, entry in entries.items()})
        if upto:
            data.update(upto=upto, since=since)
            data.pop("unknown", None)
        authorlib._write(root, authorlib.LANDED, data)


def forget_before(root, place, start, tip):
    """The project map names another beginning: what lies before it is nobody's question any more, and what lies after it is
    looked at again."""
    inside = set(place.out("rev-list", "--first-parent", (start + ".." if start else "") + tip).split("\n"))
    with authorlib.changing(root):
        data = landed(root)
        data["commits"] = {commit: entry for commit, entry in data["commits"].items() if commit in inside}
        data["upto"] = ""
        authorlib._write(root, authorlib.LANDED, data)


def accept(root, what):
    """The author takes what one commit brought as it landed, named by its pull request's number or by a task's id. The word is
    bound to the commit, with every task in it. Returns the entry, or None where nothing of that name waits."""
    with authorlib.changing(root):
        for task, entry in uncertified(root).items():
            if what == task or (what and what == entry.get("pr")):
                data = landed(root)
                data.setdefault("accepted", {})[entry["commit"]] = {"pr": entry.get("pr"), "tasks": entry["tasks"], "t": int(time.time())}
                authorlib._write(root, authorlib.LANDED, data)
                return entry
    return None


def accept_as_it_landed(root, what):
    """The same for whoever carries the author's word: where nothing of that name is known, the default branch is looked at
    first, since a merge by hand tells nobody."""
    entry = accept(root, what)
    if entry is None:
        audit(root)
        entry = accept(root, what)
    return entry


def beginning(root, pmap, place):
    """The commit after which merges are looked at: the map's `delivery.since`, or else the one that brought this file into
    the project; where the project never held it, the one that brought the project over the bridge to the plugin, since what was
    merged before had no delivery to go through; and in a project that began with the plugin the one that brought the map."""
    since = pmap.delivery_since
    if since:
        found = place.out("rev-parse", "--verify", "--quiet", since + "^{commit}", check=False)
        if not SHA.fullmatch(found):
            raise Refused("`delivery.since` of the project map names %s, which is no commit here" % since)
        return found
    came = ["--diff-filter=A"]
    for name, how in ((".claude/team/delivery.py", came), (teamlib.LOCK_FILE, ['-S"bridge": true']),
                      *(() if teamlib.tracked_installation(root) else ((teamlib.MAP_FILE, came),))):
        log = place.out("log", "--first-parent", *how, "--format=%H", place.main, "--", name, check=False)
        if log:
            return log.split("\n")[-1]
    return ""


def audit(root, run=subprocess.run):
    """Look at every merge since the last look: which tasks landed without a delivery. Returns what is uncertified now."""
    pmap = teamlib.ProjectMap.load(root)
    with scratch(root, pmap) as place:
        look_over(root, place, place.default_tip(), run)
    return uncertified(root)


@contextlib.contextmanager
def _within(seconds):
    """Give what runs inside a time to end in. Only the main thread can ask for this, as a hook's own program does."""
    def late(*_):
        raise Refused("it took longer than %d seconds" % seconds)
    before = signal.signal(signal.SIGALRM, late)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, before)


def what_holds(root, tasks, seconds=LOOK_WAIT):
    """Why work that rests on these tasks does not begin now: one line for each that is not certified. The default branch is
    looked at first, since a merge by hand tells nobody. Where that cannot be done in time, what is known already counts:
    the delivery of the work looks again, and does not go on without."""
    if not tasks:
        return []
    with contextlib.suppress(teamlib.TeamError):
        with _within(seconds):
            audit(root)
    return holds(root, tasks)


def look_over(root, place, tip, run=subprocess.run):
    """The audit's work, up to a commit of the default branch. What was looked at once is not asked for again."""
    pmap, since = place.pmap, beginning(root, place.pmap, place)
    if landed(root).get("upto") and landed(root).get("since") != since:
        forget_before(root, place, since, tip)
    seen = landed(root)
    start, upto = since, seen.get("upto") or ""
    if upto and place.git("merge-base", "--is-ancestor", upto, tip, check=False).returncode == 0:
        start = upto
    listed = place.out("rev-list", "--first-parent", "--reverse", (start + ".." if start else "") + tip)
    entries = {}
    for commit in [line for line in listed.split("\n") if line and line not in seen["commits"]]:
        parent = place.out("rev-parse", "--verify", "--quiet", commit + "^", check=False)
        files = place.changed(parent, commit) if SHA.fullmatch(parent) else []
        text = place.out("show", "-s", "--format=%B", commit)
        if not task_folders(pmap, files) and not fields_of(text).get("Task"):
            continue  # none of the team's tasks: nobody's business here
        number = re.search(r"\(#(\d+)\)\s*$", text.split("\n", 1)[0])
        if not number:
            entries[commit] = landed_entry(0, *judge_landed(place, commit, 0, None))
            continue
        pull = look(root, int(number.group(1)), run)
        found = place.bring("refs/pull/%d/head" % pull.number).get("refs/pull/%d/head" % pull.number)
        entries[commit] = landed_entry(pull.number, *judge_landed(place, commit, pull.number, found, pull.branch))
    keep_landed(root, entries, tip, since)


# ---------------------------------------------------------------------------
# the ticket: the guard knows which session calls, and the command does not


def _tickets(root):
    return teamlib.bus_folder(root) / TICKETS


def coordinator_slot(root, session):
    """The slot of the session that delivers; raises where it is not the Coordinator's session at this moment."""
    why = slots.standing(root, session)
    if why:
        raise Refused(why)
    record = slots.of_session(slots.load(root), session)
    if record is None or record.get("role") != "coordinator":
        raise Refused("only the Coordinator's session delivers a pull request")
    return record["slot"]


def stage_ticket(root, session, number, head, now=None):
    """Written by the command guard as it lets the command through: this session, in this slot, for this pull request at
    this commit, once and at once."""
    now = time.time() if now is None else now
    ticket = {"session": session, "slot": coordinator_slot(root, session), "pr": int(number), "head": head, "at": now,
              "project": str(teamlib.common_dir(root).resolve())}
    folder = _tickets(root)
    folder.mkdir(parents=True, exist_ok=True)
    for path in folder.glob("*"):
        with contextlib.suppress(OSError):
            if now - path.stat().st_mtime > 10 * TICKET_LIFE:
                path.unlink()
    teamlib.write_whole(folder / (secrets.token_hex(12) + ".json"), json.dumps(ticket))
    return ticket


def claim_ticket(root, number, head, now=None):
    """Take the ticket for this delivery, before anything else is done. Whoever renames the file has it, and nobody after."""
    now = time.time() if now is None else now
    folder = _tickets(root)
    for path in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        try:
            ticket = json.loads(path.read_text(encoding="utf-8"))
            wanted = (ticket["pr"], ticket["head"], ticket["project"]) == (int(number), head, str(teamlib.common_dir(root).resolve()))
            age = now - float(ticket["at"])
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if not wanted:
            continue
        taken = path.with_suffix(".taken")
        try:
            os.rename(path, taken)
        except FileNotFoundError:
            continue  # another process was faster
        taken.unlink(missing_ok=True)
        if -5.0 <= age <= TICKET_LIFE:
            return ticket
    raise Refused("there is no ticket for this delivery. The command guard gives one as it sees the command, for one use within %d "
                  "seconds: the hooks are not active in this session, or the command waited too long. Run it again" % TICKET_LIFE)


def deliver_with_ticket(root, number, head, run=subprocess.run):
    """What `deliver.py` does: the ticket first, and the Coordinator's slot again right before the merge."""
    ticket = claim_ticket(root, number, head)

    def still_mine():
        if coordinator_slot(root, ticket["session"]) != ticket["slot"]:
            raise Refused("this session does not hold the slot any more that it began the delivery with")
    still_mine()
    return deliver(root, number, head, by="coordinator", session=ticket["session"], still_mine=still_mine, run=run)
