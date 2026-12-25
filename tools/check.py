#!/usr/bin/env python3
"""The check tool of the Engineering Experiment Team: `team check`.

    check.py [--closing]                     the checks of the whole project; at the close of a stage, with --closing
    check.py --task <id> [--offline]         the ten checks of one task
    check.py --task <id> --pr-body           print the body of the task's pull request
    check.py --ci                            the team-check job of CI
    check.py --review-gate                   the review-gate status of CI
    check.py --reserved-gate                 the reserved gate of CI
    check.py --workers                       list the workers that sessions of this worktree started, and what each left
    check.py --workers <worker id>           print the report that the team kept of one of them
    check.py --leave                         the leave check before a worktree is closed
    check.py --launch <task id>              find and confirm the commit a run is launched at
    check.py --records                       how the branch `records` starts again once its pull request has merged
    check.py --reserved-merges <stage>       the stage's merges that touched a reserved path
    check.py --lessons <role>                print the lessons in effect for a role
    check.py --learning-report [--stage N]   the measures of learning, and the stage by role and kind of work
    check.py --request <id> --issue-body     print the issue part of an approved request

Exit codes: 0 everything passes; 2 a check fails, or the tool cannot do what was asked; 1 a wrong call.
A failed check is named by its number in the design that lists it.
"""
from __future__ import annotations

import os
import sys

if sys.version_info < (3, 12):
    sys.stderr.write("[team check] this needs Python 3.12 or later, and was started with %d.%d (%s)\n"
                     % (sys.version_info[0], sys.version_info[1], sys.executable))
    sys.exit(2)

# A deployed file compiles nothing into the project: Python would leave `__pycache__/` beside
# `teamlib.py`, an untracked file inside the team's own folder.
sys.dont_write_bytecode = True

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import argparse  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402
import re  # noqa: E402
import shlex  # noqa: E402
import subprocess  # noqa: E402
import time  # noqa: E402
from pathlib import Path  # noqa: E402

import authorlib  # noqa: E402
import teamlib  # noqa: E402


class Project:
    """The worktree the tool was started in, with its map."""

    def __init__(self, folder):
        root = teamlib.project_root(folder)
        if root is None:
            raise teamlib.TeamError("this folder is not inside a project of the team: no team/project.json above it")
        self.root = root
        self.pmap = teamlib.ProjectMap.load(root)
        self.runs_found = None  # what `recorded_runs` read, once for this object



class Report:
    """The outcome of a list of numbered checks."""

    def __init__(self, title, checks):
        self.title = title
        self.checks = checks
        self.failures = {number: [] for number, _ in checks}
        self.warnings = {number: [] for number, _ in checks}  # what is wrong, and does not hold this pull request
        self.notes = []

    def fail(self, number, message):
        self.failures[number].append(message)

    def note(self, message):
        self.notes.append(message)

    def only_warn(self, numbers):
        """What these checks found is said, and fails nothing."""
        for number in numbers:
            self.warnings[number] += self.failures[number]
            self.failures[number] = []

    @property
    def passed(self):
        return sum(1 for number, _ in self.checks if not self.failures[number] and not self.warnings[number])

    def ok(self):
        return not any(self.failures.values())

    def summary(self):
        warned = sum(1 for number, _ in self.checks if self.warnings[number] and not self.failures[number])
        return "%d of %d passed" % (self.passed, len(self.checks)) + (", %d with a warning" % warned if warned else "")

    def render(self):
        lines = [self.title]
        for number, text in self.checks:
            lines.append("  [%s] %2d  %s" % (" " if self.failures[number] else "!" if self.warnings[number] else "x", number, text))
            lines.extend("          " + message for message in self.failures[number])
            lines.extend("          warning: " + message for message in self.warnings[number])
        lines.extend("  note: " + note for note in self.notes)
        lines.append(self.summary())
        return "\n".join(lines) + "\n"


def folder_of(project, key):
    """The folder or file of a kind of record, or None where the map names none."""
    try:
        return project.root / project.pmap.path(key)
    except teamlib.TeamError:
        return None


def read(path):
    return teamlib.read_text(path)


def judged(report, number, check, *args, **fields):
    """Run one check. A file that it cannot read as text fails that check, with the file named; the others still run."""
    try:
        check(*args, **fields)
    except teamlib.Unreadable as error:
        report.fail(number, str(error))


def current_branch(project):
    """The branch of this checkout; for a detached checkout, the remote branch it stands on; in CI, the pull request's."""
    if os.environ.get("GITHUB_HEAD_REF"):
        return os.environ["GITHUB_HEAD_REF"]
    branch = teamlib.git(project.root, "symbolic-ref", "--quiet", "--short", "HEAD", check=False)
    if branch:
        return branch
    # Detached, as the Reviewer works: the remote branch this checkout stands on, its own unpushed commits
    # on top, such as a review not yet pushed (request TR-7 of the fixture experiment). A branch that the
    # default branch already holds is never meant, so that a launch worktree on it names no branch.
    prefix = "refs/remotes/" + project.pmap.remote + "/"
    default = project.pmap.default_ref()
    found = []
    for ref in teamlib.git(project.root, "for-each-ref", "--merged", "HEAD", "--format=%(refname)", prefix,
                           check=False).split("\n"):
        name = ref[len(prefix):]
        if not ref.startswith(prefix) or name in ("HEAD", project.pmap.default_branch):
            continue
        if teamlib.git_ok(project.root, "merge-base", "--is-ancestor", ref, default):
            continue
        ahead = teamlib.git(project.root, "rev-list", "--count", ref + "..HEAD", check=False)
        found.append((int(ahead or 0), name))
    return min(found)[1] if found else ""


def branch_point(project):
    """Where this checkout left the default branch: their merge base, or None where they share no commit."""
    return teamlib.git(project.root, "merge-base", project.pmap.default_ref(), "HEAD", check=False) or None


def changed_files(project, both_names=False):
    """The files this checkout changed against the default branch, uncommitted and new files included. With `both_names` a file
    that was moved counts under the name it had as well."""
    base = branch_point(project)
    if not base:
        return []
    names = set(teamlib.git(project.root, "diff", *(["--no-renames"] if both_names else []), "--name-only", base).split("\n"))
    names |= set(teamlib.git(project.root, "ls-files", "--others", "--exclude-standard").split("\n"))
    return sorted(name for name in names if name)


def task_ids(project):
    folder = folder_of(project, "tasks")
    if folder is None or not folder.is_dir():
        return []
    return sorted(path.name for path in folder.iterdir() if path.is_dir() and teamlib.TASK_ID.fullmatch(path.name))


def task(project, task_id):
    return teamlib.Task.in_worktree(project.root, project.pmap, task_id)


# ---------------------------------------------------------------------------
# headers


COMMON = ("type", "id", "role", "date", "status", "inputs", "ai-drafted")
EXTRA = {
    "brief": ("title", "owner", "kind", "stage", "branch", "plan", "may_write"),
    "inner": ("round",), "report": ("round",), "review": ("round", "verdict", "commit"), "audit": ("verdict",),
}
OWN_HEADER = {
    "request": ("type", "id", "kind", "status", "source", "team_version", "issue"),
    "lessons": ("type", "role", "updated"),
}
REQUEST_STATUSES = ("drafted", "approved", "withheld", "filed", "released", "declined")
REQUEST_KINDS = ("lesson", "fault", "improvement")


def record_files(project, only_task=None):
    """Every file a role writes with a header: (path, the type its place calls for, the id its name calls for)."""
    found = []
    root = project.root
    for task_id in task_ids(project):
        if only_task and task_id != only_task:
            continue
        for path in sorted((folder_of(project, "tasks") / task_id).glob("*.md")):
            match = re.fullmatch(r"(brief)(?:-\d+)?\.md|(inner|report|review)-(\d+)\.md", path.name)
            if match:
                found.append((path, match.group(1) or match.group(2), task_id))
    if only_task:
        return found

    def add(key, pattern, kind, name_id):
        folder = folder_of(project, key)
        if folder is not None and folder.is_dir():
            for path in sorted(folder.glob(pattern)):
                found.append((path, kind, name_id(path)))

    add("changes", "C-*.md", "change", lambda path: path.stem)
    add("requests", "TR-*.md", "request", lambda path: path.stem)
    add("results", "*/NOTE.md", "note", lambda path: None)
    add("results", "*/AUDIT.md", "audit", lambda path: None)
    add("math", "*/statement.md", "math", lambda path: None)
    add("references", "cards/*.md", "card", lambda path: None)
    add("references", "answers/*.md", "answer", lambda path: path.stem)
    add("references", "index.md", "index", lambda path: "reference-index")
    add("lessons", "*.md", "lessons", lambda path: None)
    return found


def older_index(kind, header):
    """Whether this is the reference index as a project had to write it before a type named it (issue 31)."""
    return kind == "index" and header.get("type") == "note"


def header_problems(project, path, kind, name_id):
    relative = teamlib.relative(path, project.root)
    try:
        header, _ = teamlib.split_record(read(path))
    except teamlib.TeamError as error:
        return ["%s: %s" % (relative, error)], {}
    if not header:
        return ["%s: no header" % relative], {}
    problems = []
    required = OWN_HEADER.get(kind) or COMMON + EXTRA.get(kind, ())
    for field in required:
        if field not in header:
            problems.append("%s: the header has no `%s`" % (relative, field))
    if header.get("type") != kind and not older_index(kind, header):
        problems.append("%s: the type is %r, and its place calls for %r" % (relative, header.get("type"), kind))
    if name_id and (header.get("id") or kind == "index") and header.get("id") != name_id:
        problems.append("%s: the id is %r, and its place calls for %r" % (relative, header["id"], name_id))
    if kind not in OWN_HEADER and "status" in header and header["status"] not in teamlib.STATUSES:
        problems.append("%s: the status %r is not one of %s" % (relative, header["status"], ", ".join(teamlib.STATUSES)))
    if kind == "request":
        if header.get("status") not in REQUEST_STATUSES:
            problems.append("%s: the status %r is not one of %s" % (relative, header.get("status"), ", ".join(REQUEST_STATUSES)))
        if header.get("kind") not in REQUEST_KINDS:
            problems.append("%s: the kind %r is not one of %s" % (relative, header.get("kind"), ", ".join(REQUEST_KINDS)))
        if header.get("status") in ("filed", "released", "declined") and not header.get("issue"):
            problems.append("%s: the status is %r, but no issue number is given" % (relative, header.get("status")))
    if kind == "brief":
        if header.get("kind") not in teamlib.KINDS:
            problems.append("%s: the kind %r is not one of %s" % (relative, header.get("kind"), ", ".join(teamlib.KINDS)))
        if header.get("owner") not in teamlib.ROLES:
            problems.append("%s: the owner %r is not a role" % (relative, header.get("owner")))
        if "may_write" in header and not isinstance(header["may_write"], list):
            problems.append("%s: `may_write` is not a list in square brackets" % relative)
        elif isinstance(header.get("may_write"), list):
            bad_tasks = teamlib.may_write_task_folder_problems(project.pmap, header["may_write"])
            if bad_tasks and not brief_predates_task_folder_rule(project, relative):
                problems.append(
                    "%s: `may_write` names %s inside `%s/`: a task folder holds only protocol records "
                    "(managed by role, never `may_write`)" % (relative, ", ".join(bad_tasks), project.pmap.path("tasks"))
                )
    if kind in ("inner", "report", "review"):
        number = int(re.search(r"-(\d+)\.md$", path.name).group(1))
        if header.get("round") != number:
            problems.append("%s: the round is %r, and its name calls for %d" % (relative, header.get("round"), number))
    if kind in ("review", "audit") and "verdict" in header and header["verdict"] not in teamlib.VERDICTS:
        problems.append("%s: the verdict %r is not one of %s" % (relative, header["verdict"], ", ".join(teamlib.VERDICTS)))
    if kind not in OWN_HEADER and header.get("ai-drafted") is not True:
        problems.append("%s: `ai-drafted` is not true" % relative)
    return problems, header


def check_headers(project, report, number, only_task=None, unique=True, skip_task=None):
    seen = {}
    issues = {}
    log = folder_of(project, "decision_log")
    log_text = read(log) if log is not None and log.is_file() else ""
    skip_prefix = (project.pmap.path("tasks") + "/" + skip_task + "/") if skip_task else None
    for path, kind, name_id in record_files(project, only_task):
        if skip_prefix and teamlib.relative(path, project.root).startswith(skip_prefix):
            continue
        problems, header = header_problems(project, path, kind, name_id)
        for problem in problems:
            report.fail(number, problem)
        if older_index(kind, header):
            report.note("check %d: %s says `type: note`, the form before the index had a type. At its next change "
                        "the Librarian makes it `type: index`" % (number, teamlib.relative(path, project.root)))
        if kind == "request":
            need_log = ("approved", "filed", "released", "declined") if project.pmap.request_filing == "manual" else ("approved",)
            if header.get("status") in need_log:
                # the author's approval is a log entry that names the request
                if not re.search(r"\b%s\b" % re.escape(str(header.get("id"))), log_text):
                    report.fail(number, "%s: the status is %r, but no entry of the decision log names %s"
                                % (teamlib.relative(path, project.root), header["status"], header.get("id")))
        if kind == "request" and header.get("issue"):
            if header["issue"] in issues:
                report.fail(number, "the requests %s and %s share the issue %s"
                            % (issues[header["issue"]], header.get("id"), header["issue"]))
            issues[header["issue"]] = header.get("id")
        if unique and kind in ("change", "request", "answer", "card", "math", "note", "audit") and header.get("id"):
            key = (kind, header["id"])
            if key in seen:
                report.fail(number, "the id %s is used by two %s records: %s and %s"
                            % (header["id"], kind, seen[key], teamlib.relative(path, project.root)))
            seen[key] = teamlib.relative(path, project.root)


# ---------------------------------------------------------------------------
# the checks of the checking protocol, on one task folder


def commit_that_added(project, path):
    """The commit that first added a file, or None while it is not committed."""
    log = teamlib.git(project.root, "log", "--diff-filter=A", "--format=%H", "--", path, check=False)
    commits = [line for line in log.split("\n") if line]
    return commits[-1] if commits else None


def comes_before(project, first, second):
    """Whether one commit comes before another.

    A task reaches the default branch as one squash commit, which adds all its records at
    once. Their order was checked on the task's branch, before the merge, so on the default
    branch records that arrived together count as in order.
    """
    if first == second:
        return teamlib.git_ok(project.root, "merge-base", "--is-ancestor", first, project.pmap.default_ref())
    return teamlib.git_ok(project.root, "merge-base", "--is-ancestor", first, second)


_LOCAL_HEAVY = re.compile(
    r"(?<!\bno )(?<!\bnever )(?<!\bnot )\b(?:train(?:s|ing)?|retrain(?:s|ing)?|pilots?|"
    r"(?:full|whole|entire) (?:test )?suites?|ci_tests|day runs?|benchmarks?)\s+"
    r"(?:runs?\s+)?on\s+(?:the\s+)?(?:local(?:\s+machine)?|laptop|notebook|workstation|author's\s+(?:machine|laptop|notebook|workstation)|session's\s+machine)\b",
    re.I,
)


def _parse_semver(text):
    match = re.fullmatch(r"v?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", str(text or "").strip())
    return tuple(int(part) for part in match.groups()) if match else None


def brief_predates_task_folder_rule(project, rel_path):
    """Whether `rel_path` was merged on the default branch before 0.23.4 enforced task-folder `may_write` checks."""
    added = commit_that_added(project, rel_path)
    if not added:
        return False
    default = project.pmap.default_ref()
    if not teamlib.git_ok(project.root, "merge-base", "--is-ancestor", added, default):
        return False
    raw_lock = teamlib.show(project.root, added, teamlib.LOCK_FILE)
    if not raw_lock:
        return True
    try:
        lock = json.loads(raw_lock)
    except ValueError:
        return True
    ver = _parse_semver(lock.get("team_version") if isinstance(lock, dict) else "")
    return ver is None or ver < (0, 23, 4)


def brief_predates_compute(project, task_id, brief_name):
    """Whether `brief_name` was already merged on the default branch before `compute.host` was configured there."""
    rel = project.pmap.path("tasks") + "/" + task_id + "/" + brief_name
    added = commit_that_added(project, rel)
    if not added:
        return False
    default = project.pmap.default_ref()
    if not teamlib.git_ok(project.root, "merge-base", "--is-ancestor", added, default):
        return False
    try:
        earlier = teamlib.ProjectMap.at(project.root, added)
    except (teamlib.TeamError, ValueError):
        return True
    return not bool(earlier.compute_host)


def delivery_map_problems(pmap):
    """A slip in `delivery` would change what a merge waits for, so each field has one form."""
    raw = pmap.data.get("delivery")
    if raw is None:
        return []
    if not isinstance(raw, dict):
        return ["team/project.json: `delivery` must be an object"]
    problems, names = [], raw.get("checks", [])
    if not isinstance(names, list) or any(not isinstance(name, str) or not name.strip() for name in names):
        problems.append("team/project.json: `delivery.checks` must be a list of names")
    since = raw.get("since", "")
    if not isinstance(since, str) or (since and not re.fullmatch(r"[0-9a-f]{40}", since)):
        problems.append("team/project.json: `delivery.since` must be a whole commit of 40 characters, or empty")
    unknown = sorted(set(raw) - {"checks", "since"})
    if unknown:
        problems.append("team/project.json: unknown fields under `delivery`: %s" % ", ".join(unknown))
    return problems


def compute_map_problems(pmap):
    """Structural problems in `compute`, `config_tests` and `delivery` of `team/project.json`, when present."""
    problems = delivery_map_problems(pmap)
    if "config_tests" in pmap.data and not isinstance(pmap.data.get("config_tests"), str):
        problems.append("team/project.json: `config_tests` must be a string")
    if "compute" not in pmap.data:
        return problems
    raw = pmap.data.get("compute")
    if not isinstance(raw, dict):
        return problems + ["team/project.json: `compute` must be an object"]
    for key in ("host", "scratch"):
        if key in raw and not isinstance(raw[key], str):
            problems.append("team/project.json: `compute.%s` must be a string" % key)
    for key in ("heavy", "host_tests"):
        if key in raw and (not isinstance(raw[key], list) or any(not isinstance(item, str) or not item.strip() for item in raw[key])):
            problems.append("team/project.json: `compute.%s` must be a list of non-empty strings" % key)
    unknown = sorted(set(raw) - {"host", "scratch", "heavy", "host_tests"})
    if unknown:
        problems.append("team/project.json: unknown fields under `compute`: %s" % ", ".join(unknown))
    return problems


def runs_on_problems(project, task_id, this):
    """Validate the `Runs on:` line of a task's brief when `compute.host` is configured."""
    host = project.pmap.compute_host
    if not host or not this.exists() or "dropped.md" in this.files:
        return []
    names = this.briefs()
    if not names:
        return []
    newest = names[-1]
    if brief_predates_compute(project, task_id, newest):
        return []
    header, body = this.record(newest)
    runs_on = (teamlib.labelled(body).get("Runs on") or "").strip()
    if not runs_on:
        return ["%s (%s): `compute.host` is %r, so the brief must carry a `Runs on:` line stating where its runs and "
                "checks execute" % (task_id, newest, host)]
    problems = []
    if _LOCAL_HEAVY.search(runs_on):
        problems.append("%s (%s): `Runs on:` assigns heavy work (%r) to the local machine while `compute.host` is %r"
                        % (task_id, newest, _LOCAL_HEAVY.search(runs_on).group(0), host))
    kind = header.get("kind")
    has_host = bool(re.search(r"(?<![\w.-])%s(?![\w.-])" % re.escape(host), runs_on))
    has_ci = bool(re.search(r"\bCI\b", runs_on))
    if kind == "runs" and not has_host:
        problems.append("%s (%s): a `runs` task must name the compute host `%s` under `Runs on:`"
                        % (task_id, newest, host))
    elif kind == "code" and not (has_host or (project.pmap.ci_configured and has_ci)):
        problems.append("%s (%s): a `code` task must name `%s` (or `CI` when `ci_tests` is configured) under `Runs on:`"
                        % (task_id, newest, host))
    return problems


def protocol_problems(project, task_id):
    """What the checking protocol finds in one task folder: (number of its check 1 to 6, message)."""
    found = []
    this = task(project, task_id)
    if "-V" in task_id and "dropped.md" not in this.files:
        found.append((1, "%s: check tasks of the Reviewer's own (S<stage>-V<number>) are not used; drop it with "
                         "dropped.md and give the check to another role as S<stage>-T<number>" % task_id))
    folder = project.pmap.path("tasks") + "/" + task_id + "/"
    for number in this.rounds("report"):
        inner_name, report_name = "inner-%d.md" % number, "report-%d.md" % number
        _, report_body = this.record(report_name)
        parts = teamlib.labelled(report_body)
        if number in this.rounds("inner"):
            inner_commit = commit_that_added(project, folder + inner_name)
            report_commit = commit_that_added(project, folder + report_name)
            # The records of a dropped task reach `records` in one commit, copied from the task's branch with the note.
            together = inner_commit == report_commit and "dropped.md" in this.files
            if inner_commit and report_commit and not together and not comes_before(project, inner_commit, report_commit):
                found.append((1, "%s: inner-%d.md was not committed before report-%d.md" % (task_id, number, number)))
            answered = {finding: said for _, finding, said in teamlib.answers(parts.get("Inner check", ""))}
            for finding in teamlib.findings(this.record(inner_name)[1]):
                said = answered.get(finding["id"], "")
                if not (said.startswith("fixed") or said.startswith("open")):
                    found.append((2, "%s: the finding %s of inner-%d.md is neither fixed nor open in report-%d.md"
                                  % (task_id, finding["id"], number, number)))
        if number > 1 and (number - 1) in this.rounds("review"):
            answered = {finding: said for _, finding, said in teamlib.answers(parts.get("Review %d" % (number - 1), ""))}
            for finding in teamlib.findings(this.record("review-%d.md" % (number - 1))[1]):
                if finding["id"] not in answered:
                    found.append((3, "%s: the finding %s of review-%d.md is not answered in report-%d.md"
                                  % (task_id, finding["id"], number - 1, number)))
    for number in this.rounds("review"):
        _, body = this.record("review-%d.md" % number)
        for source, finding, said in teamlib.answers(teamlib.labelled(body).get("Earlier findings", "")):
            if said.startswith("withdrawn") and not said[len("withdrawn"):].strip(" :"):
                found.append((5, "%s: review-%d.md withdraws %s %s without naming its evidence"
                              % (task_id, number, source or "", finding)))
    if this.last_round() > teamlib.MAX_ROUNDS:
        found.append((6, "%s: %d rounds, and there are at most %d" % (task_id, this.last_round(), teamlib.MAX_ROUNDS)))
    for message in runs_on_problems(project, task_id, this):
        found.append((2, message))
    return found


PASSED_STATES = ("passed", "merged", "closed")
BOARD_STATES = ("proposed", "approved", "in progress", "handed over", "in review", "changes requested",
                "passed", "merged", "closed", "blocked", "dropped")


def has_pass(this):
    return any(this.verdict(number) == "pass" for number in this.rounds("review"))


# ---------------------------------------------------------------------------
# team check: the checks of the whole project (docs/DESIGN.md, Section 8)

TEAM_CHECKS = [
    (1, "Every role-written file has a complete header, and its id is unique"),
    (2, "Every task on the board has its folder, and the folder's state agrees with the board"),
    (3, "No task is \"passed\" without a verdict, and no stage note is \"accepted\" without an audit"),
    (4, "Against the default branch: logs only gained lines at the end, and nothing under `archive/` changed"),
    (5, "Against the default branch: every changed file lies inside the brief's `may_write` list and the role's folders"),
    (6, "Every table and figure has a provenance file naming its script, the script's commit and the run ids, and those runs exist"),
    (7, "Every link from a brief, a note or a card to another record resolves"),
    (8, "The deployed files equal the lock"),
    (9, "The six checks of the checking protocol, listed in its Section 8"),
    (10, "The four checks of the decision-rights document, listed in its Section 8"),
    (11, "Every lessons file holds at most 20 entries in effect, each with all its fields, a unique id and cited events that exist (`docs/learning.md`, Section 9)"),
]


def board(project):
    path = folder_of(project, "board")
    return teamlib.board_tasks(read(path)) if path is not None and path.is_file() else {}


def check_author_list(project, report):
    path = folder_of(project, "board")
    listed = teamlib.author_list(read(path)) if path is not None and path.is_file() else None
    if listed is None:
        return  # a board of an earlier release: the Coordinator adds the section
    for task_id, row in sorted(board(project).items()):
        if row.get("State") == "blocked" and not any(re.search(r"\b%s\b" % task_id, " ".join(entry.values())) for entry in listed):
            report.fail(2, "%s is blocked, and the board's list for the author does not name it" % task_id)


def check_board(project, report):
    check_author_list(project, report)
    for task_id, row in sorted(board(project).items()):
        state = row.get("State", "")
        this = task(project, task_id)
        if state not in BOARD_STATES:
            report.fail(2, "%s has the state %r on the board, which is not a state of a task" % (task_id, state))
            continue
        if state in ("merged", "closed", "dropped") and not this.exists():
            report.fail(2, "%s is %s on the board, but has no folder under %s" % (task_id, state, project.pmap.path("tasks")))
            continue
        if not this.exists():
            continue  # an open task lives on its own branch until it is merged
        shown = this.state()
        # The board is written on the branch `records` and reaches a task's branch only when the
        # default branch is merged in. So the folder may be ahead of the board, never behind it.
        if state == "dropped" and shown != "dropped":
            report.fail(2, "%s is dropped on the board, but its folder has no dropped.md" % task_id)
        if state in PASSED_STATES and shown != "passed":
            report.fail(2, "%s is %s on the board, but its folder shows \"%s\"" % (task_id, state, shown))
            report.fail(3, "%s is %s on the board without a review whose verdict is \"pass\"" % (task_id, state))
        if state in ("handed over", "in review") and not this.rounds("report"):
            report.fail(2, "%s is %s on the board, but its folder has no report" % (task_id, state))
        if state == "changes requested" and not this.rounds("review"):
            report.fail(2, "%s is \"changes requested\" on the board, but its folder has no review" % task_id)


def check_notes(project, report):
    results = folder_of(project, "results")
    if results is None or not results.is_dir():
        return
    for note in sorted(results.glob("*/NOTE.md")):
        header, _ = teamlib.split_record(read(note))
        if header.get("status") != "accepted":
            continue
        audit = note.with_name("AUDIT.md")
        relative = teamlib.relative(note, project.root)
        if not audit.is_file():
            report.fail(3, "%s is accepted, but there is no AUDIT.md beside it" % relative)
        elif teamlib.split_record(read(audit))[0].get("verdict") != "pass":
            report.fail(3, "%s is accepted, but its audit does not have the verdict \"pass\"" % relative)


_EMPTY_CELL = ("", "—", "-")
_EMPTY_LABEL = re.compile(r"^([A-Z][A-Za-z ]*):\s*$")


def _cells(line):
    return [cell.strip() for cell in re.split(r"(?<!\\)\|", line)[1:-1]] if line.startswith("|") else None


def kept(old, new):
    """Whether a line of the experiment log is still there: as it was, or completed.

    A run's row is opened when the run starts and completed when it ends, and a label
    such as `Results:` is filled once there is something to name. So an empty cell may
    be filled and an empty label may gain its text; nothing else of a line changes.
    """
    if old == new:
        return True
    label = _EMPTY_LABEL.match(old)
    if label:
        return new.startswith(label.group(1) + ":")
    was, now = _cells(old), _cells(new)
    if was and now and len(was) == len(now) and was[0] == now[0] and was[0] not in _EMPTY_CELL:
        return all(before == after or before in _EMPTY_CELL for before, after in zip(was, now))
    return False


def lost_lines(before, now):
    """The lines of the old text that the new text no longer holds in their order."""
    old_lines = [line.rstrip() for line in before.split("\n") if line.strip()]
    new_lines = [line.rstrip() for line in now.split("\n") if line.strip()]
    lost, position = [], 0
    for old in old_lines:
        found = next((index for index in range(position, len(new_lines)) if kept(old, new_lines[index])), None)
        if found is None:
            lost.append(old)
        else:
            position = found + 1
    return lost


def lost_text(before, now):
    """The lines of the text of a log in the project's own form that are no longer there as they were, in their order.

    The team does not know the form. A project may keep an index, a table of open questions or a status in an entry's
    heading, which change with every entry, so headings, tables and code blocks are not judged.
    """
    def text(log):
        return "\n".join(line for line in without_fences(log).split("\n") if not line.lstrip().startswith(("#", "|")))

    new_lines, lost, position = [line.rstrip() for line in text(now).split("\n")], [], 0
    for old in (line.rstrip() for line in text(before).split("\n") if line.strip()):
        try:
            position = new_lines.index(old, position) + 1
        except ValueError:
            lost.append(old)
    return lost


def check_logs_and_archive(project, report):
    # Judged against where the branch left the default branch, not against its tip: what the default branch
    # gained since is not this branch's change, and a branch that has passed its review may take no push
    ref = branch_point(project) or project.pmap.default_ref()
    log = folder_of(project, "decision_log")
    before = teamlib.show(project.root, ref, project.pmap.path("decision_log")) if log is not None else None
    if before is not None:
        if not log.is_file():
            report.fail(4, "%s is gone" % project.pmap.path("decision_log"))
        elif project.pmap.data.get("decision_log_form", "default") != "default":
            for line in lost_text(before, read(log))[:5]:
                report.fail(4, "%s: this line was removed or rewritten: %s. A written entry stays as it is, and a "
                            "correction is a new entry" % (project.pmap.path("decision_log"), line.strip()[:80]))
        elif not read(log).startswith(before.rstrip("\n")):
            report.fail(4, "%s was rewritten: an entry on the default branch is no longer there as it was. "
                        "A log only gains lines at its end" % project.pmap.path("decision_log"))
    log = folder_of(project, "experiment_log")
    before = teamlib.show(project.root, ref, project.pmap.path("experiment_log")) if log is not None else None
    if before is not None:
        if not log.is_file():
            report.fail(4, "%s is gone" % project.pmap.path("experiment_log"))
        else:
            for line in lost_lines(before, read(log))[:5]:
                report.fail(4, "%s: this line was removed or rewritten: %s. Sections and rows are added, an open "
                            "row is completed, and a correction is a new line"
                            % (project.pmap.path("experiment_log"), line.strip()[:80]))
    archive = folder_of(project, "archive")
    if archive is None:
        return
    # git compares the files itself: what an archive holds need not be text
    changed = teamlib.git(project.root, "-c", "core.fileMode=false", "diff", "--no-renames", "--name-status", "-z", ref, "--",
                          project.pmap.path("archive") + "/", check=False).split("\0")
    for status, name in zip(changed[::2], changed[1::2]):
        if status != "A":
            report.fail(4, "%s was %s the archive" % (name, "removed from" if status == "D" else "changed in"))


def accepted_text(text):
    """A record's text with the status `submitted` of its header set to `accepted`, and nothing else changed.

    None where the header does not hold the line `status: submitted` exactly once.
    """
    header = re.match(r"---\r?\n(.*?\n)---\r?\n", text, re.S)
    if not header:
        return None
    places = list(re.finditer(r"^status:[ \t]*submitted[ \t]*(?=\r?$)", header.group(1), re.M))
    if len(places) != 1:
        return None
    start, end = header.start(1) + places[0].start(), header.start(1) + places[0].end()
    return text[:start] + "status: accepted" + text[end:]


def only_accepted(project, name):
    """Whether a stage note differs from the one the default branch holds in one word: its status, now `accepted`."""
    before = teamlib.show(project.root, branch_point(project) or project.pmap.default_ref(), name)
    path = project.root / name
    return before is not None and path.is_file() and read(path) == accepted_text(before)


def allowed_for_task(project, this):
    brief = this.brief()
    owner = brief.get("owner")
    clean_may = [p for p in (brief.get("may_write") or []) if not teamlib.may_write_task_folder_problems(project.pmap, [p])]
    return clean_may + project.pmap.writes(owner) + project.pmap.writes("reviewer")


def new_in_archive(project, name):
    """Whether a changed file is a new copy in the archive: every role copies there a file it supersedes, and check 4
    holds what the archive already had."""
    archive = project.pmap.path("archive").rstrip("/") + "/" if project.pmap.path("archive") else None
    if not archive or not name.startswith(archive):
        return False
    return not teamlib.git_ok(project.root, "cat-file", "-e", "%s:%s" % (branch_point(project) or project.pmap.default_ref(), name))


def changed_outside(project, this):
    allowed = allowed_for_task(project, this)
    return [name for name in changed_files(project)
            if not teamlib.matches_any(name, allowed)
            and not teamlib.is_task_record_path(project.pmap, this.id, name)
            and not new_in_archive(project, name)]


def outside_the_records(project, names):
    """Those of a list of files that are none of the Coordinator's records, on the branch `records`."""
    pmap = project.pmap
    allowed = pmap.writes("coordinator") + [pmap.path("tasks") + "/**"]
    return [name for name in names
            if not teamlib.matches_any(name, allowed)
            and not teamlib.is_the_plan(pmap, name)  # a change that was decided; its pull request is reserved
            and not new_in_archive(project, name)  # what the change supersedes; check 4 holds what the archive already has
            # The author accepted the note: its status alone, set by `--accept-note`; the pull request is reserved.
            and not (teamlib.is_stage_note(pmap, name) and only_accepted(project, name))]


def check_changed_files(project, report):
    branch = current_branch(project)
    task_id = teamlib.task_of_branch(branch) if branch else None
    if task_id:
        this = task(project, task_id)
        if not this.exists():
            report.note("check 5: the branch %s has no folder for %s yet" % (branch, task_id))
            return
        for name in changed_outside(project, this):
            report.fail(5, "%s is outside the brief's `may_write`, the folders of the %s, and the task folder of %s"
                        % (name, this.brief().get("owner"), task_id))
    elif branch == "records":
        for name in outside_the_records(project, changed_files(project)):
            report.fail(5, "%s is not one of the Coordinator's records, and this is the branch `records`" % name)
    else:
        report.note("check 5: this checkout is neither a task's branch nor `records`, so no brief limits its files")


def recorded_runs(project):
    """Every id under which a run has its record. The folder and the lists of checksums are read once for a `Project`: a table may
    name a thousand runs, and a list may have tens of thousands of lines. A list that cannot be read is said at each call."""
    if project.runs_found is None:
        try:
            project.runs_found = read_recorded_runs(project)
        except teamlib.Unreadable as error:
            project.runs_found = error
    if isinstance(project.runs_found, teamlib.Unreadable):
        raise project.runs_found.with_traceback(None)
    return project.runs_found


def read_recorded_runs(project):
    runs = folder_of(project, "runs")
    if runs is None or not runs.is_dir():
        return frozenset()
    names = {path.name for path in runs.iterdir() if path.name != "SHA256SUMS" and not path.name.endswith(".sha256")}
    runs_prefix = project.pmap.path("runs").strip("/") + "/"
    for sums in [runs / "SHA256SUMS"] + sorted(runs.glob("*.sha256")):
        if not sums.is_file():
            continue
        # A line names a run by the first part of its path: `run-001/metrics.json` is the run `run-001`.
        for line in read(sums).splitlines():
            if not line.strip():
                continue
            entry = line.split()[-1].lstrip("*")
            if entry.startswith("./"):
                entry = entry[2:]
            if runs_prefix != "/" and entry.startswith(runs_prefix):
                entry = entry[len(runs_prefix):]
            names.add(entry.split("/", 1)[0])
    # `r-1.eval.json` is the record of `r-1.eval.json`, of `r-1.eval` and of `r-1`.
    return frozenset(names | {name[:at] for name in names for at, sign in enumerate(name) if sign == "."})


def run_exists(project, run_id):
    """Whether a run has its record: a file or folder named after it, or a line in `SHA256SUMS` or `*.sha256`.

    A project that keeps its run records outside git commits their checksums in their place,
    either in one shared `SHA256SUMS` or in one `<task>.sha256` file per runs task.
    """
    return run_id in recorded_runs(project)


def provenance_faults(project, path):
    """(what is wrong with the provenance of one table or figure, the files that it rests on)."""
    relative = teamlib.relative(path, project.root)
    beside = [path.with_name(name + ".provenance.json") for name in (path.name, path.stem)]
    rests_on = {relative} | {teamlib.relative(one, project.root) for one in beside}
    provenance = next((one for one in beside if one.is_file()), None)
    if provenance is None:
        return ["%s has no provenance file beside it" % relative], rests_on
    faults = []
    try:
        data = json.loads(read(provenance))
        if not isinstance(data, dict):
            raise ValueError
    except teamlib.Unreadable as error:
        return [str(error)], rests_on
    except ValueError:
        return ["%s.provenance.json is not valid JSON" % relative], rests_on
    for field in ("script", "commit", "runs"):
        if not data.get(field):
            faults.append("%s.provenance.json names no %s" % (relative, field))
    if data.get("script"):
        rests_on.add(str(data["script"]))
        if not (project.root / str(data["script"])).is_file():
            faults.append("%s.provenance.json names the script %s, which does not exist" % (relative, data["script"]))
    runs = str((project.pmap.data.get("paths") or {}).get("runs") or "runs").strip("/") + "/"
    for run_id in data.get("runs") or []:
        rests_on.add("%s%s" % (runs, run_id))
        try:
            if not run_exists(project, run_id):
                faults.append("%s.provenance.json names the run %s, which has no record" % (relative, run_id))
        except teamlib.Unreadable as error:
            faults.append(str(error))
    return faults, rests_on


def touches(project, changed, rests_on):
    """Whether one of the changed files is one that a table or a figure rests on. A run is named without the ending of its record,
    and a list of checksums may hold any run."""
    runs = str((project.pmap.data.get("paths") or {}).get("runs") or "runs").strip("/") + "/"
    return any(name in rests_on or name.startswith(runs) and (
        name.endswith((".sha256", "SHA256SUMS")) or any(name.startswith((one + ".", one + "/")) for one in rests_on if one.startswith(runs)))
        for name in changed)


def check_provenance(project, report, changed=None):
    """Every table and figure. Where the changed files are given, one that rests on none of them is only warned of."""
    results = folder_of(project, "results")
    if results is None or not results.is_dir():
        return
    for folder in sorted(list(results.glob("*/tables")) + list(results.glob("*/figures"))):
        for path in sorted(folder.rglob("*")):
            if not path.is_file() or path.name.endswith(".provenance.json") or path.name.startswith("."):
                continue
            faults, rests_on = provenance_faults(project, path)
            (report.failures if changed is None or touches(project, changed, rests_on) else report.warnings)[6].extend(faults)


_LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")


def check_links(project, report):
    tasks = project.pmap.path("tasks")
    active_brief_for = {}
    for path, kind, name_id in record_files(project):
        if kind == "lessons":
            continue
        relative = teamlib.relative(path, project.root)
        header, body = teamlib.split_record(read(path))
        check_this_header_inputs = True
        if kind == "brief" and name_id and relative.startswith(tasks + "/" + name_id + "/"):
            if name_id not in active_brief_for:
                active_brief_for[name_id] = task(project, name_id).effective_brief_for_inputs()[0]
            check_this_header_inputs = (path.name == active_brief_for[name_id])
        inputs = header.get("inputs") if (check_this_header_inputs and isinstance(header.get("inputs"), list)) else []
        for entry in inputs:
            target = None
            match = re.fullmatch(r"(S\d+-[TV]\d+) ([a-z]+-\d+\.md|brief(?:-\d+)?\.md)", entry)
            if match:
                target = project.root / tasks / match.group(1) / match.group(2)
            elif entry.startswith(("/", "~")):
                target = None  # a file outside the repository, such as a source kept out of git: named, not resolved
            elif " " not in entry and "/" in entry:
                target = project.root / entry
            elif re.fullmatch(r"[a-z]+(-\d+)?\.md", entry):
                target = path.parent / entry
            if target is not None and not target.exists():
                report.fail(7, "%s: its input %s does not exist" % (relative, entry))
        in_fence = False
        for line in body.split("\n"):
            if line.startswith("```"):
                in_fence = not in_fence
            if in_fence:
                continue
            for link in _LINK.findall(line):
                if re.match(r"[a-z]+:", link) or link.startswith("#"):
                    continue
                if not (path.parent / link.split("#")[0]).exists():
                    report.fail(7, "%s: the link to %s leads nowhere" % (relative, link))


def team_files_here(project):
    """The team's own files that this checkout holds, whatever the lock says."""
    listed = teamlib.git(project.root, "ls-files", "--cached", "--others", "--exclude-standard", check=False) or ""
    roles = [".claude/agents/%s.md" % role for role in teamlib.ROLES]
    return sorted(name for name in listed.split("\n")
                  if name and (project.root / name).is_file() and teamlib.is_deployed(name)
                  and (not name.startswith(".claude/agents/") or name in roles))


def check_lock(project, report):
    path = project.root / teamlib.LOCK_FILE
    if not path.is_file():
        left = team_files_here(project)
        if left:
            report.fail(8, "there is no %s, but %d of the team's files are here (first: %s): the lock was removed "
                           "by hand, or a removal is not complete" % (teamlib.LOCK_FILE, len(left), left[0]))
        else:
            report.note("check 8: this checkout holds none of the team's files and no %s: the team is removed in this checkout, "
                        "or loaded as a plugin" % teamlib.LOCK_FILE)
        return
    try:
        files = json.loads(read(path)).get("files", {})
    except ValueError:
        report.fail(8, "%s is not valid JSON" % teamlib.LOCK_FILE)
        return
    if teamlib.bridged(project.root):
        back = teamlib.came_back(project.root)
        if back:
            report.fail(8, "this project loads the team as a plugin, and %d files of the team's own are here again (first: %s). What loads the team "
                           "beside the plugin runs every hook twice, and settings that name a hook which is gone stop every tool call. Take them "
                           "out" % (len(back), back[0]))
        if team_block(folder_text(project, "CLAUDE.md")):
            report.fail(8, "CLAUDE.md holds the team's block again: the plugin gives its sessions what it said. Take it out")
    for name, expected in sorted(files.items()):
        target = project.root / name
        if not target.is_file():
            report.fail(8, "%s is in the lock, but missing" % name)
        elif teamlib.checksum(target) != expected:
            report.fail(8, "%s was edited by hand: it no longer equals the lock" % name)


def check_protocol(project, report):
    for message in compute_map_problems(project.pmap):
        report.fail(9, message)
    for task_id in task_ids(project):
        for number, message in protocol_problems(project, task_id):
            report.fail(9, "protocol check %d: %s" % (number, message))
    for task_id, row in sorted(board(project).items()):
        this = task(project, task_id)
        if row.get("State") in PASSED_STATES and this.exists() and not has_pass(this):
            report.fail(9, "protocol check 4: %s is %s without a review whose verdict is \"pass\"" % (task_id, row.get("State")))


_ENTRY_START = re.compile(r"^### D-\d+")


def delegation_in_force(entry, date):
    status = entry["fields"].get("Status", "")
    if status.startswith("in force"):
        return True
    match = re.match(r"withdrawn on (\S+)", status)
    return bool(match) and date <= match.group(1)


def unmarked(entries):
    """The class 2 entries and the delegated choices that no later entry marks."""
    marked = set()
    for entry in entries:
        marked.update(re.findall(r"(D-\d+) (?:confirmed|overridden)", entry["fields"].get("Marks", "")))
    return [entry["id"] for entry in entries
            if (entry["class"] == 2 or entry["fields"].get("Delegation") or entry["fields"].get("Autopilot"))
            and entry["id"] not in marked]


def check_autopilot(project, report, entry):
    """A class 3 entry that the Coordinator decided in autopilot."""
    rule = entry["fields"]["Autopilot"].strip()[:2]
    if rule not in authorlib.RULES:
        report.fail(10, "rights check 2: %s names %r under `Autopilot`, which is none of the rules %s"
                    % (entry["id"], entry["fields"]["Autopilot"], ", ".join(authorlib.RULES)))
    elif not entry["fields"].get("Not taken"):
        report.fail(10, "rights check 2: %s was decided in autopilot and names nothing under `Not taken`, "
                        "which the author needs to review it" % entry["id"])
    elif authorlib.kept(project.root) and not authorlib.was_decided(project.root, rule, entry["id"]):
        # Only the author's computer holds the record; on GitHub the fields alone are read.
        report.fail(10, "rights check 2: %s was decided in autopilot and is not on the list for the author's "
                        "review: %s decided %s %s \"...\"" % (entry["id"], teamlib.call_of("role", project.root), rule, entry["id"]))


def check_decisions(project, report, closing):
    log = folder_of(project, "decision_log")
    if project.pmap.data.get("decision_log_form", "default") != "default":
        report.note("check 10: the project keeps its own form of decision log, so its entries are not checked")
    elif log is not None and log.is_file():
        text = read(log)
        entries = teamlib.log_entries(text)
        known = {entry["id"] for entry in entries}
        in_fence = False
        for line in text.split("\n"):
            if line.startswith("```"):
                in_fence = not in_fence
            if not in_fence and _ENTRY_START.match(line) and line.split(" · ")[0][4:] not in known:
                report.fail(10, "rights check 1: the entry \"%s\" does not name its class in the form of the log" % line[4:])
        given = {}
        delegations = folder_of(project, "delegations")
        if delegations is not None and delegations.is_file():
            given = teamlib.delegations(read(delegations))
        for entry in entries:
            if entry["class"] != 3:
                continue
            cited = entry["fields"].get("Delegation", "")
            number = re.match(r"G-\d+", cited)
            if entry["fields"].get("Author"):
                continue
            if entry["fields"].get("Autopilot"):
                check_autopilot(project, report, entry)
                continue
            if not number:
                report.fail(10, "rights check 2: %s is class 3 and cites neither the author's decision nor a delegation" % entry["id"])
            elif number.group(0) not in given:
                report.fail(10, "rights check 2: %s cites %s, which is not in the delegations file" % (entry["id"], number.group(0)))
            elif not delegation_in_force(given[number.group(0)], entry["date"]):
                report.fail(10, "rights check 2: %s cites %s, which was not in force" % (entry["id"], number.group(0)))
        waiting = unmarked(entries)
        if waiting and closing:
            report.fail(10, "rights check 4: these entries await the author's mark: %s" % ", ".join(waiting))
        elif waiting:
            report.note("check 10: %d entries await the author's mark at the close of the stage: %s"
                        % (len(waiting), ", ".join(waiting)))
    path = folder_of(project, "delegations")
    ref = branch_point(project) or project.pmap.default_ref()  # as check 4: what the default branch gained since is not this branch's
    before = teamlib.show(project.root, ref, project.pmap.path("delegations")) if path is not None else None
    if before is not None:
        now = teamlib.delegations(read(path)) if path.is_file() else {}
        for number, old in teamlib.delegations(before).items():
            if old["fields"].get("Status", "").startswith("proposed"):
                continue  # not yet approved: its words may still change
            if number not in now:
                report.fail(10, "rights check 3: the approved delegation %s was removed" % number)
                continue

            def without_status(entry):
                return [entry["title"]] + [line for line in entry["lines"] if not line.startswith("Status:")]

            if without_status(old) != without_status(now[number]):
                report.fail(10, "rights check 3: the approved delegation %s was changed in more than its status" % number)


# What the learning design names (Section 4): the Reviewer's skills, the review files, CI, the expected values of tests.
# Not the words of statistics: a confidence interval is no CI, and the expected value of a cost is no test's.
LESSON_SCREEN = re.compile(r"team-review-|review-\d+\.md|\breview files?\b|team-check|\.github/workflows"
                           r"|\bCI\b(?= (?:jobs?|runs?|checks?|workflows?|steps?|fails?|failed|failing|passes|passed|is red|is green)\b)"
                           r"|\b(?:pass(?:es|ed|ing)?|fail(?:s|ed|ing)?|breaks?|broke|re-?runs?|in|on|by) CI\b"
                           r"|\bexpected (?:values?|outputs?|results?) of (?:the |a |its )?(?:[\w'-]+ )?tests?\b(?! statistics?\b)"
                           r"|\btests?'s? expected values?\b", re.I)
EVIDENCE_RECORD = re.compile(r"(S\d+-[TV]\d+) ((?:review|report|inner)-\d+\.md)")


def check_lessons(project, report):
    folder = folder_of(project, "lessons")
    if folder is None or not folder.is_dir():
        return
    log_ids = set()
    log = folder_of(project, "decision_log")
    if log is not None and log.is_file():
        log_ids = {entry["id"] for entry in teamlib.log_entries(read(log))}
    # The team's rules, class R1: a lesson is never about the loop or the guards (learning design, Section 4). The plan,
    # data and the locked environment are other reserved paths, and a lesson on how to work with them is ordinary work.
    reserved = list(project.pmap.reserved.get("R1", []))
    seen = {}
    ref = branch_point(project) or project.pmap.default_ref()  # as check 4: what the default branch gained since is not this branch's
    for path in sorted(folder.glob("*.md")):
        relative = teamlib.relative(path, project.root)
        entries = teamlib.lessons(read(path))
        in_effect = [entry for entry in entries if entry["status"] in teamlib.LEARNED_IN_EFFECT]
        if len(in_effect) > 20:
            report.fail(11, "%s holds %d entries in effect, and at most 20 are allowed" % (relative, len(in_effect)))
        for entry in entries:
            where = "%s, %s" % (relative, entry["id"])
            if entry["id"] in seen:
                report.fail(11, "the id %s is used twice: in %s and in %s" % (entry["id"], seen[entry["id"]], relative))
            seen[entry["id"]] = relative
            if entry["role"] != path.stem:
                report.fail(11, "%s: the id names the role %s, and the file is %s" % (where, entry["role"], path.name))
            for field in teamlib.LESSON_FIELDS:
                if not entry["fields"].get(field):
                    report.fail(11, "%s: no `%s`" % (where, field))
            if entry["status"] not in teamlib.LESSON_STATUSES:
                report.fail(11, "%s: the status %r is not one of %s"
                            % (where, entry["status"], ", ".join(teamlib.LESSON_STATUSES)))
            if entry["status"] == "standing" and not re.match(r"author\b", entry["fields"].get("Verified", "").strip(), re.I):
                report.fail(11, "%s: a `standing` lesson is the author's rule and must name `Author` under `Verified`" % where)
            evidence = entry["fields"].get("Evidence", "")
            cited = EVIDENCE_RECORD.findall(evidence)
            entries_cited = re.findall(r"D-\d+", evidence)
            if evidence and not cited and not entries_cited:
                report.fail(11, "%s: its evidence cites no review, report or log entry that can be opened" % where)
            for task_id, name in cited:
                if not (project.root / project.pmap.path("tasks") / task_id / name).is_file():
                    report.fail(11, "%s: it cites %s %s, which does not exist" % (where, task_id, name))
            for cited_entry in entries_cited:
                if log_ids and cited_entry not in log_ids:
                    report.fail(11, "%s: it cites %s, which is not in the decision log" % (where, cited_entry))
            said = " ".join(entry["fields"].get(field, "") for field in ("When", "Do", "Why"))
            if path.stem != "reviewer" and entry["status"] != "standing" and LESSON_SCREEN.search(said):
                report.fail(11, "%s: it speaks of how work is checked (%r). Only the Reviewer holds such a lesson"
                            % (where, LESSON_SCREEN.search(said).group(0)))
            for word in re.findall(r"[A-Za-z0-9_.*-]+(?:/[A-Za-z0-9_.*-]+)+/?|CLAUDE\.md", said):
                if teamlib.matches_any(word.rstrip("/"), reserved) or any(
                        teamlib.literal_prefix(pattern) and word.rstrip("/").startswith(teamlib.literal_prefix(pattern))
                        for pattern in reserved):
                    report.fail(11, "%s: it names the reserved path %s. A lesson never concerns the team's rules" % (where, word))
        before = teamlib.show(project.root, ref, teamlib.relative(path, project.root))
        if before is None:
            continue
        now = {entry["id"]: entry for entry in entries}
        for old in teamlib.lessons(before):
            if old["id"] not in now:
                report.fail(11, "%s: the entry %s was removed. A lesson is retired, never deleted" % (relative, old["id"]))
                continue

            def fixed(entry):
                return [line for line in entry["lines"] if not line.startswith(("Status:", "Applied:"))]

            if fixed(old) != fixed(now[old["id"]]):
                report.fail(11, "%s: the entry %s was rewritten. After it is written only its `Status` and "
                            "`Applied` lines change" % (relative, old["id"]))


def team_check(project, closing=False, changed=None):
    """The checks of the project. `changed` is given for an ordinary pull request: what it changes."""
    report = Report("team check: the %d checks of the project" % len(TEAM_CHECKS), TEAM_CHECKS)
    judged(report, 1, check_headers, project, report, 1)
    judged(report, 2, check_board, project, report)
    judged(report, 3, check_notes, project, report)
    judged(report, 4, check_logs_and_archive, project, report)
    judged(report, 5, check_changed_files, project, report)
    judged(report, 6, check_provenance, project, report, changed)
    judged(report, 7, check_links, project, report)
    judged(report, 8, check_lock, project, report)
    judged(report, 9, check_protocol, project, report)
    judged(report, 10, check_decisions, project, report, closing)
    judged(report, 11, check_lessons, project, report)
    return report


# ---------------------------------------------------------------------------
# --task: the ten checks of one task (docs/task-workflow.md, Section 14)

TASK_CHECKS = [
    (1, "The branch, the folder and the pull request's title carry the same task id"),
    (2, "Every changed file lies in the brief's `may_write`, in the role's folders, or in the task folder"),
    (3, "`brief.md` is unchanged since its first commit"),
    (4, "Each round has its records in order: report, review (and inner check before report when present)"),
    (5, "No commit follows a review with the verdict \"pass\""),
    (6, "At a hand-over, the branch is not behind the default branch"),
    (7, "Every record has a complete header"),
    (8, "The pull request's body equals what the tool produces"),
    (9, "The records keep the checking protocol, and the project's other checks pass"),
    (10, "On the pull request, the tests check has not failed, and at a pass has passed on the reviewed commit"),
]

_INNER_LINE = re.compile(r"^\s*F\d+\s+(?:fixed in \S+|open:\s*\S)")
_FAIL_CONCLUSIONS = ("FAILURE", "ERROR", "CANCELLED", "TIMED_OUT", "ACTION_REQUIRED")


def pull_request(project, branch):
    """The title, body, url, draft flag, head commit and checks of the pull request of a branch."""
    event = os.environ.get("GITHUB_EVENT_PATH")
    if event and os.path.isfile(event):
        data = json.loads(read(event)).get("pull_request")
        if data:
            return {"title": data.get("title") or "", "body": data.get("body") or "",
                    "url": data.get("html_url") or data.get("url") or "",
                    "isDraft": bool(data.get("draft"))}
    try:
        done = subprocess.run(["gh", "pr", "view", branch, "--json", "title,body,url,isDraft,headRefOid,statusCheckRollup"],
                              cwd=str(project.root), capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise teamlib.TeamError("GitHub could not be asked: %s" % error)
    if done.returncode != 0:
        raise teamlib.TeamError("GitHub could not be asked: gh pr view %s: %s"
                                % (branch, done.stderr.strip() or "exit code %d" % done.returncode))
    data = json.loads(done.stdout)
    out = {"title": data.get("title") or "", "body": data.get("body") or "",
           "url": data.get("url") or "", "isDraft": bool(data.get("isDraft"))}
    if "headRefOid" in data:
        out["headRefOid"] = data.get("headRefOid") or ""
    if "statusCheckRollup" in data:
        out["statusCheckRollup"] = data.get("statusCheckRollup") or []
    return out


def check_task_protocol_and_project(project, report, task_id, this):
    """Check 9 of --task: task protocol checks, Inner check & finding form, and non-overlapping project checks."""
    for message in compute_map_problems(project.pmap):
        report.fail(9, message)
    for number, message in protocol_problems(project, task_id):
        if number not in (1, 6):
            report.fail(9, "protocol check %d: %s" % (number, message))
    for number in this.rounds("report"):
        _, body = this.record("report-%d.md" % number)
        inner_text = teamlib.labelled(body).get("Inner check", "")
        for extra in inner_text.split("\n")[1:]:
            if extra.strip() and not _INNER_LINE.match(extra):
                report.fail(9, "report-%d.md: `Inner check` line out of form (%r); begin each line `F<n> fixed in <commit>` "
                               "or `F<n> open: <why>`" % (number, extra.strip()))
    for kind in ("inner", "review"):
        for number in this.rounds(kind):
            name = "%s-%d.md" % (kind, number)
            header, body = this.record(name)
            parsed = teamlib.findings(body)
            if kind == "review" and header.get("verdict") == "changes requested" and not parsed:
                report.fail(9, "%s: verdict is \"changes requested\", but no finding is readable in the protocol's form" % name)
            bad = teamlib.bad_finding_lines(body)
            if bad or any(item.get("inline_header") for item in parsed):
                sample = bad[0] if bad else next(item["id"] for item in parsed if item.get("inline_header"))
                report.fail(9, "%s: finding header out of form (%r); write `F<n>` alone on its line and `Weight:` on its own line"
                               % (name, sample))
    check_run_commit(project, report, task_id, this)
    sub = Report("project", TEAM_CHECKS)
    judged(sub, 1, check_headers, project, sub, 1, None, True, task_id)
    judged(sub, 2, check_board, project, sub)
    judged(sub, 3, check_notes, project, sub)
    judged(sub, 4, check_logs_and_archive, project, sub)
    judged(sub, 6, check_provenance, project, sub)
    judged(sub, 7, check_links, project, sub)
    judged(sub, 8, check_lock, project, sub)
    judged(sub, 10, check_decisions, project, sub, False)
    judged(sub, 11, check_lessons, project, sub)
    for number, messages in sub.failures.items():
        for message in messages:
            report.fail(9, "project check %d: %s" % (number, message))


_SHA256_MANIFEST_LINE = re.compile(r"^([0-9a-fA-F]{64})\s+[ *]?(\S.*)$")


def is_added_checksum_manifest(project, run_commit, rel_path, changed_since_run):
    """Whether `rel_path` is a `SHA256SUMS` or `*.sha256` manifest newly added after `run_commit` whose lines
    contain only SHA-256 digests of files that did not change since `run_commit` (issue 143 / TR-15)."""
    base_name = Path(rel_path).name
    if base_name != "SHA256SUMS" and not base_name.endswith(".sha256"):
        return False
    if teamlib.git_ok(project.root, "cat-file", "-e", "%s:%s" % (run_commit, rel_path)):
        return False
    full = project.root / rel_path
    if not full.is_file():
        return False
    try:
        raw_text = full.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    if not lines:
        return False
    parent = Path(rel_path).parent
    for line in lines:
        match = _SHA256_MANIFEST_LINE.match(line)
        if not match:
            return False
        digest, raw_target = match.group(1).lower(), match.group(2).strip()
        if raw_target.startswith("./"):
            raw_target = raw_target[2:]
        target_path = Path(raw_target)
        if not raw_target or raw_target.startswith(("/", "~")) or ".." in target_path.parts:
            return False
        candidates = [target_path.as_posix()]
        if parent != Path("."):
            candidates.insert(0, (parent / target_path).as_posix())
        if any(cand in changed_since_run for cand in candidates):
            return False
        for cand in candidates:
            cand_file = project.root / cand
            if cand_file.is_file():
                try:
                    actual = hashlib.sha256(cand_file.read_bytes()).hexdigest()
                except OSError:
                    return False
                if actual != digest:
                    return False
                break
    return True


def check_run_commit(project, report, task_id, this):
    """For an active `runs` task with a report: verify `run_commit` is an ancestor and nothing the run depends on changed after it."""
    brief = this.brief()
    if brief.get("kind") != "runs" or not this.rounds("report"):
        return
    latest = this.rounds("report")[-1]
    header, body = this.record("report-%d.md" % latest)
    raw = str(header.get("run_commit") or "").strip()
    if not raw:
        body_val = (teamlib.labelled(body).get("Run commit") or "").strip()
        raw = body_val.split()[0] if body_val else ""
    if (not re.fullmatch(r"[0-9a-f]{7,40}", raw)
            or not teamlib.git_ok(project.root, "cat-file", "-e", raw + "^{commit}")
            or not teamlib.git_ok(project.root, "merge-base", "--is-ancestor", raw, "HEAD")):
        report.fail(9, "report-%d.md: a `runs` task must name `run_commit` (an ancestor commit of HEAD that executed the run)"
                    % latest)
        return
    raw_diff_paths = {
        name for name in teamlib.git(project.root, "diff", "--no-renames", "--name-only", raw, "HEAD", check=False).split("\n")
        if name
    }
    own_changed = []
    for commit in teamlib.git(project.root, "rev-list", "--first-parent", "--no-merges", raw + "..HEAD", check=False).split("\n"):
        if not commit:
            continue
        for name in teamlib.git(project.root, "diff-tree", "--no-commit-id", "--name-only", "-r", commit, check=False).split("\n"):
            if name and teamlib.changes_a_run(name, project.pmap):
                if not is_added_checksum_manifest(project, raw, name, raw_diff_paths):
                    own_changed.append(name)
    if own_changed:
        report.fail(9, "report-%d.md: code or configurations changed on this branch after `run_commit` (%s): %s. "
                       "Re-run and update `run_commit`" % (latest, raw[:12], ", ".join(sorted(set(own_changed))[:6])))
        return
    all_changed = [name for name in sorted(raw_diff_paths)
                   if teamlib.changes_a_run(name, project.pmap)
                   and not is_added_checksum_manifest(project, raw, name, raw_diff_paths)]
    if not all_changed:
        return
    watched = list(brief.get("may_write") or [])
    for entry in this.effective_inputs():
        if not isinstance(entry, str):
            continue
        clean = entry.split(" at ")[0].strip()
        if "/" in clean and not clean.startswith(("/", "~")) and not re.match(r"S\d+-[TV]\d+\b", clean):
            watched.append(clean)
            if (project.root / clean).is_dir() or clean.endswith("/"):
                watched.append(clean.rstrip("/") + "/**")
    clashed = [name for name in all_changed if teamlib.matches_any(name, watched) or name in watched]
    if clashed:
        report.fail(9, "report-%d.md: files this run reads or writes changed via merge after `run_commit` (%s): %s. "
                       "Re-run and update `run_commit`" % (latest, raw[:12], ", ".join(clashed[:6])))


def check_pr_tests(project, report, this, request):
    """Check 10 of --task: tests CI check on the pull request (when GitHub returned statusCheckRollup)."""
    names, rollup = project.pmap.delivery_checks, request.get("statusCheckRollup")
    if rollup is None or not names:
        return  # GitHub said nothing of checks, or the project map asks for none
    tests = names[0]
    entries = [item for item in rollup if (item.get("name") or item.get("context")) == tests]
    tests_status = ""
    if entries:
        ordered = sorted(entries, key=lambda item: (item.get("completedAt") or item.get("startedAt") or ""))
        statuses = [(item.get("conclusion") or item.get("state") or item.get("status") or "").upper() for item in ordered]
        terminal = [s for s in statuses if s in ("SUCCESS", "FAILURE", "ERROR", "TIMED_OUT", "ACTION_REQUIRED")]
        if terminal:
            tests_status = terminal[-1]
        else:
            decided = [s for s in statuses if s not in ("CANCELLED", "SKIPPED", "")]
            tests_status = decided[-1] if decided else statuses[-1]
    if tests_status in _FAIL_CONCLUSIONS:
        report.fail(10, "the pull request's `%s` check failed (%s)" % (tests, tests_status.lower()))
        return
    if this.state() == "passed":
        if request.get("isDraft"):
            report.fail(10, "before a verdict of pass, the pull request must be marked ready for review so `tests` "
                            "runs in full (pull request is still a draft)")
            return
        pr_head = request.get("headRefOid") or ""
        head = teamlib.git(project.root, "rev-parse", "HEAD", check=False)
        reviews = this.rounds("review")
        reviewed = str(this.record("review-%d.md" % reviews[-1])[0].get("commit") or "") if reviews else ""
        if pr_head and not head.startswith(pr_head) and (not reviewed or not pr_head.startswith(reviewed)):
            report.fail(10, "the pull request's head %s does not match the reviewed commit %s" % (pr_head[:12], reviewed[:12]))
        if tests_status != "SUCCESS":
            report.fail(10, "before a verdict of pass, the pull request's `%s` check must have passed (found %s)"
                            % (tests, tests_status.lower() or "missing"))


def round_order_problems(project, this):
    found = []
    folder = project.pmap.path("tasks") + "/" + this.id + "/"
    last = this.last_round()
    for number in range(1, last + 1):
        required = ["%s-%d.md" % (kind, number) for kind in ("report", "review")]
        if number < last and not all(name in this.files for name in required):
            missing = [name for name in required if name not in this.files]
            found.append("round %d is not complete, and round %d has begun: no %s" % (number, last, ", ".join(missing)))
        if ("review-%d.md" % number) in this.files and ("report-%d.md" % number) not in this.files:
            found.append("review-%d.md has no report-%d.md before it" % (number, number))
        present_names = ["%s-%d.md" % (kind, number) for kind in ("inner", "report", "review")
                         if ("%s-%d.md" % (kind, number)) in this.files]
        commits = [(name, commit_that_added(project, folder + name)) for name in present_names]
        for (first, first_commit), (second, second_commit) in zip(commits[:-1], commits[1:]):
            if first_commit and second_commit and not comes_before(project, first_commit, second_commit):
                found.append("%s was not committed before %s" % (first, second))
    if last > teamlib.MAX_ROUNDS:
        found.append("%d rounds, and there are at most %d: drop %s with `dropped.md` and open a new task id that cites it"
                     % (last, teamlib.MAX_ROUNDS, this.id))
    final_review = "review-%d.md" % teamlib.MAX_ROUNDS
    if final_review in this.files and this.verdict(teamlib.MAX_ROUNDS) != "pass" and "dropped.md" not in this.files:
        rev_commit = commit_that_added(project, folder + final_review)
        for bname in this.briefs():
            if bname == "brief.md":
                continue
            b_commit = commit_that_added(project, folder + bname)
            if (b_commit is None and rev_commit is not None) or (
                    b_commit and rev_commit and b_commit != rev_commit and comes_before(project, rev_commit, b_commit)):
                found.append(
                    "%s was added after %s: a task has at most %d rounds. Drop %s with `dropped.md` and open a new "
                    "task id that cites it" % (bname, final_review, teamlib.MAX_ROUNDS, this.id)
                )
    return found


def task_checks(project, task_id, github=True):
    """The eight checks of a task. With `github` off, the two that read the pull request are taken as passed."""
    if not teamlib.TASK_ID.fullmatch(task_id):
        raise teamlib.TeamError("%r is not a task id" % task_id)
    report = Report("team check: the %d checks of the task %s" % (len(TASK_CHECKS), task_id), TASK_CHECKS)
    if "-V" in task_id:
        report.fail(1, "%s: check tasks of the Reviewer's own (S<stage>-V<number>) are not used; give the check to "
                       "another role as S<stage>-T<number>" % task_id)
    this = task(project, task_id)
    if not this.exists():
        raise teamlib.TeamError("the task %s has no folder under %s in this checkout" % (task_id, project.pmap.path("tasks")))
    brief = this.brief()
    branch = current_branch(project)
    request = None
    for number in this.rounds("inner"):
        if not re.search(r"^Ran:", this.record("inner-%d.md" % number)[1], re.M):
            report.note("inner-%d.md lists no command under `Ran:`. An inner check written from now on names what its "
                        "worker ran and what was refused to it" % number)
    if not branch:
        report.fail(1, "this checkout is on no branch that can be named")
    else:
        if teamlib.task_of_branch(branch) != task_id:
            report.fail(1, "the branch %s does not carry the id %s" % (branch, task_id))
        if brief.get("branch") != branch:
            report.fail(1, "the brief names the branch %r, and this is %s" % (brief.get("branch"), branch))
    if brief.get("id") != task_id:
        report.fail(1, "the brief carries the id %r" % brief.get("id"))
    if github and branch:
        try:
            request = pull_request(project, branch)
            if not request["title"].startswith(task_id + ": "):
                report.fail(1, "the pull request's title is %r, and it must begin with \"%s: \"" % (request["title"], task_id))
            elif request.get("url") and this.rounds("report"):
                latest_rep = this.rounds("report")[-1]
                first = teamlib.first_line(this.record("report-%d.md" % latest_rep)[1])
                parts = [seg.strip() for seg in first.split(" · ")]
                if len(parts) >= 3 and parts[2] and parts[2] != request["url"]:
                    report.note("check 1: report-%d.md names %s on its first line, whereas this branch's pull request "
                                "is %s (resolved from the branch)" % (latest_rep, parts[2], request["url"]))
        except teamlib.TeamError as error:
            report.fail(1, str(error))
    for name in changed_outside(project, this):
        report.fail(2, "%s is outside the brief's `may_write`, the folders of the %s, and the task folder"
                    % (name, brief.get("owner")))
    brief_path = project.pmap.path("tasks") + "/" + task_id + "/brief.md"
    commits = [line for line in teamlib.git(project.root, "log", "--format=%H", "--", brief_path, check=False).split("\n") if line]
    if len(commits) > 1:
        report.fail(3, "brief.md was changed after its first commit. A change arrives as brief-2.md")
    elif commits and teamlib.git(project.root, "status", "--porcelain", "--", brief_path):
        report.fail(3, "brief.md holds an uncommitted change. A change arrives as brief-2.md")
    for problem in round_order_problems(project, this):
        report.fail(4, problem)
    passes = [number for number in this.rounds("review") if this.verdict(number) == "pass"]
    if passes:
        folder = project.pmap.path("tasks") + "/" + task_id + "/"
        passed = commit_that_added(project, folder + "review-%d.md" % passes[-1])
        head = teamlib.git(project.root, "rev-parse", "HEAD")
        if passed and passed != head:
            later = teamlib.git(project.root, "rev-list", "--count", passed + "..HEAD")
            report.fail(5, "%s commits follow review-%d.md, whose verdict is \"pass\"" % (later, passes[-1]))
        if teamlib.git(project.root, "status", "--porcelain"):
            report.fail(5, "the checkout holds changes after a review with the verdict \"pass\"")
    if this.state() == "handed over":
        # Judged at the hand-over, against the default branch as it was when the newest report was
        # committed: a merge of another task afterwards does not make the hand-over late (request TR-8
        # of the fixture experiment). While the report is not committed, the present tip counts.
        ref = project.pmap.default_ref()
        folder = project.pmap.path("tasks") + "/" + task_id + "/"
        handed = commit_that_added(project, folder + "report-%d.md" % this.rounds("report")[-1])
        tip = ref
        if handed:
            when = teamlib.git(project.root, "log", "-1", "--format=%cI", handed)
            tip = teamlib.git(project.root, "rev-list", "-1", "--first-parent", "--before=" + when, ref,
                              check=False) or ref
        if not teamlib.git_ok(project.root, "merge-base", "--is-ancestor", tip, "HEAD"):
            report.fail(6, "the branch was behind %s at the hand-over: merge it in before the hand-over" % ref)
    elif this.state() == "in progress":
        ref = project.pmap.default_ref()
        if not teamlib.git_ok(project.root, "merge-base", "--is-ancestor", ref, "HEAD"):
            report.fail(6, "the branch is behind %s: merge it in before the hand-over" % ref)
    judged(report, 7, check_headers, project, report, 7, only_task=task_id, unique=False)
    if github and request is not None:
        produced = pr_body(project, task_id)
        if request["body"].replace("\r\n", "\n").strip() != produced.strip():
            # The body is what a merge goes on: it fails where the task has passed, and is a note until then.
            if this.state() == "passed":
                report.fail(8, "the pull request's body is not what `check.py --task %s --pr-body` prints: refresh it"
                            % task_id)
            else:
                report.note("check 8: the pull request's body is not what `check.py --task %s --pr-body` prints: refresh "
                            "it at your hand-over" % task_id)
    judged(report, 9, check_task_protocol_and_project, project, report, task_id, this)
    if github and request is not None:
        judged(report, 10, check_pr_tests, project, report, this, request)
    return report


# ---------------------------------------------------------------------------
# --pr-body: the body of a task's pull request (docs/task-workflow.md, Section 6)


def commands_of_brief(body):
    """The conditions of a brief's "Done when", each as its command where it names one.

    A condition begins with "- ". A line indented under it that begins with no dash continues it,
    such as the expected output on the next line (request TR-5 of the fixture experiment).
    """
    conditions, inside = [], False
    for line in body.split("\n"):
        match = teamlib._LABEL.match(line)
        if match:
            inside = match.group(1) == "Done when"
            if inside and match.group(2).strip():
                conditions.append(match.group(2).strip().lstrip("-").strip())
            continue
        if not inside:
            continue
        if line.strip() and not line.startswith(" "):
            inside = False
            continue
        text = line.strip()
        if not text:
            continue
        if text.startswith("-") or not conditions:
            conditions.append(text.lstrip("-").strip())
        else:
            conditions[-1] += " " + text
    found = []
    for condition in conditions:
        match = re.search(r"`([^`]+)`", condition)
        found.append(match.group(1) if match else condition)
    return found


def pr_body(project, task_id):
    this = task(project, task_id)
    brief, brief_body = this.record(this.briefs()[-1])
    last = this.last_round()
    state = this.state() + (" · round %d" % last if last else "")
    lines = ["## %s · %s" % (task_id, brief.get("title", "")), "",
             "Stage and kind:  stage %s · %s" % (brief.get("stage", "?"), brief.get("kind", "?")),
             "Plan:            %s" % brief.get("plan", ""),
             "Owner:           %s" % str(brief.get("owner", "")).capitalize(),
             "State:           %s" % state, "",
             "Records, in %s/%s/:" % (project.pmap.path("tasks"), task_id)]
    lines.extend("  " + name for name in this.briefs())
    for number in range(1, last + 1):
        records = []
        for kind in ("inner", "report", "review"):
            name = "%s-%d.md" % (kind, number)
            if name not in this.files:
                continue
            if kind == "review":
                header, _ = this.record(name)
                verdict = header.get("verdict", "")
                name += " (%s%s)" % (verdict, ", on commit %s" % header.get("commit") if verdict == "pass" else "")
            records.append(name)
        lines.append("  round %d:  %s" % (number, " · ".join(records)))
    lines.extend(["", "Done when, as last run by the Reviewer:"])
    reviews = this.rounds("review")
    open_findings = []
    if reviews:
        _, body = this.record("review-%d.md" % reviews[-1])
        for line in teamlib.labelled(body).get("Checks run", "").split("\n"):
            match = re.match(r"\[( |x)\] (.*)$", line.strip())
            if match:
                lines.append("  [%s] %s   %s" % (match.group(1), match.group(2), "passed" if match.group(1) == "x" else "failed"))
        open_findings = ["%s (%s)" % (finding["id"], finding.get("weight", ""))
                         for finding in teamlib.findings(body) if finding.get("weight") in ("blocks", "to fix")]
    else:
        lines.extend("  [ ] %s   not yet run by the Reviewer" % command for command in commands_of_brief(brief_body))
    reports = this.rounds("report")
    parts = teamlib.labelled(this.record("report-%d.md" % reports[-1])[1]) if reports else {}
    checks = task_checks(project, task_id, github=False)
    lines.extend(["",
                  "Open findings:   %s" % (", ".join(open_findings) or "none"),
                  "Not done:        %s" % (parts.get("Not done") or ("none" if reports else "the work is not handed over yet")),
                  "Log entries:     %s" % (parts.get("Decisions") or "none"),
                  "team check:      %s" % checks.summary()])
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# --ci: the team-check job of CI (docs/task-workflow.md, Section 13.3)

GATE_CHECKS = [
    (1, "The newest record of the task is a review with the verdict \"pass\""),
    (2, "That review names the commit before it"),
]

# What a deployment may change besides the team's own files (docs/deployment.md, Section 3).
DEPLOYMENT_FILES = ("team/**", ".claude/settings.json", "CLAUDE.md", ".github/CODEOWNERS", ".gitignore")
# What a deployment creates from a template where the project has none, by its key in the map's `paths`.
DEPLOYMENT_CREATES = ("plan", "decision_log", "experiment_log")


def created_by_deployment(project, name):
    """Whether a changed file is the plan or a log that this pull request creates: the default branch has none."""
    if name not in [project.pmap.path(key) for key in DEPLOYMENT_CREATES]:
        return False
    return not teamlib.git_ok(project.root, "cat-file", "-e", "%s:%s" % (project.pmap.default_ref(), name))


def merge_gate(project, task_id):
    """Nothing is merged before the Reviewer's pass: this fails until the review of the newest commit says "pass"."""
    report = Report("team check: the gate of the pull request of %s" % task_id, GATE_CHECKS)
    this = task(project, task_id)
    reviews = this.rounds("review")
    if this.state() != "passed":
        report.fail(1, "the task's folder shows \"%s\": the Reviewer has not passed the newest hand-over" % this.state())
        report.fail(2, "there is no passing review yet")
        return report
    name = "review-%d.md" % reviews[-1]
    header, _ = this.record(name)
    added = commit_that_added(project, project.pmap.path("tasks") + "/" + task_id + "/" + name)
    head = teamlib.git(project.root, "rev-parse", "HEAD")
    before = teamlib.git(project.root, "rev-parse", "--verify", "--quiet", added + "^", check=False) if added else ""
    named = str(header.get("commit") or "")
    if not added:
        report.fail(2, "%s is not committed" % name)
    else:
        if added != head:
            later = teamlib.git(project.root, "rev-list", "--count", added + "..HEAD")
            report.fail(2, "%s commits follow %s, whose verdict is \"pass\"" % (later, name))
        if len(named) < 7 or not before.startswith(named):
            report.fail(2, "%s names the commit %r, and the commit before the review is %s: the review was "
                        "not made on the state that would be merged" % (name, named, before[:12]))
    return report


def gate_faults(project, task_id):
    """Real faults of the merge gate alone: fails only if a passing review is mismatched or followed by a commit.
    While a task is still awaiting a passing review, this passes with a note so `team-check` stays green and
    `review-gate` reports `pending` (issue 105 / TR-6)."""
    report = Report("team check: the gate of the pull request of %s" % task_id, GATE_CHECKS)
    this = task(project, task_id)
    passes = [number for number in this.rounds("review") if this.verdict(number) == "pass"]
    if not passes:
        report.note("waiting for a passing review on this commit (reported as `pending` by `review-gate`)")
        return report
    name = "review-%d.md" % passes[-1]
    if this.state() != "passed":
        report.fail(1, "%s has verdict \"pass\", but the task's folder now shows \"%s\"" % (name, this.state()))
    header, _ = this.record(name)
    added = commit_that_added(project, project.pmap.path("tasks") + "/" + task_id + "/" + name)
    head = teamlib.git(project.root, "rev-parse", "HEAD")
    before = teamlib.git(project.root, "rev-parse", "--verify", "--quiet", added + "^", check=False) if added else ""
    named = str(header.get("commit") or "")
    if not added:
        report.fail(2, "%s is not committed" % name)
    else:
        if added != head:
            later = teamlib.git(project.root, "rev-list", "--count", added + "..HEAD")
            report.fail(2, "%s commits follow %s, whose verdict is \"pass\"" % (later, name))
        if len(named) < 7 or not before.startswith(named):
            report.fail(2, "%s names the commit %r, and the commit before the review is %s: the review was "
                        "not made on the state that would be merged" % (name, named, before[:12]))
    return report


def review_gate_status(project):
    """Commit status `(state, description)` for the `review-gate` required check on a pull request."""
    branch = current_branch(project)
    task_id = teamlib.task_of_branch(branch) if branch else None
    if not task_id:
        return "success", "No task review gate applies"
    this = task(project, task_id)
    if not this.exists():
        return "pending", "Waiting for the task's brief and passing review"
    faults = gate_faults(project, task_id)
    if not faults.ok():
        return "failure", "Passing review does not cover the head commit"
    gate = merge_gate(project, task_id)
    if gate.ok():
        return "success", "Passing review recorded for this commit"
    return "pending", "Waiting for a passing review on this commit"


def command_review_gate(project):
    state, description = review_gate_status(project)
    sys.stdout.write("state=%s\ndescription=%s\n" % (state, description))
    return 0


def other_pull_request(project, branch):
    """The checks of a pull request that belongs to no task: records, a deployment, or one made by hand."""
    changed = changed_files(project)
    deployment = any(teamlib.is_deployed(name) or name == teamlib.LOCK_FILE for name in changed)
    if branch != "records" and not deployment:
        report = Report("team check: the pull request of the branch %s" % (branch or "(none)"), [])
        report.note("this pull request belongs to no task, and is neither a records nor a deployment pull "
                    "request: only the checks of the project run")
        return report
    kind, word = ("deployment", "Team: ") if deployment else ("records", "Records: ")
    checks = [(1, "The title begins with \"%s\"" % word)]
    if deployment:
        checks.append((2, "It changes only the team's files, the lock, the project's team files, the shared files, "
                          "and a plan or log that the deployment creates"))
    report = Report("team check: the %s pull request of the branch %s" % (kind, branch), checks)
    try:
        title = pull_request(project, branch)["title"]
        if not title.startswith(word):
            report.fail(1, "the title is %r" % title)
    except teamlib.TeamError as error:
        report.fail(1, str(error))
    if deployment:
        for name in changed:
            if (not teamlib.is_deployed(name) and not teamlib.matches_any(name, DEPLOYMENT_FILES)
                    and not created_by_deployment(project, name)):
                report.fail(2, "%s is not a file that a deployment changes" % name)
    return report


# The checks that judge what the team's records say, and not what the pull request does. The other three do: the logs and the
# archive against the default branch (4), the files of a task (5), and what a table or a figure rests on (6), where the pull
# request changes any of it.
OF_THE_RECORDS = (1, 2, 3, 7, 8, 9, 10, 11)


BLOCK = re.compile(r"^<!-- engineering-experiment-team: begin.*?^<!-- engineering-experiment-team: end -->", re.M | re.S)


def team_block(text):
    found = BLOCK.search(text or "")
    return found.group(0) if found else ""


def folder_text(project, name):
    path = project.root / name
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""


def changes_the_team_s_part(project, name):
    """Whether a change of a file that the project shares with the team concerns the team: settings that name its hooks, before or
    after, and its block in CLAUDE.md."""
    if name not in (*teamlib.SETTINGS_FILES, "CLAUDE.md"):
        return False
    before, now = teamlib.show(project.root, branch_point(project), name) or "", folder_text(project, name)
    if name == "CLAUDE.md":
        return team_block(before) != team_block(now)
    return ".claude/hooks/team/" in before + now


def of_the_team(project, names):
    """Those of a list of files that belong to the team's records, to its files in the project, or to what governs them."""
    paths = project.pmap.data.get("paths") or {}
    patterns = ["team/**"]
    for key in ("board", "delegations", "decision_log", "experiment_log", "plan"):
        patterns += [str(paths[key])] if paths.get(key) else []
    for key, inside in (("tasks", "**"), ("changes", "**"), ("lessons", "**"), ("requests", "**"), ("results", "*/NOTE.md"),
                        ("results", "*/AUDIT.md"), ("math", "*/statement.md"), ("references", "cards/**"), ("references", "answers/**"),
                        ("references", "index.md")):
        patterns += [str(paths[key]).rstrip("/") + "/" + inside] if paths.get(key) else []
    return [name for name in names if teamlib.is_deployed(name) or teamlib.matches_any(name, patterns) or teamlib.is_the_plan(project.pmap, name)
            or changes_the_team_s_part(project, name)]


def warn_of_the_records(project, report):
    """An ordinary pull request, which changes nothing of the team's, is not held by a fault that lies in its records already, nor by
    one in a table or a figure that it does not touch. The team's hooks or skills beside the plugin hold every pull request."""
    doubled = teamlib.bridged(project.root) and teamlib.loads_the_team(project.root)
    report.only_warn([number for number in OF_THE_RECORDS if not (doubled and number == 8)])
    found = ["check %d: %s" % (number, message) for number, messages in sorted(report.warnings.items()) for message in messages]
    if found:
        report.note("this pull request changes none of the team's records, so what is wrong in them does not hold it, nor what is wrong in "
                    "results that it does not touch. The Coordinator puts it right in a records pull request")
    if os.environ.get("GITHUB_ACTIONS") == "true":  # GitHub shows these on the pull request
        for message in found[:10]:
            sys.stdout.write("::warning title=team records::%s\n" % message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A"))


def command_ci(project):
    event = os.environ.get("GITHUB_EVENT_NAME", "")
    branch = current_branch(project)
    reports, whole = [], None
    if event.startswith("pull_request") or (not event and branch and branch != project.pmap.default_branch):
        task_id = teamlib.task_of_branch(branch) if branch else None
        if task_id:
            reports.append(task_checks(project, task_id))
            reports.append(gate_faults(project, task_id))
        else:
            reports.append(other_pull_request(project, branch))
            changed = changed_files(project, both_names=True)
            # Without a common commit nobody can say what it changes, and then it is held like any other.
            if branch and branch != "records" and branch_point(project) and not of_the_team(project, changed):
                whole = team_check(project, changed=changed)
                warn_of_the_records(project, whole)
    reports.append(whole or team_check(project))
    sys.stdout.write("\n".join(report.render() for report in reports))
    return 0 if all(report.ok() for report in reports) else 2


def command_reserved_gate(project):
    """List the changed files that are reserved, by the map of the default branch. It always succeeds."""
    note = ""
    try:
        reserved = teamlib.ProjectMap.at(project.root, project.pmap.default_ref())
    except (teamlib.TeamError, ValueError):
        reserved = project.pmap
        note = ("\nThe default branch has no project map yet, so the map of this pull request was read. "
                "That is right only for the first deployment.\n")
    found = {}
    # On `records` a stage note changes in one way only: `--accept-note` sets it to accepted (check 5).
    # The author's merge of that pull request is the acceptance.
    on_records = current_branch(project) == "records"
    lessons_dir = ""
    try:
        lessons_dir = reserved.path("lessons")
    except teamlib.TeamError:
        lessons_dir = ""
    for name in changed_files(project):
        for group in reserved.reserved_classes(name):
            found.setdefault(group, []).append(name)
        if on_records and teamlib.is_stage_note(reserved, name):
            found.setdefault("The acceptance of a stage note", []).append(name)
        if lessons_dir and name.startswith(lessons_dir + "/") and name.endswith(".md"):
            before = teamlib.show(project.root, project.pmap.default_ref(), name) or ""
            after = read(project.root / name) if (project.root / name).is_file() else ""
            if teamlib.standing_lesson_edits(before, after):
                found.setdefault("A standing lesson of the author", []).append(name)
    if found:
        lines = ["**Reserved: the author merges this pull request, or the Coordinator in autopilot.**", "",
                 "It changes paths that are the author's to decide (the protocol, `reference/pull-requests.md`, Section 4):", ""]
        for group in sorted(found):
            names = found[group]
            shown = ", ".join("`%s`" % name for name in names[:10])
            lines.append("- %s: %s%s" % (group, shown, " and %d more" % (len(names) - 10) if len(names) > 10 else ""))
    else:
        lines = ["No reserved path is changed: this pull request merges by itself once its checks pass."]
    sys.stdout.write("\n".join(lines) + "\n" + note)
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8") as handle:
            handle.write("reserved=%s\n" % ("true" if found else "false"))
    return 0


# ---------------------------------------------------------------------------
# --accept-note: the one word that the close of a stage changes in a stage note
# (skills/team-protocol/reference/stage-close.md, Section 3)


def command_accept_note(project, stage):
    """Set the status of a stage's note to `accepted`: that one line, on the branch `records`.

    The note is the Analyst's, and its task is closed when the author accepts it, so no role could change the
    line. The Coordinator runs this once the log holds the author's acceptance. The tool cannot read that; it
    confirms what it can: the branch, that the note and its audit are those of the default branch, that the
    audit has passed, and that the note has not changed since. The pull request that carries the change is reserved, so the author's merge is the acceptance.
    """
    pmap = project.pmap
    name = "%s/%s/NOTE.md" % (pmap.path("results"), stage.strip("/"))
    audit_name = name[:-len("NOTE.md")] + "AUDIT.md"
    default = pmap.default_ref()
    branch = teamlib.git(project.root, "symbolic-ref", "--quiet", "--short", "HEAD", check=False)
    if branch != "records":
        raise teamlib.TeamError("a stage note is set to accepted on the branch `records`, in the Coordinator's worktree; "
                                "this checkout is on %s" % (branch or "no branch"))
    path = project.root / name
    if not teamlib.is_stage_note(pmap, name) or not path.is_file():
        raise teamlib.TeamError("there is no %s: name the stage by its folder under %s, as in `--accept-note stage-1`"
                                % (name, pmap.path("results")))
    raw = path.read_bytes()  # bytes, so that the line ends of the file stay as they are
    now = raw.decode("utf-8")
    status = teamlib.split_record(now)[0].get("status")
    if status == "accepted":
        raise teamlib.TeamError("%s is accepted already" % name)
    held = subprocess.run(["git", "-C", str(project.root), "show", default + ":" + name], capture_output=True)
    if held.returncode != 0 or held.stdout != raw:
        raise teamlib.TeamError("%s is not as %s holds it. The note is accepted as the default branch has it: merge "
                                "the default branch first, and change nothing in the note" % (name, default))
    audit = teamlib.show(project.root, default, audit_name)
    if audit is None or teamlib.split_record(audit)[0].get("verdict") != "pass":
        raise teamlib.TeamError("%s holds no %s with the verdict \"pass\": a note is accepted only after its audit "
                                "has passed" % (default, audit_name))
    changed = accepted_text(now)
    if changed is None:
        raise teamlib.TeamError("%s has the status %r: only a note that is `submitted` is set to accepted" % (name, status))

    def last_change(path):
        return teamlib.git(project.root, "log", "-1", "--format=%H", default, "--", path, check=False)

    if not last_change(audit_name) or not teamlib.git_ok(project.root, "merge-base", "--is-ancestor",
                                                         last_change(name), last_change(audit_name)):
        raise teamlib.TeamError("%s changed on %s after its audit, so the audit has not seen this note. "
                                "The Reviewer audits it again first" % (name, default))
    path.write_bytes(changed.encode("utf-8"))
    sys.stdout.write("%s: status accepted. Nothing else is changed.\n"
                     "Commit it on `records`, with the log entry that holds the author's acceptance in the author's words.\n"
                     "The pull request that carries it is reserved: the author merges it.\n" % name)
    return 0


# ---------------------------------------------------------------------------
# --leave: the leave check (docs/task-workflow.md, Section 12.6)

LEAVE_CHECKS = [
    (1, "No uncommitted change, and no untracked file that git does not ignore"),
    (2, "No commit that is not on the remote"),
    (3, "No stash"),
    (4, "No local branch whose work is neither merged nor pushed"),
    (5, "No worker worktree or worker branch left over"),
    (6, "No open task of which this role is the holder"),
]

_WORKER = re.compile(r"^(.*)-w\d+$")


def worktrees(project):
    """The worktrees of the repository: (folder, branch or None for a detached one)."""
    found = []
    for line in teamlib.git(project.root, "worktree", "list", "--porcelain").split("\n"):
        if line.startswith("worktree "):
            found.append([line[len("worktree "):], None])
        elif line.startswith("branch refs/heads/") and found:
            found[-1][1] = line[len("branch refs/heads/"):]
    return [tuple(item) for item in found]


def not_on_remote(project, commit):
    """How many commits of a history are in no branch of the remote."""
    count = teamlib.git(project.root, "rev-list", "--count", commit, "--not", "--remotes=" + project.pmap.remote, check=False)
    return int(count or 0)


def merged_by_squash(project, branch, commit):
    """Whether the work of a task's branch reached the default branch in the task's squash merge.

    After a squash merge git sees no merge, and GitHub has deleted the remote branch. The
    work counts as merged when the default branch holds the task's merge commit, and every
    file the branch changed is in that commit exactly as the branch left it: its content, and its mode.
    """
    task_id = teamlib.task_of_branch(branch) if branch else None
    merged = teamlib.merge_commit(project.root, project.pmap, task_id) if task_id else None
    if not merged:
        return False
    base = teamlib.git(project.root, "merge-base", commit, merged, check=False)
    if not base:
        return False
    names = changed_names(project, base, commit)
    return tree_entries(project, commit, names) == tree_entries(project, merged, names)


def changed_names(project, base, commit):
    """The files that a history changed since it left another."""
    return [name for name in teamlib.git(project.root, "diff", "--name-only", "-z", base, commit).split("\0") if name]


def tree_entries(project, ref, names):
    """Each of the named files as a commit holds it: its mode, its type and its object."""
    if not names:
        return {}
    listed = teamlib.git(project.root, "ls-tree", "-r", "-z", ref, "--", *names, check=False) or ""
    return {entry.split("\t", 1)[1]: entry.split("\t", 1)[0] for entry in listed.split("\0") if "\t" in entry}


def merged_by_content(project, commit):
    """Whether the default branch took in the work of a history, whatever its branch is called.

    The branch of a deployment or of a change of the map names no task, and a Reviewer's checkout has no
    branch at all; after the squash merge GitHub deletes the remote branch, and nothing links the two.
    The work counts as merged when a commit that the default branch gained after the history left it
    holds every file the history changed, exactly as the history left it: its content, and its mode.
    """
    default = project.pmap.default_ref()
    base = teamlib.git(project.root, "merge-base", commit, default, check=False)
    if not base:
        return False
    names = changed_names(project, base, commit)
    if not names:
        return False  # commits that change nothing in the end are still commits that nobody else holds
    ours = tree_entries(project, commit, names)
    later = teamlib.git(project.root, "rev-list", "--first-parent", base + ".." + default, "--", *names, check=False) or ""
    return any(tree_entries(project, candidate, names) == ours for candidate in later.split("\n") if candidate)


def saved(project, branch, commit):
    """Whether nothing of a branch would be lost with it: all on the remote, merged, or held by its task's branch."""
    if not_on_remote(project, commit) == 0 or merged_by_squash(project, branch, commit) \
            or merged_by_content(project, commit):
        return True
    worker = _WORKER.match(branch or "")
    return bool(worker) and teamlib.git_ok(project.root, "merge-base", "--is-ancestor", commit, "refs/heads/" + worker.group(1))


def roles_here(project, branch):
    """The roles that worked in this worktree, each with its task: from the role markers, or else from the checkout."""
    found = set()
    folder = teamlib.marker_dir(project.root)
    here = os.path.realpath(str(project.root))
    for path in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        if path.name == teamlib.SHARED_MARKER:  # an older version of the team left it
            continue
        try:
            data = json.loads(read(path))
        except ValueError:
            continue
        if os.path.realpath(str(data.get("folder", ""))) == here and teamlib.TASK_ID.fullmatch(str(data.get("task", ""))):
            found.add((data.get("role"), data["task"]))
    task_id = teamlib.task_of_branch(branch) if branch else None
    if task_id and not any(known == task_id for _, known in found):
        attached = bool(teamlib.git(project.root, "symbolic-ref", "--quiet", "HEAD", check=False))
        this = task(project, task_id)
        found.add((this.brief().get("owner") if attached else "reviewer", task_id))
    return sorted(item for item in found if item[0])


def newest_folder(project, task_id):
    """The folder of a task where it is newest: on its remote branch, or else in this checkout."""
    row = board(project).get(task_id, {})
    ref = project.pmap.remote + "/" + row.get("Branch", "")
    if row.get("Branch") and teamlib.git_ok(project.root, "rev-parse", "--verify", "--quiet", "refs/remotes/" + ref):
        remote = teamlib.Task.at(project.root, project.pmap, task_id, ref)
        if remote.exists():
            return remote
    return task(project, task_id)


# The branch that Claude Code gives the worktree it makes for a subagent started with `isolation: "worktree"`.
AGENT_BRANCH = "worktree-agent-"


def locked_worktrees(project):
    """The worktrees that are locked, by their real paths."""
    found, current = set(), None
    for line in teamlib.git(project.root, "worktree", "list", "--porcelain").split("\n"):
        if line.startswith("worktree "):
            current = os.path.realpath(line[len("worktree "):])
        elif line.split(" ")[0] == "locked" and current:
            found.add(current)
    return found


def all_worker_records(project):
    """Every worker on record in this repository, whatever session started it."""
    folder = teamlib.worker_dir(project.root)
    found = []
    for path in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        try:
            found.append(json.loads(read(path)))
        except ValueError:
            continue
    return found


def workers_here(project):
    """The workers that sessions of this worktree started, from their records, each with what git shows of it now.

    A record is written when a worker starts and when it ends (hooks/worker_life.py). What is read here is
    not the record's word but the worktree and the branches as they are.
    """
    listed = {os.path.realpath(folder): name for folder, name in worktrees(project)}
    locked = locked_worktrees(project)
    head = teamlib.git(project.root, "rev-parse", "HEAD")
    found = []
    for record in teamlib.workers_of(project.root):
        tree = os.path.realpath(record["worktree"]) if record.get("worktree") else None
        there = bool(tree) and tree in listed and os.path.isdir(tree)
        unsaved = [line for line in teamlib.git(tree, "status", "--porcelain", check=False).split("\n") if line] if there else []
        names = {record.get("branch"), (record.get("state") or {}).get("branch"), listed.get(tree) if there else None}
        unmerged = {}
        for name in sorted(name for name in names if name):
            if teamlib.git_ok(project.root, "rev-parse", "--verify", "--quiet", "refs/heads/" + name):
                count = int(teamlib.git(project.root, "rev-list", "--count", head + "..refs/heads/" + name, check=False) or 0)
                if count:
                    unmerged[name] = count
        found.append({"record": record, "there": there, "branch": listed.get(tree) if there else None,
                      "unsaved": len(unsaved), "unmerged": unmerged, "locked": there and tree in locked})
    return found


def command_workers(project):
    """List the workers of this worktree's sessions: what each left, where its report is kept, and what to do next."""
    workers = workers_here(project)
    limit, since = teamlib.worker_limit(project.root)
    lines = ["team check: the workers that sessions of %s started: %d" % (project.root, len(workers)),
             "The limit of writing workers that one task may use at once for parallel pieces: %d (%s). A task uses them "
             "only where its brief says so; a build that rule E1 raised has one whatever the limit."
             % (limit, "set by the author on " + authorlib.stamp(since) if since else "the team's own; the author sets "
                "another with /team-worker-parallel")]
    for worker in workers:
        record = worker["record"]
        ended = record.get("ended")
        lines.append("  %s  %s, %s, %d run%s, %s" % (
            record["agent"], record.get("kind") or "no kind", record.get("task"), record.get("runs") or 1,
            "" if (record.get("runs") or 1) == 1 else "s",
            "ended " + time.strftime("%Y-%m-%d %H:%M", time.localtime(ended)) if ended else "not ended"))
        if not record.get("worktree"):
            lines.append("      worked in the session's folder")
        elif worker["there"]:
            lines.append("      worktree  %s, on %s, %s%s" % (
                record["worktree"], worker["branch"] or "no branch",
                "%d uncommitted files" % worker["unsaved"] if worker["unsaved"] else "no uncommitted file",
                ", locked by Claude Code" if worker["locked"] else ""))
        else:
            lines.append("      worktree  gone")
        if record.get("branch"):
            left = worker["unmerged"]
            lines.append("      branch    %s: %s" % (record["branch"], "; ".join(
                "%d commits on %s not merged into this checkout" % (count, name) for name, count in sorted(left.items()))
                if left else "nothing left that is not merged into this checkout"))
        if teamlib.worker_report(project.root, record["agent"]).is_file():
            # The file lies beside the role markers, which no command of a session may name: the tool prints it.
            lines.append("      report    kept by the team: %s --workers %s" % (teamlib.call_of("check", project.root), record["agent"]))
        if worker["there"] and not ended:
            lines.append("      It has not ended. Wait for its report.")
            continue
        if not (worker["there"] or worker["unmerged"]):
            continue
        tree = shlex.quote(record["worktree"])
        unsaved = worker["there"] and worker["unsaved"]
        if unsaved and not worker["branch"]:
            lines.append("      It left %d uncommitted files on no branch. Take it up again to commit them on %s, or look "
                         "at them yourself." % (worker["unsaved"], record.get("branch") or "its branch"))
            continue
        # A worker's worktree is its session's own: the session may commit there, or clean it, and then remove it.
        to_merge = set(worker["unmerged"]) | ({worker["branch"]} if unsaved else set())
        branches = sorted(to_merge) or [worker["branch"]]
        merges = ["        git merge --no-edit %s" % name for name in branches if name in to_merge]
        first = AGENT_BRANCH + record["agent"]
        if not teamlib.git_ok(project.root, "rev-parse", "--verify", "--quiet", "refs/heads/" + first) or first in branches:
            first = None  # else: the branch Claude Code made, which holds no commit of its own
        if unsaved:
            lines.append("      It left %d uncommitted files. Take it up again to commit them, or commit them yourself:"
                         % worker["unsaved"])
            lines += ["        git -C %s add -A" % tree,
                      "        git -C %s commit -m %s" % (tree, shlex.quote("%s: what the worker left" % record.get("task")))]
        if worker["locked"]:
            # git removes no locked worktree without force, and its branch is checked out there.
            if merges:
                lines.append("      Then merge it:" if unsaved else "      To merge it:")
                lines += merges
            lines.append("      Claude Code holds its worktree locked: leave the worktree and its branch as they are, "
                         "and name them to the Coordinator.")
            continue
        removal = ["        git worktree remove %s" % tree] if worker["there"] else []
        lines.append("      Then merge and close it, never with force:" if unsaved else
                     "      To merge and close it, never with force:")
        lines += merges + removal + ["        git branch -d %s" % name for name in branches + [first] if name]
        if merges:
            lines.append("      Or, where you have given this attempt up: do not merge it, %sand name the attempt in your "
                         "next report:" % ("discard what it left uncommitted, " if unsaved else ""))
            discard = ["        git -C %s reset --hard" % tree, "        git -C %s clean -fd" % tree] if unsaved else []
            lines += discard + removal + ["        git branch -%s %s" % ("D" if name in worker["unmerged"] else "d", name)
                                          for name in branches + [first] if name]
    sys.stdout.write("\n".join(lines) + "\n")
    return 0


def command_worker_report(project, wanted):
    """Print what the team kept of one worker's report: every run's last message, as the worker gave it."""
    found = [record for record in teamlib.workers_of(project.root) if str(record.get("agent") or "").startswith(wanted)]
    exact = [record for record in found if record.get("agent") == wanted]
    found = exact or found
    if not found:
        raise teamlib.TeamError("no session of this worktree started a worker whose id begins with %r. "
                                "`check.py --workers` lists the workers and their ids" % wanted)
    if len(found) > 1:
        raise teamlib.TeamError("%d workers have an id that begins with %r: %s. Give more of the id"
                                % (len(found), wanted, ", ".join(record["agent"] for record in found)))
    report = teamlib.worker_report(project.root, found[0]["agent"])
    if not report.is_file():
        raise teamlib.TeamError("the team kept no report of the worker %s: it has not ended a run, or it ended without "
                                "a last message" % found[0]["agent"])
    text = read(report)
    sys.stdout.write(text if text.endswith("\n") else text + "\n")
    return 0


def leave_check(project):
    report = Report("team check: the leave check of %s" % project.root, LEAVE_CHECKS)
    branch = teamlib.git(project.root, "symbolic-ref", "--quiet", "--short", "HEAD", check=False)
    named = branch or current_branch(project)
    for line in teamlib.git(project.root, "status", "--porcelain").split("\n"):
        if line:
            report.fail(1, line)
    head = teamlib.git(project.root, "rev-parse", "HEAD")
    if not saved(project, named, head):
        report.fail(2, "%d commits of this checkout are on no branch of the remote, and in no merge: push them"
                    % not_on_remote(project, head))
    for line in teamlib.git(project.root, "stash", "list").split("\n"):
        if line:
            report.fail(3, line)
    elsewhere = {name for folder, name in worktrees(project)
                 if name and os.path.realpath(folder) != os.path.realpath(str(project.root))}
    refs = teamlib.git(project.root, "for-each-ref", "refs/heads", "--format=%(refname:short) %(objectname)")
    local = dict(line.split(" ") for line in refs.split("\n") if line)
    for name, commit in sorted(local.items()):
        # The branch Claude Code gives a worker's worktree. A worker commits on `<task branch>-w<n>`, which
        # check 5 sees; what it left here instead is seen by no other check, wherever it is checked out.
        of_a_worker = name.startswith(AGENT_BRANCH)
        # A branch that another worktree has checked out is that worktree's, and is not even compared.
        if name == branch or (name in elsewhere and not of_a_worker) or saved(project, name, commit):
            continue
        if not of_a_worker:
            report.fail(4, "the branch %s holds %d commits that are neither merged nor pushed"
                        % (name, not_on_remote(project, commit)))
        elif not teamlib.git_ok(project.root, "merge-base", "--is-ancestor", commit, head):
            report.fail(4, "the branch %s, which Claude Code made for a worker, holds %d commits that are neither "
                        "merged nor pushed" % (name, not_on_remote(project, commit)))
    # The workers that sessions of this worktree started are on record, whatever they called their branches.
    told = set()
    for worker in workers_here(project):
        who = "the worker %s" % worker["record"]["agent"][:9]
        if worker["there"] and worker["locked"] and not worker["unsaved"] and not worker["unmerged"]:
            # Nothing would be lost, and git removes no locked worktree without force: it is a leftover for the author.
            told.add(worker["branch"])
            report.note("check 5: %s still has its worktree %s, which Claude Code holds locked. Its work is merged and "
                        "nothing is uncommitted: name it to the Coordinator, who names it to the author"
                        % (who, worker["record"]["worktree"]))
        elif worker["there"]:
            told.add(worker["branch"])
            report.fail(5, "%s still has its worktree %s, on the branch %s, with %s%s"
                        % (who, worker["record"]["worktree"], worker["branch"] or "none",
                           "%d uncommitted files" % worker["unsaved"] if worker["unsaved"] else "no uncommitted file",
                           "; Claude Code holds it locked" if worker["locked"] else ""))
        for name, count in sorted(worker["unmerged"].items()):
            told.add(name)
            report.fail(5, "%s left %d commits on the branch %s that are not merged into this checkout" % (who, count, name))
    # A worktree that Claude Code made for a worker of which nothing is on record, in any session: the hook that
    # writes the record did not run. Whose worker it was cannot be told, so every leave check names it.
    recorded = {os.path.realpath(record["worktree"]) for record in all_worker_records(project) if record.get("worktree")}
    here = os.path.realpath(str(project.root))
    for folder, name in worktrees(project):
        tree = os.path.realpath(folder)
        if os.path.basename(tree).startswith("agent-") and tree != here and tree not in recorded:
            unsaved = [line for line in teamlib.git(tree, "status", "--porcelain", check=False).split("\n") if line]
            report.fail(5, "the worktree %s, which Claude Code made for a worker, is on no record; it is on the branch "
                        "%s, with %s" % (folder, name or "none",
                                         "%d uncommitted files" % len(unsaved) if unsaved else "no uncommitted file"))
    # A worker branch by its name: one with no record, such as a sub-session's.
    task_branch = named if teamlib.task_of_branch(named or "") and not _WORKER.match(named or "") else None
    for name in sorted(local):
        worker = _WORKER.match(name)
        if (worker and name not in told and teamlib.task_of_branch(name)
                and (task_branch is None or worker.group(1) == task_branch)):
            where = [folder for folder, checked_out in worktrees(project) if checked_out == name]
            report.fail(5, "the worker branch %s is still there%s" % (name, ", with its worktree " + where[0] if where else ""))
    for role, task_id in roles_here(project, named):
        this = newest_folder(project, task_id)
        merged = teamlib.merge_commit(project.root, project.pmap, task_id)
        if this.exists() and not merged and this.holder() == role:
            report.fail(6, "the %s holds %s, which is \"%s\": hand it over, or tell the Coordinator"
                        % (role, task_id, this.state()))
    # The tool cannot tell whether proposals were sent: it says so, and holds nothing (learning design, Section 6).
    report.note("before you leave, send the Coordinator your proposals for lessons, if a check other than your own "
                "showed you a better way of working")
    return report


# ---------------------------------------------------------------------------
# --launch: the commit a run is launched at (docs/task-workflow.md, Section 10)


def command_launch(project, task_id):
    if not teamlib.TASK_ID.fullmatch(task_id):
        raise teamlib.TeamError("%r is not a task id" % task_id)
    try:
        head = teamlib.launch_commit(project.root, project.pmap, task_id)
    except teamlib.TeamError as error:
        raise teamlib.TeamError("%s. Nothing may be launched. (If the default branch moved, run "
                                "`git fetch %s` and merge it first.)" % (error, project.pmap.remote))
    lines = ["%s may be launched." % task_id,
             "Run commit:     %s  (record as `run_commit: %s` in report-<n>.md)" % (head, head[:12]),
             "Default branch: %s  (merged into this branch; code and configurations are clean)" % project.pmap.default_ref(),
             "Launch in this task worktree (Never from the main folder), then record `run_commit` in your report."]
    setup = project.pmap.data.get("setup")
    if setup:
        lines.append("  " + setup)
    sys.stdout.write("\n".join(lines) + "\n")
    return 0


# ---------------------------------------------------------------------------
# the branch `records`, which starts again from the default branch once its pull request has merged


def merged_records(project, base):
    """The newest commit on the default branch, since `records` left it, that a records pull request made; or None."""
    listed = teamlib.git(project.root, "log", "--first-parent", "--format=%H %s", base + ".." + project.pmap.default_ref())
    for line in listed.split("\n"):
        commit, _, subject = line.partition(" ")
        if subject.startswith("Records: "):
            return commit
    return None


def carried_by(project, base, merged):
    """The commit of `records` whose records the merged pull request carried, and the files in which the nearest differs.

    A squash merge leaves no link between the two, so they are compared by content: the files that `records`
    has changed since it left the default branch, and those that the merge changed.
    """
    names = set(teamlib.git(project.root, "diff", "--name-only", base, "HEAD").split("\n"))
    names |= set(teamlib.git(project.root, "diff", "--name-only", merged + "^", merged).split("\n"))
    names = sorted(name for name in names if name)
    nearest = None
    for commit in teamlib.git(project.root, "rev-list", "--first-parent", base + "..HEAD").split("\n"):
        if not commit:
            continue
        differ = [name for name in teamlib.git(project.root, "diff", "--name-only", commit, merged, "--", *names).split("\n") if name]
        if not differ:
            return commit, []
        if nearest is None or len(differ) < len(nearest):
            nearest = differ
    return None, nearest or names


def to_replay(project, carried):
    """The commits of `records` after the one that was carried, oldest first, without its merges of the default branch."""
    replay = []
    for commit in teamlib.git(project.root, "rev-list", "--reverse", "--first-parent", carried + "..HEAD").split("\n"):
        if not commit:
            continue
        if len(teamlib.git(project.root, "rev-list", "--parents", "-n", "1", commit).split()) > 2:
            if teamlib.git(project.root, "diff-tree", "--cc", "--no-commit-id", "--name-only", commit):
                raise teamlib.TeamError("the merge %s on `records` holds changes of its own, which a replay would lose. "
                                        "Change nothing, and tell the author" % commit[:12])
            continue
        replay.append(commit)
    return replay


def command_records(project):
    """Say whether `records` starts again from the default branch, and print the commands. It changes nothing itself.

    Records pull requests merge by squash, so git cannot see that the default branch holds what `records`
    sent, and a merge of the default branch conflicts as soon as `records` has a newer commit (issue 25).
    """
    remote, default = project.pmap.remote, project.pmap.default_ref()
    if teamlib.git(project.root, "symbolic-ref", "--quiet", "--short", "HEAD", check=False) != "records":
        raise teamlib.TeamError("--records is run on the branch `records`, in the Coordinator's own worktree")
    if teamlib.git(project.root, "status", "--porcelain", "--untracked-files=no"):
        raise teamlib.TeamError("this worktree holds changes that are not committed. Commit them first")
    base = branch_point(project)
    if not base:
        raise teamlib.TeamError("`records` and %s share no commit" % default)
    merged = merged_records(project, base)
    old = teamlib.git(project.root, "rev-parse", "HEAD")
    if merged is None:
        lines = ["No records pull request has merged since `records` left %s, so it goes on as it is." % default]
        if base != teamlib.git(project.root, "rev-parse", default):
            lines += ["The default branch has moved. To bring it in:", "  git merge --no-edit %s" % default]
        sys.stdout.write("\n".join(lines) + "\n")
        return 0
    carried, differ = carried_by(project, base, merged)
    if carried is None:
        raise teamlib.TeamError("%s changed %s and no commit of `records` holds the same. Someone else changed a record, or a "
                                "pull request came from elsewhere. Change nothing, and tell the author"
                                % (merged[:12], ", ".join(differ[:8])))
    replay = to_replay(project, carried)
    there = remote + "/records"
    lines = ["`records` starts again from %s." % default,
             "Merged:    %s  %s" % (merged[:12], teamlib.git(project.root, "log", "-1", "--format=%s", merged)),
             "It holds:  %s, the same records, file by file" % carried[:12],
             "Replayed:  %s" % (", ".join(commit[:12] for commit in replay) or "nothing; no commit is newer"),
             "Way back:  git switch -C records %s" % old[:12],
             "Run one at a time, and stop at the first that fails. If the replay conflicts: `git cherry-pick --abort`, then",
             "the way back, and tell the author.",
             "  git switch -C records --no-track %s" % default]
    if replay:
        lines.append("  git cherry-pick " + " ".join(commit[:12] for commit in replay))
    lines.append("  " + teamlib.call_of("check", project.root))
    if teamlib.git_ok(project.root, "rev-parse", "--verify", "--quiet", "refs/remotes/" + there):
        if not teamlib.git_ok(project.root, "merge-base", "--is-ancestor", there, old):
            raise teamlib.TeamError("%s holds commits that this worktree does not have. Bring them in first: "
                                    "git pull --ff-only %s records" % (there, remote))
        lines.append("  git push %s --delete records    # %s still has the old branch, whose commits are all here. Only when no"
                     % (remote, remote))
        lines.append("                                  # records pull request is open: deleting the branch closes it")
    lines.append("  git push %s records" % remote)
    sys.stdout.write("\n".join(lines) + "\n")
    return 0


# ---------------------------------------------------------------------------
# the stages, as the default branch shows them


def stage_named(title):
    """The stage a commit's title names: by a task id, or by the words "stage <n>"."""
    match = re.match(r"S(\d+)-[TV]\d+\b", title)
    if match:
        return int(match.group(1))
    match = re.search(r"\bstage (\d+)\b", title)
    return int(match.group(1)) if match else None


def deployed_from(project):
    """The first commit of the default branch that holds the lock, or in a project that never held the team's files the
    project map: the team's work begins there.

    None where no commit of the default branch holds either; the whole history then counts, as in a
    project that began with the team.
    """
    for name in (teamlib.LOCK_FILE, teamlib.MAP_FILE):
        listed = teamlib.git(project.root, "rev-list", "--first-parent", "--reverse", project.pmap.default_ref(), "--", name, check=False)
        commits = [line for line in (listed or "").split("\n") if line]
        if commits:
            return commits[0]
    return None


def stage_history(project):
    """Every commit of the default branch, oldest first, with the stage it belongs to: (commit, date, title, stage).

    A commit belongs to the stage its title names. One that names none belongs to the stage
    of the last commit before it that names one, and to the first stage named when none precedes.
    A commit from before the team was deployed belongs to no stage, whatever its title says.
    """
    log = teamlib.git(project.root, "log", "--first-parent", "--reverse", "--date=short",
                      "--format=%H%x09%ad%x09%s", project.pmap.default_ref(), check=False)
    commits = [line.split("\t", 2) for line in log.split("\n") if line.count("\t") >= 2]
    first = deployed_from(project)
    began = next((index for index, item in enumerate(commits) if item[0] == first), 0)
    named = [stage_named(title) if index >= began else None for index, (_, _, title) in enumerate(commits)]
    current = next((stage for stage in named if stage is not None), None)
    found = []
    for index, ((commit, date, title), stage) in enumerate(zip(commits, named)):
        if index < began:
            found.append((commit, date, title, None))
            continue
        current = stage if stage is not None else current
        found.append((commit, date, title, current))
    return found


def before_stage(project, stage):
    """The commit of the default branch just before a stage began; None when the stage began with the history."""
    history = stage_history(project)
    first = next((index for index, item in enumerate(history) if item[3] == stage), None)
    if first is None:
        raise teamlib.TeamError("no commit on %s belongs to stage %d" % (project.pmap.default_ref(), stage))
    return history[first - 1][0] if first > 0 else None


def command_reserved_merges(project, stage):
    reserved = teamlib.ProjectMap.at(project.root, project.pmap.default_ref())
    commits = [item for item in stage_history(project) if item[3] == stage]
    if not commits:
        raise teamlib.TeamError("no commit on %s belongs to stage %d" % (project.pmap.default_ref(), stage))
    lines = ["team check: the merges of stage %d that touched a reserved path" % stage]
    touched = 0
    for commit, date, title, _ in commits:
        if teamlib.git_ok(project.root, "rev-parse", "--verify", "--quiet", commit + "^"):
            names = teamlib.git(project.root, "diff", "--name-only", commit + "^", commit)
        else:
            names = teamlib.git(project.root, "show", "--name-only", "--format=", commit)
        found = {}
        for name in names.split("\n"):
            for group in reserved.reserved_classes(name) if name else []:
                found.setdefault(group, []).append(name)
            if name and name == reserved.data.get("paths", {}).get("delegations") and not reserved.reserved_classes(name):
                found.setdefault("delegations", []).append(name)  # merges by itself where it may; the author sees it here
        if not found:
            continue
        touched += 1
        lines.append("  %s  %s  %s" % (commit[:12], date, title))
        for group in sorted(found):
            names = found[group]
            lines.append("      %s  %s%s" % (group, ", ".join(names[:5]),
                                              " and %d more" % (len(names) - 5) if len(names) > 5 else ""))
    lines.append("%d of the %d merges of stage %d touched a reserved path" % (touched, len(commits), stage))
    sys.stdout.write("\n".join(lines) + "\n")
    return 0


# ---------------------------------------------------------------------------
# --learning-report: the measures of learning (docs/learning.md, Section 8; docs/models.md, Section 7)

_EVENT = re.compile(r"^Event:\s*(defect after pass|blocked|escalation (E\d))[,:]?\s+(S\d+-[TV]\d+)", re.M)
_APPLIED = re.compile(r"(\d+)\s*·\s*defects despite it:\s*(\d+)")


def without_fences(text):
    kept, in_fence = [], False
    for line in text.split("\n"):
        if line.startswith("```"):
            in_fence = not in_fence
        elif not in_fence:
            kept.append(line)
    return "\n".join(kept)


_RULE = re.compile(r"\bE\d\b")


def raises_named(body):
    """The escalation rules that a report or a review names as the cause of a raise.

    The field `Models` names the rule in whatever words the role chose: "raised by E4", "raised from high by E4".
    Outside that field only the words "raised by E<n>" count, so that a rule which is merely discussed is not one.
    """
    found, inside = set(re.findall(r"raised by (E\d)", body)), False
    for line in body.split("\n"):
        if line.startswith("Models:"):
            inside = True
        elif inside and not line.startswith((" ", "\t")):
            inside = False
        if inside:
            found.update(_RULE.findall(line))
    return found


def stage_tasks(project, stage):
    """What the folders of a stage's tasks show, one mapping for each task."""
    found = []
    for task_id in task_ids(project):
        if teamlib.task_stage(task_id) != stage:
            continue
        this = task(project, task_id)
        brief = this.brief()
        verdicts = [this.verdict(number) for number in this.rounds("review")]
        raised = set()
        for kind in ("report", "review"):
            for number in this.rounds(kind):
                raised.update(raises_named(this.record("%s-%d.md" % (kind, number))[1]))
        found.append({"id": task_id, "kind": brief.get("kind", "?"), "owner": brief.get("owner", "?"),
                      "rounds": this.last_round(), "reviewed": bool(verdicts),
                      "sent_back": "changes requested" in verdicts, "blocked": "blocked" in verdicts,
                      "raised": raised})
    return found


def stage_events(project, stage):
    """The events of a stage that the decision log records with an `Event:` line, whatever the log's form."""
    log = folder_of(project, "decision_log")
    text = without_fences(read(log)) if log is not None and log.is_file() else ""
    events = {"defect": [], "blocked": [], "escalation": []}
    for match in _EVENT.finditer(text):
        if teamlib.task_stage(match.group(3)) != stage:
            continue
        if match.group(2):
            events["escalation"].append((match.group(2), match.group(3)))
        else:
            events["defect" if match.group(1).startswith("defect") else "blocked"].append(match.group(3))
    return events


def lessons_at(project, ref):
    """Every lesson of the project, by id: from this checkout, or as a commit has them."""
    found = {}
    folder = project.pmap.path("lessons")
    if ref is None:
        texts = [read(path) for path in sorted((project.root / folder).glob("*.md"))] if (project.root / folder).is_dir() else []
    else:
        texts = [teamlib.show(project.root, ref, name) or "" for name in teamlib.list_files(project.root, ref, folder + "/")]
    for text in texts:
        for entry in teamlib.lessons(text):
            match = _APPLIED.search(entry["fields"].get("Applied", ""))
            entry["applied"], entry["despite"] = (int(match.group(1)), int(match.group(2))) if match else (0, 0)
            found[entry["id"]] = entry
    return found


def table_lines(header, rows):
    if not rows:
        return ["None.", ""]
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines.extend("| " + " | ".join(str(cell) for cell in row) + " |" for row in rows)
    return lines + [""]


def learning_report(project, stage):
    ref = project.pmap.default_ref()
    if not teamlib.git_ok(project.root, "merge-base", "--is-ancestor", ref, "HEAD"):
        raise teamlib.TeamError("this checkout is behind %s: merge it in first, so that the report reads every "
                                "record of the stage" % ref)
    if stage is None:
        stages = [teamlib.task_stage(task_id) for task_id in task_ids(project)]
        if not stages:
            raise teamlib.TeamError("there is no task folder yet, so there is nothing to report")
        stage = max(stages)
    tasks = stage_tasks(project, stage)
    kind_of = {item["id"]: item["kind"] for item in tasks}
    owner_of = {item["id"]: item["owner"] for item in tasks}
    events = stage_events(project, stage)
    kinds = sorted({item["kind"] for item in tasks})
    blocked = sorted({item["id"] for item in tasks if item["blocked"]} | set(events["blocked"]))
    raises = {(rule, item["id"]) for item in tasks for rule in item["raised"]} | set(events["escalation"])
    head = teamlib.git(project.root, "rev-parse", "--short", "HEAD")
    lines = ["# Learning report · stage %d" % stage, "",
             "Made by `check.py --learning-report` from the records at commit %s, with no agent's judgment. "
             "Stages differ in difficulty, so a trend is a signal and not proof." % head, "",
             "## Second rounds", ""]
    rows = []
    for kind in kinds:
        reviewed = [item for item in tasks if item["kind"] == kind and item["reviewed"]]
        back = [item for item in reviewed if item["sent_back"]]
        if reviewed:
            rows.append((kind, len(reviewed), len(back), "%d%%" % round(100.0 * len(back) / len(reviewed))))
    lines += table_lines(("Kind of work", "Tasks reviewed", "Sent back at least once", "Share"), rows)
    lines += ["## Defects after a pass", ""]
    rows = []
    for kind in sorted({kind_of.get(task_id, "?") for task_id in events["defect"]}):
        found = [task_id for task_id in events["defect"] if kind_of.get(task_id, "?") == kind]
        rows.append((kind, len(found), ", ".join(found)))
    lines += table_lines(("Kind of work", "Defects", "In"), rows)
    lines += ["## Blocked tasks", "", "%d: %s" % (len(blocked), ", ".join(blocked)) if blocked else "None.", "",
              "## Escalations", ""]
    rows = []
    for rule in sorted({rule for rule, _ in raises}):
        found = sorted(task_id for raised, task_id in raises if raised == rule)
        rows.append((rule, len(found), ", ".join(found)))
    lines += table_lines(("Rule", "Tasks", "In"), rows)

    # The scheduling rule (docs/DESIGN.md, Section 5.7): where parallel work was turned on, beside what became of the task.
    lines += ["## Parallel work", ""]
    rows = []
    for item in tasks:
        brief = teamlib.Task.at(project.root, project.pmap, item["id"], ref).brief()
        if str(brief.get("workers") or "0").strip() not in ("0", ""):
            rows.append((item["id"], brief.get("workers"), "yes" if item["sent_back"] else "no",
                         list(events["defect"]).count(item["id"])))
    if rows:
        lines += table_lines(("Task", "Writing workers allowed", "Sent back", "Defects after a pass"), rows)
    else:
        lines += ["None: every task of the stage was done in its owner's session.", ""]

    now = lessons_at(project, None)
    start = before_stage(project, stage)
    then = lessons_at(project, start) if start else {}
    lines += ["## Lessons", ""]
    added = sorted(lesson_id for lesson_id, entry in now.items() if entry["stage"] == stage)
    lines.append("Added:     %s" % (", ".join(added) or "none"))
    for word, status in (("Approved", "active"), ("Rejected", "rejected"), ("Retired", "retired"), ("Promoted", "promoted")):
        moved = sorted(lesson_id for lesson_id, entry in now.items()
                       if entry["status"] == status and then.get(lesson_id, {}).get("status") != status)
        lines.append("%-10s %s" % (word + ":", ", ".join(moved) or "none"))
    lines.append("")
    rows = [(lesson_id, entry["applied"], entry["despite"]) for lesson_id, entry in sorted(now.items())
            if entry["status"] == "active"]
    lines += table_lines(("Active lesson", "Applied", "Defects found despite it"), rows)
    try:
        two_back = before_stage(project, stage - 1) if stage > 1 else None
    except teamlib.TeamError:
        two_back = None
    earlier = lessons_at(project, two_back) if two_back else {}
    standing = sorted(lesson_id for lesson_id, entry in now.items() if entry["status"] == "standing")
    if standing:
        lines.append("Standing:  %s" % ", ".join(standing))
    unused = sorted(lesson_id for lesson_id, entry in now.items()
                    if entry["status"] in teamlib.LEARNED_IN_EFFECT and lesson_id in earlier
                    and earlier[lesson_id]["applied"] == entry["applied"])
    lines += ["Not applied in two stages, for the author to keep or retire: %s" % (", ".join(unused) or "none"), "",
              "## Models: the stage by role and kind of work", ""]
    rows, proposals = [], []
    for owner, kind in sorted({(item["owner"], item["kind"]) for item in tasks}):
        group = [item for item in tasks if (item["owner"], item["kind"]) == (owner, kind)]
        ids = {item["id"] for item in group}
        by_rule = {}
        for rule, task_id in raises:
            if task_id in ids:
                by_rule.setdefault(rule, set()).add(task_id)
        rows.append((owner, kind, len(group), "%.1f" % (sum(item["rounds"] for item in group) / float(len(group))),
                     sum(1 for task_id in events["defect"] if task_id in ids),
                     sum(1 for task_id in blocked if task_id in ids),
                     ", ".join("%s × %d" % (rule, len(found)) for rule, found in sorted(by_rule.items())) or "none"))
        for rule, found in sorted(by_rule.items()):
            if len(found) > 1:
                proposals.append("- %s, %s: rule %s raised it in %d tasks (%s). Proposal: raise its default by one step"
                                 % (kind, owner, rule, len(found), ", ".join(sorted(found))))
    lines += table_lines(("Role", "Kind of work", "Tasks", "Rounds per task", "Defects after a pass", "Blocked",
                          "Escalations"), rows)
    lines += ["Proposed raises of the model policy, for the author to decide:", ""]
    lines += proposals or ["None: no rule raised the same kind of work more than once."]
    sys.stdout.write("\n".join(lines) + "\n")
    return 0


# ---------------------------------------------------------------------------
# --request <id> --issue-body: the issue part of an approved request (docs/maintenance.md, Section 3.5)

TEAM_FILES = teamlib.TEAM_ISSUE_FILES
_PATH = teamlib._ISSUE_PATH


def looks_like_a_path(word):
    return teamlib.looks_like_a_path(word)


def repository_names(project):
    """The names by which the project's repository is known on GitHub: `owner/name`, and the name."""
    return teamlib.repository_names(project.root, project.pmap)


def screen_issue(project, text):
    """Why an issue part may not be filed: a simple screen for project content, not a proof that there is none."""
    return teamlib.screen_issue(project.root, project.pmap, text)


def without_links(text):
    return teamlib.without_links(text)


def command_issue_body(project, request_id):
    issue = teamlib.extract_screened_issue_body(project.root, project.pmap, request_id)
    sys.stdout.write(issue + "\n")
    return 0


# ---------------------------------------------------------------------------
# --lessons


def command_lessons(project, role):
    if role not in teamlib.ROLES:
        sys.stderr.write("%r is not a role of the team. The roles are: %s\n" % (role, ", ".join(teamlib.ROLES)))
        return 1
    text = teamlib.lessons_in_effect(project.root, project.pmap, role)
    if text:
        sys.stdout.write(text)
    return 0


# ---------------------------------------------------------------------------


def finish(report):
    sys.stdout.write(report.render())
    return 0 if report.ok() else 2


def parser():
    parse = argparse.ArgumentParser(prog="check.py", description="The check tool of the Engineering Experiment Team.")
    parse.add_argument("--task", metavar="ID", help="the ten checks of one task")
    parse.add_argument("--offline", action="store_true", help="with --task: skip the GitHub checks")
    parse.add_argument("--pr-body", action="store_true", help="with --task: print the body of the task's pull request")
    parse.add_argument("--closing", action="store_true", help="at the close of a stage: unmarked entries fail")
    parse.add_argument("--ci", action="store_true", help="the team-check job of CI")
    parse.add_argument("--review-gate", action="store_true", help="the review-gate status of CI")
    parse.add_argument("--reserved-gate", action="store_true", help="the reserved gate of CI: list the reserved paths a pull request changes")
    parse.add_argument("--workers", metavar="WORKER", nargs="?", const="", default=None,
                       help="list the workers that sessions of this worktree started; with a worker's id, or the "
                            "start of one: print the report that the team kept of that worker")
    parse.add_argument("--leave", action="store_true", help="the leave check before a worktree is closed")
    parse.add_argument("--lessons-sent", action="store_true", help=argparse.SUPPRESS)  # of an earlier release: no effect
    parse.add_argument("--launch", metavar="ID", help="find and confirm the commit a run is launched at")
    parse.add_argument("--records", action="store_true",
                       help="on the branch `records`: how it starts again once a records pull request has merged")
    parse.add_argument("--accept-note", metavar="STAGE",
                       help="on the branch `records`: set the note of a stage folder, such as stage-1, to accepted")
    parse.add_argument("--reserved-merges", metavar="STAGE", type=int, help="the stage's merges that touched a reserved path")
    parse.add_argument("--lessons", metavar="ROLE", help="print the lessons in effect for a role")
    parse.add_argument("--learning-report", action="store_true", help="the measures of learning")
    parse.add_argument("--stage", metavar="N", type=int, help="with --learning-report: the stage; the newest one otherwise")
    parse.add_argument("--request", metavar="ID", help="with --issue-body: a request to the team")
    parse.add_argument("--issue-body", action="store_true", help="with --request: print the issue part of an approved request")
    return parse


def wrong_call(message):
    sys.stderr.write("[team check] " + message + "\n")
    return 1


def main(arguments):
    options = parser().parse_args(arguments)
    if options.pr_body and not options.task:
        return wrong_call("--pr-body needs --task <id>")
    if options.offline and not options.task:
        return wrong_call("--offline needs --task <id>")
    if bool(options.request) != bool(options.issue_body):
        return wrong_call("--request <id> and --issue-body go together")
    if options.stage is not None and not options.learning_report:
        return wrong_call("--stage goes with --learning-report")
    try:
        project = Project(os.getcwd())
        if options.lessons:
            return command_lessons(project, options.lessons)
        if options.request:
            return command_issue_body(project, options.request)
        if options.workers:
            return command_worker_report(project, options.workers)  # it only reads, also while a merge is unfinished
        begun = teamlib.unfinished(project.root)
        if begun:
            raise teamlib.TeamError("a %s is unfinished in this worktree, so nothing is checked and nothing is pushed. "
                                    "Finish it, or go back with `git %s --abort`" % (begun, begun))
        if options.records:
            return command_records(project)
        if options.accept_note:
            return command_accept_note(project, options.accept_note)
        if options.reserved_gate:
            return command_reserved_gate(project)
        if options.review_gate:
            return command_review_gate(project)
        if options.ci:
            return command_ci(project)
        if options.workers is not None:
            return command_workers(project)
        if options.leave:
            return finish(leave_check(project))
        if options.launch:
            return command_launch(project, options.launch)
        if options.reserved_merges is not None:
            return command_reserved_merges(project, options.reserved_merges)
        if options.learning_report:
            return learning_report(project, options.stage)
        if options.pr_body:
            sys.stdout.write(pr_body(project, options.task))
            return 0
        if options.task:
            return finish(task_checks(project, options.task, github=not options.offline))
        return finish(team_check(project, closing=options.closing))
    except teamlib.TeamError as error:
        sys.stderr.write("[team check] " + str(error) + "\n")
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
