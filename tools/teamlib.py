"""Shared code of the Engineering Experiment Team's hooks and tools.

It lies beside `check.py` and `role.py`: in the folder `tools/` of the team's plugin (docs/plugin.md), or in `.claude/team/`
of a project that holds the team's files itself (docs/deployment.md, Sections 2 and 3). The hooks load it from there. It uses
only Python's standard library.

It holds what every script needs in the same way: the project map, path patterns,
the headers and forms of the records, the role markers, and questions to git.
"""
from __future__ import annotations

import contextlib
import fcntl
import fnmatch
import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
import threading
import time
from pathlib import Path

MIN_PYTHON = (3, 12)

ROLES = ("coordinator", "developer", "experimenter", "reviewer", "mathematician", "librarian", "analyst")
KINDS = ("code", "runs", "results", "mathematics", "card")
OWNER_OF_KIND = {"code": "developer", "runs": "experimenter", "results": "analyst",
                 "mathematics": "mathematician", "card": "librarian"}
RECORD_TYPES = ("brief", "inner", "report", "review", "audit", "note", "math", "check", "card",
                "answer", "index", "change", "request", "lessons")
STATUSES = ("draft", "submitted", "checked", "accepted", "superseded")
VERDICTS = ("pass", "changes requested", "blocked")
WEIGHTS = ("blocks", "to fix", "note", "question")
MAX_ROUNDS = 3

OWNER_TASK_FILES = re.compile(r"(brief(-\d+)?|inner-\d+|report-\d+)\.md")
REVIEW_TASK_FILES = re.compile(r"review-\d+\.md")
TASK_RECORD_FILES = re.compile(r"(brief(-\d+)?|inner-\d+|report-\d+|review-\d+|dropped)\.md")

# What an issue filed to the team repository may name: the team's own files, as the team repository and a deployment have them.
TEAM_ISSUE_FILES = (
    "agents/", "skills/", "hooks/", "tools/", "templates/", "ci/", "docs/", "migrations/", "tests/", "bin/", ".claude-plugin/",
    ".claude/agents/", ".claude/skills/team-", ".claude/hooks/team/", ".claude/team/",
    ".github/workflows/team-ci.yml", ".github/workflows/team-ci-check.yml", ".github/workflows/team-ci-default.yml",
)
_ISSUE_PATH = re.compile(r"[A-Za-z0-9_.~*<>-]*(?:/[A-Za-z0-9_.*<>-]+)+/?")
_PROJECT_ROOT_WORDS = frozenset({
    "src", "data", "plan", "runs", "results", "configs", "checks", "references",
    "paper", "scripts", "archive", "env", "team", "lib", "pkg", "bin", "build",
    "dist", "out", "logs", "models", "notebooks", "experiments", "figures", "tables",
})

TASK_ID = re.compile(r"S(\d+)-([TV])(\d+)")

# The team is loaded in one of two ways: as files of the project, where its roles and commands have their bare names, or
# as the plugin `eet`, where Claude Code writes the plugin's name in front. Both name the same thing, and every hook, tool
# and guard reads a name through `bare` before it compares it.
PLUGIN = "eet"
_COMMAND_NAME = r"/(?:%s:)?team-[a-z]" % PLUGIN
TEAM_COMMAND_LINE = re.compile(r"(?m)^[\s>*`\"'-]*" + _COMMAND_NAME)

MAP_FILE = "team/project.json"
RECORD_FORMAT = 1  # the form of a project's records that this release reads; a map that names none has the first
LOCK_FILE = "team/deploy-lock.json"
MARKER_FOLDER = "team-roles"
DELIVERY_CHECKS = ("tests", "team-check", "review-gate")  # what a delivery waits for, where the map names nothing else

# What the hooks keep in the git folder that all worktrees share: the roles of the sessions with the records of
# workers, what the author typed, the status tool's records, and the signaling bus records. The write guard closes these
# folders to the edit tools, and the command guard refuses a command that names one (docs/commands-and-modes.md,
# Section 3; docs/status.md, Section 9; docs/session-bus.md, Section 3).
AUTHOR_FOLDER = "team-author"
STATUS_FOLDER = "team-status"
BUS_FOLDER = "team-bus"
RECORD_FOLDERS = (MARKER_FOLDER, AUTHOR_FOLDER, STATUS_FOLDER, BUS_FOLDER)

# Claude Code's settings of a project: the team's hooks are entries there, so no session edits them.
SETTINGS_FILES = (".claude/settings.json", ".claude/settings.local.json")

# The deployed files: whatever begins with one of these belongs to the team, and nobody edits it in a project
# (docs/deployment.md, Section 3). They name places and no single file: an update is judged by the tool that is
# already installed, which must also know the files that a later release adds.
DEPLOYED = (".claude/agents/", ".claude/skills/team-", ".claude/hooks/team/", ".claude/team/", ".github/workflows/team-ci")


# ---------------------------------------------------------------------------
# which copy of the team this is: the plugin's, or the project's own

OWN = Path(os.path.abspath(__file__)).parent  # the folder of this file, as it was named: a link in the way stays one
PLUGIN_VARIABLE = "EET_PLUGIN"  # the plugin's folder, which `hooks/hooks.json` and `bin/eet` hand to what they start
TOOLS = ("role", "bus", "check", "deliver")  # what `eet` runs

# The files that GitHub's checks take from the default branch (`ci/team-ci-check.yml`). They load nothing into a session.
FOR_GITHUB = ("check.py", "teamlib.py", "authorlib.py")
OF_THE_TEAM = "of the Engineering Experiment Team"  # how each role's file begins; an agent of the project's own may bear a role's name


def as_plugin():
    """Whether this process belongs to the team's plugin, and not to a copy of the team that a project holds."""
    named = os.environ.get(PLUGIN_VARIABLE)
    return bool(named) and os.path.realpath(named) == os.path.realpath(OWN.parent)


def loaded_version():
    """The version of the team that this file came with, or "none"."""
    for path in (OWN / "VERSION", OWN.parent / "VERSION"):
        if path.is_file():
            return path.read_text(encoding="utf-8").strip()
    return "none"


def _text_or_nothing(path):
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _what_loads_the_team(place):
    """The files of one folder that load the team into a session: a hook, a skill, a role's agent, or settings that name a hook.
    What Python leaves behind when its source is gone is none."""
    claude = Path(place) / ".claude"
    yield from sorted((claude / "hooks" / "team").glob("*.py"))
    yield from sorted(claude.glob("skills/team-*/SKILL.md"))
    yield from (path for path in (claude / "agents" / (role + ".md") for role in ROLES) if path.is_file() and OF_THE_TEAM in _text_or_nothing(path))
    yield from (path for path in (Path(place) / name for name in SETTINGS_FILES) if ".claude/hooks/team/" in _text_or_nothing(path))


def loads_the_team(place):
    """Whether what lies in this one folder loads the team into a session."""
    return next(_what_loads_the_team(place), None) is not None


def came_back(place):
    """The team's files in one folder that no project over the bridge holds, by their path there: what loads the team, the rest of
    its folders, and the tools that the plugin has."""
    place = Path(place)
    found = set(_what_loads_the_team(place)) | {path for path in place.glob(".claude/skills/team-*/**/*")} \
        | {path for path in place.glob(".claude/hooks/team/**/*")} | {path for path in place.glob(".claude/team/**/*") if path.name not in FOR_GITHUB}
    names = [path.relative_to(place) for path in found if path.is_file()]
    return sorted(name.as_posix() for name in names if "__pycache__" not in name.parts and not name.name.startswith("."))


def _places_of(folder):
    """A folder, its worktree, and the project's main folder."""
    try:
        return [Path(folder)] + [place for place in (worktree_root(folder), main_folder(folder)) if place is not None]
    except TeamError:
        return [Path(folder)]  # no repository: only the folder itself can hold something


def tracked_installation(folder):
    """The folder that holds the team as files of the project, this worktree or the project's main folder; or None. The checks that
    a bridged project keeps for GitHub load nothing into a session, so they are no such installation."""
    return next((place for place in _places_of(folder) if loads_the_team(place)), None)


def lock_of(place):
    """What the lock of one folder says: {} where there is none, or none that can be read."""
    try:
        found = json.loads((Path(place) / LOCK_FILE).read_text(encoding="utf-8"))
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


def bridged(place):
    """Whether the lock of one folder is that of a bridge: the project's sessions load the team as a plugin, and of the team's files
    it keeps only the checks that GitHub runs (docs/plugin.md, Section 7)."""
    return lock_of(place).get("bridge") is True


def holds_the_team(place):
    """Whether the sessions of a project get the team from the project's own files, or would if these were whole. False where they
    load it as a plugin, behind a bridge or without one."""
    return tracked_installation(place) is not None or (Path(place) / LOCK_FILE).is_file() and not bridged(place)


def call_of(tool, folder=None):
    """How a session here runs one of the team's tools: `eet role`, or the file that the project holds."""
    if as_plugin() or folder is not None and tracked_installation(folder) is None:
        return "eet " + tool
    return "python3 .claude/team/%s.py" % tool


class TeamError(Exception):
    """Something in the project's team files is missing or wrong, in a way the caller reports."""


class Busy(TeamError):
    """Another process holds a record of the team for longer than anybody should."""


class Unreadable(TeamError):
    """A file that a check reads and that is not text in UTF-8. The check that reads it fails on it; nothing else stops."""


def bare(name):
    """A name of the team without the plugin's: `eet:reviewer` is `reviewer`, and `/eet:team-mode` is `/team-mode`."""
    text = str(name or "")
    slash, rest = ("/", text[1:]) if text.startswith("/") else ("", text)
    return slash + rest[len(PLUGIN) + 1:] if rest.startswith(PLUGIN + ":") else text


def begins_with_a_command(text):
    """Whether a line of a text begins with a command of the team, by either name. Only a person types one."""
    return bool(TEAM_COMMAND_LINE.search(str(text or "")))


def write_whole(path, text):
    """Write a file so that a reader sees the old text or the new one, whole, whatever interrupts this."""
    path = Path(path)
    partial = path.with_name("%s.partial.%s" % (path.name, secrets.token_hex(4)))
    try:
        partial.write_text(text, encoding="utf-8")
        os.replace(partial, path)
    finally:
        partial.unlink(missing_ok=True)


LOCK_WAIT = 10.0  # seconds: nobody holds a record of the team longer than a moment
_locks = threading.local()


@contextlib.contextmanager
def locked(path, wait=LOCK_WAIT):
    """Hold a lock file against every other process and thread, so that what is read, changed and written back in between
    loses nobody's change. The same thread may take it again inside. `Busy` where another holds it longer than `wait`."""
    key, depths = os.path.realpath(str(path)), _locks.__dict__.setdefault("depths", {})
    if depths.get(key):
        depths[key] += 1
        try:
            yield
        finally:
            depths[key] -= 1
        return
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as handle:
        end = time.monotonic() + wait
        while True:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= end:
                    raise Busy("%s is locked by another process for more than %d seconds. Nothing was changed; try again"
                               % (Path(path).name, wait)) from None
                time.sleep(0.02)
        depths[key] = 1
        try:
            yield
        finally:
            depths[key] = 0
            fcntl.flock(handle, fcntl.LOCK_UN)


def read_text(path):
    """A file's text, or `Unreadable` where it is not text in UTF-8: a project may hold any kind of file."""
    try:
        return Path(path).read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise Unreadable("%s is not text in UTF-8, so it cannot be judged" % path) from None


# ---------------------------------------------------------------------------
# git


def git(folder, *args, check=True):
    """Run git in a folder and return what it prints, without the last line break.

    A name of a file that is not plain ASCII is printed as it is, and not in quotes and numbers.
    """
    done = subprocess.run(["git", "-C", str(folder), "-c", "core.quotePath=false"] + list(args),
                          capture_output=True, encoding="utf-8", errors="surrogateescape")
    if check and done.returncode != 0:
        raise TeamError("git " + " ".join(args) + ": " + done.stderr.strip())
    return done.stdout.rstrip("\n")


def git_ok(folder, *args):
    """Whether a git command succeeds."""
    return subprocess.run(["git", "-C", str(folder)] + list(args), capture_output=True).returncode == 0


def worktree_root(folder):
    """The top folder of the worktree that holds this folder, or None outside a repository."""
    done = subprocess.run(["git", "-C", str(folder), "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    return Path(done.stdout.strip()) if done.returncode == 0 and done.stdout.strip() else None


def common_dir(folder):
    """The git folder that all worktrees of the repository share."""
    path = Path(git(folder, "rev-parse", "--git-common-dir"))
    return path if path.is_absolute() else (Path(folder) / path).resolve()


def same_repository(one, other):
    """Whether two folders lie in worktrees of one repository."""
    try:
        return common_dir(one).resolve() == common_dir(other).resolve()
    except TeamError:
        return False  # one of them is in none


def is_main_folder(folder):
    """Whether a folder lies in the repository's main folder, and not in one of its linked worktrees."""
    done = subprocess.run(["git", "-C", str(folder), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True)
    if done.returncode != 0:
        return False
    return Path(done.stdout.strip()).resolve() == common_dir(folder).resolve()


def main_folder(folder):
    """The main folder of the repository that holds this folder."""
    return common_dir(folder).parent


def team_differences(root):
    """What the project's main folder holds differently from this worktree, of what the team put there: the lock,
    the team's files, and the team's entries in the settings. An empty list where the two agree.

    A session whose worktree the app makes takes its settings, its skills and its hooks from the main folder
    (docs/protection.md, Section 7; docs/dependencies.md, entry 56).
    """
    root = Path(root).resolve()
    main = main_folder(root).resolve()
    if main == root:
        return []
    if any(bridged(place) for place in (root, main)):
        # The plugin holds the sessions, and takes nothing from either folder. One that still loads the team is on the other side.
        return [LOCK_FILE] if any(loads_the_team(place) for place in (root, main)) else []
    locked = [(place / LOCK_FILE).is_file() for place in (root, main)]
    if not all(locked):
        return [LOCK_FILE] if any(locked) else []

    def content(path):
        return path.read_bytes() if path.is_file() else None

    here = lock_of(root)
    names = sorted(name for name in (set(here.get("files", {})) | set(lock_of(main).get("files", {})))
                   if name.startswith(".claude/"))
    found = [name for name in names if content(root / name) != content(main / name)]
    # What the project itself adds to its settings does not count: only the team's entries, which the lock records.
    entries = here.get("settings_entries") or {}
    if holds_entries(root, entries) and not holds_entries(main, entries):
        found.append(SETTINGS_FILES[0])
    return found


def holds_entries(place, entries):
    """Whether the settings in a folder hold the team's entries that a lock records."""
    try:
        settings = json.loads((Path(place) / SETTINGS_FILES[0]).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if not isinstance(settings, dict):
        return False
    hooks, permissions = [value if isinstance(value, dict) else {}
                          for value in (settings.get("hooks"), settings.get("permissions"))]
    return (all(entry["entry"] in (hooks.get(entry["event"]) or []) for entry in entries.get("hooks", []))
            and all(rule in (permissions.get("deny") or []) for rule in entries.get("deny", []))
            and all(settings.get(key) == value for key, value in entries.get("settings", {}).items()))


def team_version(place):
    """The team version that a folder's lock names. Where the project does not hold the team, the version of the plugin that
    this code belongs to, behind a bridge as well. "none" where a lock is missing or cannot be read beside the team's files."""
    if as_plugin() or bridged(place) and not loads_the_team(place):
        return loaded_version()
    try:
        return str(json.loads((Path(place) / LOCK_FILE).read_text(encoding="utf-8"))["team_version"])
    except FileNotFoundError:
        return loaded_version() if tracked_installation(place) is None else "none"
    except (OSError, ValueError, KeyError, TypeError):
        return "none"


def unlike_the_main_folder(root):
    """Why no role works in this worktree while the main folder differs from it, or None where the two agree."""
    found = team_differences(root)
    if not found:
        return None
    return ("the project's main folder and this worktree hold the team differently: team %s there, team %s here; %s. "
            "A session whose worktree the app makes takes its settings, skills and hooks from the main folder, so it "
            "may run with older rules. The author brings the main folder up to date with the "
            "default branch (`git pull --ff-only` there); this worktree merges the default branch if it is the one "
            "behind. Then the app is restarted, or a fresh session is started, so that the settings are read again"
            % (team_version(main_folder(root)), team_version(root),
               ", ".join(found[:3]) + (" and %d more" % (len(found) - 3) if len(found) > 3 else "")))


def unfinished(folder):
    """What git has begun in this worktree and not finished: "merge", "cherry-pick", "revert" or "rebase"; or None."""
    done = subprocess.run(["git", "-C", str(folder), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True)
    if done.returncode != 0:
        return None
    place = Path(done.stdout.strip())
    for name, what in (("MERGE_HEAD", "merge"), ("CHERRY_PICK_HEAD", "cherry-pick"), ("REVERT_HEAD", "revert"),
                       ("rebase-merge", "rebase"), ("rebase-apply", "rebase"), ("sequencer", "cherry-pick")):
        if (place / name).exists():
            return what
    return None


def show(folder, ref, path):
    """The content of a file at a commit or branch, or None if it is not there."""
    done = subprocess.run(["git", "-C", str(folder), "show", ref + ":" + path], capture_output=True,
                          encoding="utf-8", errors="surrogateescape")
    return done.stdout if done.returncode == 0 else None


def list_files(folder, ref, path):
    """The files under a path at a commit or branch."""
    done = subprocess.run(["git", "-C", str(folder), "ls-tree", "-r", "-z", "--name-only", ref, "--", path],
                          capture_output=True, encoding="utf-8", errors="surrogateescape")
    return done.stdout.split("\0")[:-1] if done.returncode == 0 else []


def existing_folder(path):
    """The nearest folder that exists at or above a path."""
    path = Path(path)
    while not path.is_dir():
        if path.parent == path:
            break
        path = path.parent
    return path


# ---------------------------------------------------------------------------
# the project map


class ProjectMap:
    """`team/project.json`: where each record lives, and who may write where."""

    def __init__(self, data, root):
        self.data = data
        self.root = Path(root)

    @classmethod
    def load(cls, root):
        path = Path(root) / MAP_FILE
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise TeamError("no project map at " + str(path))
        except ValueError as error:
            raise TeamError("the project map is not valid JSON: " + str(error))
        if not isinstance(data, dict):
            raise TeamError("the project map is not a list of fields")
        return cls(data, root)

    @classmethod
    def at(cls, folder, ref):
        """The map as a branch or commit has it."""
        text = show(folder, ref, MAP_FILE)
        if text is None:
            raise TeamError("no project map at " + ref)
        return cls(json.loads(text), folder)

    def path(self, key):
        try:
            return self.data["paths"][key].rstrip("/")
        except KeyError:
            raise TeamError("the project map names no path for " + repr(key))

    def writes(self, role):
        return list(self.data.get("writes", {}).get(role, []))

    @property
    def sealed(self):
        return list(self.data.get("sealed", []))

    @property
    def guarded(self):
        return list(self.data.get("guarded", []))

    @property
    def reserved(self):
        return {name: list(patterns) for name, patterns in self.data.get("reserved", {}).items()}

    @property
    def default_branch(self):
        return self.data.get("default_branch", "main")

    @property
    def remote(self):
        return self.data.get("remote", "origin")

    @property
    def learning(self):
        return self.data.get("learning", "on") == "on"

    @property
    def request_filing(self):
        return self.data.get("request_filing", "auto")

    def commands(self, kind):
        return list(self.data.get("commands", {}).get(kind, []))

    @property
    def compute(self):
        raw = self.data.get("compute")
        data = raw if isinstance(raw, dict) else {}
        host = str(data.get("host") or "").strip()
        scratch = str(data.get("scratch") or "").strip()
        heavy = [str(item).strip() for item in (data.get("heavy") or []) if str(item).strip()] if isinstance(data.get("heavy"), list) else []
        host_tests = [str(item).strip() for item in (data.get("host_tests") or []) if str(item).strip()] if isinstance(data.get("host_tests"), list) else []
        return {
            "host": "" if host == "TODO" else host,
            "scratch": "" if scratch == "TODO" else scratch,
            "heavy": [item for item in heavy if item != "TODO"],
            "host_tests": [item for item in host_tests if item != "TODO"],
        }

    @property
    def compute_host(self):
        return self.compute["host"]

    @property
    def ci_configured(self):
        ci = str(self.data.get("ci_tests") or "").strip()
        return bool(ci and ci != "TODO")

    @property
    def config_tests(self):
        cmd = str(self.data.get("config_tests") or "").strip()
        return "" if cmd == "TODO" else cmd

    @property
    def delivery(self):
        data = self.data.get("delivery")
        return data if isinstance(data, dict) else {}

    @property
    def delivery_checks(self):
        """GitHub's checks that a delivery of the team waits for. The first is the project's tests. A map that names none
        with `[]` asks for none; one that does not say, or says it in no form that can be read, gets the team's three."""
        names = self.delivery.get("checks")
        if not isinstance(names, list):
            return list(DELIVERY_CHECKS)
        named = [name for name in names if isinstance(name, str) and name.strip()]
        return named if named or not names else list(DELIVERY_CHECKS)

    @property
    def record_format(self):
        return self.data.get("record_format", 1)

    @property
    def delivery_since(self):
        """The commit after which every merged task is expected to have been delivered; "" where the map names none."""
        return str(self.delivery.get("since") or "").strip()

    def default_ref(self):
        """The default branch as the remote has it, or the local one where no remote copy exists."""
        remote = self.remote + "/" + self.default_branch
        if git_ok(self.root, "rev-parse", "--verify", "--quiet", "refs/remotes/" + remote):
            return remote
        return self.default_branch

    def reserved_classes(self, path):
        """The classes R1 to R6 whose patterns this path matches. The delegations file is in none, whatever the map
        lists: its pull requests are judged by what they change in it (`delegation_edits`). In machine mode GitHub
        itself holds the reserved paths and cannot read that, so there the file stays as the map has it."""
        if path == self.data.get("paths", {}).get("delegations") and self.data.get("github_identity") != "machine":
            return []
        return [name for name, patterns in sorted(self.reserved.items()) if matches_any(path, patterns)]

    def to_fill(self):
        """The fields that still say TODO."""
        found = []

        def walk(value, where):
            if value == "TODO":
                found.append(where)
            elif isinstance(value, dict):
                for key, inner in value.items():
                    walk(inner, where + "." + key if where else key)
            elif isinstance(value, list):
                for inner in value:
                    walk(inner, where)

        walk(self.data, "")
        return found


def record_format(root):
    """The form of the records that a project's map names. Raises where the map cannot be read."""
    return ProjectMap.load(root).record_format


def project_root(path):
    """The top folder of the project that holds a path: the nearest folder above it with a project map."""
    here = existing_folder(Path(path).resolve())
    for folder in [here] + list(here.parents):
        if (folder / MAP_FILE).is_file():
            return folder
    return None


def places(path):
    """Where a path lies: each project that holds it, with the name the path has there.

    A path may run through a symbolic link. Then it has two names: the one that was
    written, and the one of the file it leads to. They may lie in one project or in
    two, such as a worktree and the main folder that its data is linked from. A guard
    judges every one of them, and refuses the path if any of them is refused.

    Returns (top folder, name relative to it) pairs, the name as written first; none
    when the path lies in no project of the team.
    """
    found, seen = [], set()
    for form in (os.path.abspath(str(path)), os.path.realpath(str(path))):
        here = existing_folder(Path(form))
        root = next((folder for folder in [here] + list(here.parents) if (folder / MAP_FILE).is_file()), None)
        if root is None:
            continue
        name = Path(form).relative_to(root).as_posix()
        key = (os.path.realpath(str(root)), name)
        if key not in seen:
            seen.add(key)
            found.append((root, name))
    return found


def relative(path, root):
    """A path as the project writes it: relative to the root, with forward slashes. None if outside."""
    try:
        return Path(os.path.abspath(path)).relative_to(Path(os.path.abspath(root))).as_posix()
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# path patterns


def _pattern_regex(pattern):
    pattern = pattern.strip("/")
    out = []
    i = 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    return re.compile("".join(out))


def matches(path, pattern):
    """Whether a path matches a pattern of the project map.

    `*` stands for any text inside one folder name, `**` for any number of folders.
    A pattern without a wildcard matches that file, and everything under that folder.
    """
    path = path.strip("/")
    regex = _pattern_regex(pattern)
    if regex.fullmatch(path):
        return True
    if not any(char in pattern for char in "*?"):
        return path.startswith(pattern.strip("/") + "/")
    return False


def matches_any(path, patterns):
    return any(matches(path, pattern) for pattern in patterns)


def literal_prefix(pattern):
    """The part of a pattern before its first wildcard: the folder or file it starts at."""
    cut = len(pattern)
    for char in "*?":
        if char in pattern:
            cut = min(cut, pattern.index(char))
    return pattern[:cut].rstrip("/")


def checksum(path):
    """The checksum of a file, in the form the deployment lock keeps it."""
    import hashlib
    return "sha256:" + hashlib.sha256(Path(path).read_bytes()).hexdigest()


def is_stage_note(pmap, path):
    """Whether a path is the note of a stage: `<results>/<stage>/NOTE.md`."""
    try:
        results = pmap.path("results")
    except TeamError:
        return False
    return path.startswith(results + "/") and path.endswith("/NOTE.md") and path.count("/") == results.count("/") + 2


def is_the_plan(pmap, path):
    """Whether a path is the plan the map names, a translation of it beside it (`<plan>_<language>.md`), or another
    document of class R2, which follows a change of the plan in the same step.

    The Coordinator applies a change of the plan: the author's decision, or its own in autopilot. The
    plan stays reserved (skills/team-protocol/reference/plan-change.md, Section 4).
    """
    if "R2" in pmap.reserved_classes(path):
        return True
    plan = pmap.path("plan")
    if not plan:
        return False
    return path == plan or (plan.endswith(".md") and bool(re.fullmatch(re.escape(plan[:-3]) + r"_[A-Za-z-]+\.md", path)))


def new_in_archive(pmap, path, root):
    """Whether a path is a new copy in the archive: a superseded file is copied there, and never changed after."""
    archive = pmap.path("archive")
    return bool(archive) and path.startswith(archive.rstrip("/") + "/") and not os.path.exists(os.path.join(str(root), path))


def is_deployed(path):
    """Whether a path is one of the team's deployed files."""
    return any(path == prefix or path.startswith(prefix) for prefix in DEPLOYED)


# ---------------------------------------------------------------------------
# records: the header and the labelled lines of a body

_INT_FIELDS = ("round", "stage")


def _header_value(key, text):
    text = text.strip()
    if text.startswith("[") and text.endswith("]"):
        inner = text[1:-1].strip()
        return [part.strip() for part in inner.split(",")] if inner else []
    if text in ("true", "false"):
        return text == "true"
    if key in _INT_FIELDS and text.isdigit():
        return int(text)
    return text


def split_record(text):
    """The header of a record as a mapping, and its body. A file without a header has an empty one."""
    if not text.startswith("---\n"):
        return {}, text
    end = text.find("\n---", 4)
    if end == -1:
        raise TeamError("the header is not closed")
    header = {}
    for line in text[4:end].split("\n"):
        if not line.strip():
            continue
        if ":" not in line:
            raise TeamError("a line of the header has no colon: " + line)
        key, value = line.split(":", 1)
        header[key.strip()] = _header_value(key.strip(), value)
    rest = text[end + 4:]
    return header, rest[1:] if rest.startswith("\n") else rest


_LABEL = re.compile(r"^([A-Z][A-Za-z' ]*?(?: \d+)?):(.*)$")


def labelled(body):
    """The labelled parts of a body: each label with its text, continuation lines included."""
    parts = {}
    label = None
    for line in body.split("\n"):
        match = _LABEL.match(line)
        if match:
            label = match.group(1)
            parts[label] = match.group(2).strip()
        elif label is not None and (line.startswith(" ") or not line.strip()):
            parts[label] = (parts[label] + "\n" + line.strip()).strip("\n") if line.strip() else parts[label]
        else:
            label = None
    return parts


def first_line(body):
    for line in body.split("\n"):
        if line.strip():
            return line.strip()
    return ""


_FINDING_ID = re.compile(r"^\s*(F\d+)\s*$")
_FINDING_INLINE = re.compile(r"^\s*(F\d+)\s*(?:[·•—–:-]|\s-\s)\s*(blocks|to fix|note|question)\s*$", re.I)
_FINDING_ANY = re.compile(r"^\s*(F\d+)\b(.*)$")
_FINDING_FIELD = re.compile(r"^\s*(Statement|Evidence|Affects|Weight):\s*(.*)$")


def findings(body):
    """The findings of an inner check or a review, each with its fields.

    Reads both canonical standalone `F<n>` lines and historical inline `F<n> · <weight>` lines
    (marked `inline_header: True` so active-task checks can refuse the non-standard form while
    historical merged records still have every finding checked for an answer).
    """
    found = []
    current = None
    field = None
    for line in body.split("\n"):
        start = _FINDING_ID.match(line)
        if start:
            current = {"id": start.group(1)}
            found.append(current)
            field = None
            continue
        inline = _FINDING_INLINE.match(line)
        if inline:
            current = {"id": inline.group(1), "weight": inline.group(2).lower(), "inline_header": True}
            found.append(current)
            field = None
            continue
        if current is None:
            continue
        match = _FINDING_FIELD.match(line)
        if match:
            field = match.group(1).lower()
            current[field] = match.group(2).strip()
        elif field and line.startswith(" ") and line.strip():
            current[field] += " " + line.strip()
        elif line.strip():
            current = None
    return found


def bad_finding_lines(body):
    """Lines inside a `Findings:` block that start with `F<n>` but are not standalone `F<n>`."""
    bad, inside = [], False
    for line in body.split("\n"):
        label = _LABEL.match(line)
        if label:
            inside = label.group(1) == "Findings"
            continue
        if not inside:
            continue
        match = _FINDING_ANY.match(line)
        if match and match.group(2).strip():
            bad.append(line.strip())
    return bad


_ANSWER = re.compile(r"^\s*(?:(review-\d+)\s+)?(F\d+)\s+(.*)$")
_ANSWER_NEXT = re.compile(r"^\s*(?:review-\d+\s+)?F\d+\s+")


def _answer_clauses(text):
    for raw in text.split("\n"):
        depth = 0
        start = 0
        for idx, ch in enumerate(raw):
            if ch == "(":
                depth += 1
            elif ch == ")" and depth > 0:
                depth -= 1
            elif ch == ";" and depth == 0 and _ANSWER_NEXT.match(raw[idx + 1:]):
                yield raw[start:idx]
                start = idx + 1
        yield raw[start:]


def answers(text):
    """Lines such as `F1 fixed in 4f2c9e1` or `review-1 F2 withdrawn: brief.md` (including `; `-joined clauses).

    Returns (source, finding, what was said), with the source None where the line names none.
    """
    found = []
    for line in _answer_clauses(text):
        match = _ANSWER.match(line)
        if match:
            found.append((match.group(1), match.group(2), match.group(3).strip()))
    return found


# ---------------------------------------------------------------------------
# tasks


def task_stage(task_id):
    match = TASK_ID.fullmatch(task_id)
    return int(match.group(1)) if match else None


def task_of_branch(branch):
    """The task id that a branch name stands for: `s1/t3-loaders` is S1-T3. None for any other branch."""
    match = re.fullmatch(r"s(\d+)/([tv])(\d+)-[A-Za-z0-9._-]+?(-w\d+)?", branch)
    if not match:
        return None
    return "S" + match.group(1) + "-" + match.group(2).upper() + match.group(3)


class Task:
    """The folder of one task, read from the files of a worktree or from a branch."""

    def __init__(self, task_id, files, read):
        self.id = task_id
        self.files = sorted(files)
        self._read = read

    @classmethod
    def in_worktree(cls, root, pmap, task_id):
        folder = Path(root) / pmap.path("tasks") / task_id
        files = [path.name for path in folder.iterdir() if path.is_file()] if folder.is_dir() else []
        return cls(task_id, files, lambda name: read_text(folder / name))

    @classmethod
    def at(cls, root, pmap, task_id, ref):
        folder = pmap.path("tasks") + "/" + task_id
        files = [name.rsplit("/", 1)[1] for name in list_files(root, ref, folder + "/")]
        return cls(task_id, files, lambda name: show(root, ref, folder + "/" + name) or "")

    def exists(self):
        return bool(self.files)

    def text(self, name):
        return self._read(name)

    def record(self, name):
        return split_record(self._read(name))

    def briefs(self):
        names = [name for name in self.files if re.fullmatch(r"brief(-\d+)?\.md", name)]
        return sorted(names, key=lambda name: int(re.search(r"\d+", name).group()) if "-" in name else 1)

    def brief(self):
        """The header of the brief in force: the newest one."""
        names = self.briefs()
        return self.record(names[-1])[0] if names else {}

    def effective_brief_for_inputs(self):
        """The `(filename, inputs)` of the newest brief whose header explicitly names `inputs`, or `(newest, [])`."""
        names = self.briefs()
        if not names:
            return None, []
        for name in reversed(names):
            header, _ = self.record(name)
            if "inputs" in header and isinstance(header["inputs"], list):
                return name, list(header["inputs"])
        return names[-1], []

    def effective_inputs(self):
        """The list of `inputs` in force for this task: taken from the newest brief that names `inputs`."""
        return self.effective_brief_for_inputs()[1]

    def follow_inputs(self, pmap):
        """(the paths, the other tasks, what is named and cannot be followed) of the `inputs` in force."""
        folder = pmap.path("tasks").rstrip("/") + "/"
        paths, tasks, others = [], set(), []
        for entry in (str(entry).strip() for entry in self.effective_inputs()):
            of_a_task = re.fullmatch(r"(S\d+-[TV]\d+)(?: (\S+))?", entry)
            plain = (entry[2:] if entry.startswith("./") else entry).rstrip("/")
            if of_a_task:
                tasks.add(of_a_task.group(1))
                paths.append(folder + of_a_task.group(1) + ("/" + of_a_task.group(2) if of_a_task.group(2) else ""))
            elif not entry or " " in entry or entry.startswith(("/", "~")):
                others += [entry] if entry and not re.fullmatch(r"commit [0-9a-f]+", entry) else []
            else:
                paths.append(plain)
                if plain.startswith(folder):
                    tasks.add(plain[len(folder):].split("/", 1)[0])
        return paths, sorted(tasks - {self.id}), others

    def rounds(self, kind):
        """The rounds for which a record of this kind exists: inner, report or review."""
        found = []
        for name in self.files:
            match = re.fullmatch(kind + r"-(\d+)\.md", name)
            if match:
                found.append(int(match.group(1)))
        return sorted(found)

    def last_round(self):
        every = self.rounds("inner") + self.rounds("report") + self.rounds("review")
        return max(every) if every else 0

    def verdict(self, round_number):
        header, body = self.record("review-" + str(round_number) + ".md")
        return header.get("verdict") or first_line(body).split(" · ")[-1]

    def state(self):
        """The state that the folder shows: in progress, handed over, changes requested, passed or blocked."""
        if "dropped.md" in self.files:
            return "dropped"
        reviews, reports = self.rounds("review"), self.rounds("report")
        if reviews and (not reports or reviews[-1] >= reports[-1]):
            verdict = self.verdict(reviews[-1])
            return {"pass": "passed", "blocked": "blocked"}.get(verdict, "changes requested")
        if reports:
            return "handed over"
        return "in progress"

    def holder(self):
        """Who may push to the task's branch: the owner's role, `reviewer`, or None after a pass."""
        state = self.state()
        if state == "passed" or state == "dropped":
            return None
        if state == "handed over":
            return "reviewer"
        return self.brief().get("owner")


# ---------------------------------------------------------------------------
# runs: the commit that is pinned for a launch (docs/task-workflow.md, Section 10)


def merge_commit(root, pmap, task_id):
    """The commit with which a task was merged into the default branch, or None.

    A task is merged by squash, in one commit whose title begins with the task id.
    """
    log = git(root, "log", pmap.default_ref(), "--format=%H%x09%s", check=False)
    for line in log.split("\n"):
        commit, _, title = line.partition("\t")
        if title.startswith(task_id + ":") or title.startswith(task_id + " "):
            return commit
    return None


def passed_commit(root, pmap, task_id, ref):
    """The commit that the task's passing review names, read at a commit or branch. None without a pass."""
    task = Task.at(root, pmap, task_id, ref)
    for round_number in reversed(task.rounds("review")):
        header, _ = task.record("review-" + str(round_number) + ".md")
        if header.get("verdict") == "pass":
            return str(header.get("commit") or "") or None
    return None


def beside_the_run(pmap):
    """The paths that are records and rules, not code or configuration: a change there does not change a run."""
    keys = ("plan", "decision_log", "experiment_log", "board", "tasks", "changes", "delegations", "math",
            "references", "runs", "results", "lessons", "requests", "archive")
    paths = [pmap.data["paths"][key].rstrip("/") for key in keys if key in pmap.data.get("paths", {})]
    return paths + [".claude", ".github", "team", "CLAUDE.md", ".scratch"]


def changes_a_run(path, pmap):
    """Whether a changed file is code or configuration, so that a run would differ."""
    return not any(path == beside or path.startswith(beside + "/") for beside in beside_the_run(pmap))


def launch_commit(worktree, pmap, task_id, touches_held_out=False):
    """The clean committed HEAD of a runs task branch ready to launch, verified against the default branch.

    Raises TeamError with the reason when nothing may be launched.
    """
    worktree = Path(worktree).resolve()
    if is_main_folder(worktree):
        raise TeamError("never from the main folder: launch from the Experimenter's task worktree")
    branch = git(worktree, "symbolic-ref", "--quiet", "--short", "HEAD", check=False)
    if not branch or task_of_branch(branch) != task_id:
        raise TeamError("this worktree is on %s, not on the task branch of %s" % (branch or "a detached HEAD", task_id))
    this = Task.in_worktree(worktree, pmap, task_id)
    if not this.exists() or this.brief().get("kind") != "runs":
        raise TeamError("%s has no `runs` brief in this worktree" % task_id)
    default = pmap.default_ref()
    if not git_ok(worktree, "merge-base", "--is-ancestor", default, "HEAD"):
        raise TeamError("this branch is behind %s: merge %s in before launching so the run executes merged code"
                        % (default, default))
    clean_may = [p for p in (this.brief().get("may_write") or []) if not may_write_task_folder_problems(pmap, [p])]
    allowed = clean_may + pmap.writes("experimenter")
    outside = [name for name in git(worktree, "diff", "--name-only", default, "HEAD").split("\n")
               if name and changes_a_run(name, pmap)
               and not matches_any(name, allowed)
               and not is_task_record_path(pmap, task_id, name)]
    if outside:
        raise TeamError("unmerged code changes against %s: %s" % (default, ", ".join(outside[:8])))
    dirty = [line[3:].split(" -> ")[-1].strip('"')
             for line in git(worktree, "status", "--porcelain").split("\n") if line]
    dirty_run = [name for name in dirty if changes_a_run(name, pmap)]
    if dirty_run:
        raise TeamError("this worktree holds uncommitted changes to code or configurations: %s. Commit them first so "
                        "HEAD is the exact snapshot that runs" % ", ".join(dirty_run[:8]))
    if touches_held_out:
        unmerged = [name for name in git(worktree, "diff", "--name-only", default, "HEAD").split("\n")
                    if name and changes_a_run(name, pmap)]
        if unmerged:
            raise TeamError("this launch touches held-out paths, and the branch holds unmerged code or configuration "
                            "changes against %s: %s. Merge reviewed configurations to %s first"
                            % (default, ", ".join(unmerged[:8]), default))
    return git(worktree, "rev-parse", "HEAD")


def pin(root, pmap, task_id):
    """The commit a run of this task is launched at, after it is confirmed against the Reviewer's pass.

    Raises TeamError with the reason when nothing may be launched.
    """
    merged = merge_commit(root, pmap, task_id)
    if merged is None:
        raise TeamError("the task %s is not merged into %s: nothing is launched before the pre-launch task is merged"
                        % (task_id, pmap.default_ref()))
    passed = passed_commit(root, pmap, task_id, merged)
    if passed is None:
        raise TeamError("the task %s has no review with the verdict \"pass\" at its merge commit" % task_id)
    if not git_ok(root, "cat-file", "-e", passed + "^{commit}"):
        raise TeamError("the commit %s that the Reviewer passed is not in this repository: fetch the task's "
                        "pull request, then run this again" % passed)
    changed = [name for name in git(root, "diff", "--name-only", passed, merged).split("\n")
               if name and changes_a_run(name, pmap)]
    if changed:
        raise TeamError(
            "the code or the configurations changed between the commit the Reviewer passed (%s) and the merge "
            "commit (%s): %s. Nothing is launched: the Coordinator sends the task back for a new pilot"
            % (passed[:12], merged[:12], ", ".join(changed[:8])))
    return merged


# ---------------------------------------------------------------------------
# the board, the logs, the delegations


def table_rows(text):
    """The rows of every Markdown table in a text, as lists of cells, separator rows left out."""
    rows = []
    for line in text.split("\n"):
        if line.startswith("|"):
            cells = [cell.strip() for cell in re.split(r"(?<!\\)\|", line)[1:-1]]
            if not all(set(cell) <= set("-: ") for cell in cells):
                rows.append(cells)
    return rows


def board_tasks(text):
    """The tasks of a board: id mapped to its row, as a mapping from column name to cell."""
    rows = table_rows(text.split(AUTHOR_LIST, 1)[0])
    if not rows:
        return {}
    columns = rows[0]
    tasks = {}
    for row in rows[1:]:
        cells = dict(zip(columns, row))
        match = TASK_ID.search(cells.get("Task", ""))
        if match:
            tasks[match.group(0)] = cells
    return tasks


AUTHOR_LIST = "## For the author"


def author_list(text):
    """The rows of the board's list for the author, as mappings from column name to cell; None where it has no list."""
    if AUTHOR_LIST not in text:
        return None
    rows = table_rows(text.split(AUTHOR_LIST, 1)[1].split("\n## ", 1)[0])
    return [dict(zip(rows[0], row)) for row in rows[1:]] if rows else []


def task_with_its_brief(root, tree, pmap, task_id):
    """A task as a worktree holds it, or, where its brief is not there, as the task's branch has it: the remote's before
    this computer's. A task whose brief nobody has written yet has no files."""
    here = Task.in_worktree(tree, pmap, task_id)
    if here.briefs():
        return here
    listed = git(root, "for-each-ref", "--format=%(refname)", "refs/remotes/" + pmap.remote, "refs/heads", check=False)
    for start in ("refs/remotes/%s/" % pmap.remote, "refs/heads/"):
        for ref in listed.split("\n"):
            name = ref[len(start):] if ref.startswith(start) else ""
            if task_of_branch(name) == task_id and not re.search(r"-w\d+$", name):
                there = Task.at(root, pmap, task_id, ref)
                if there.briefs():
                    return there
    return here


def task_on_board(root, pmap, task_id):
    """Whether a task is on the board: in the worktree, on the default branch, or on the branch `records`."""
    board = pmap.path("board")
    texts = []
    here = Path(root) / board
    if here.is_file():
        texts.append(read_text(here))
    for ref in (pmap.default_ref(), pmap.remote + "/records", "records"):
        text = show(root, ref, board)
        if text is not None:
            texts.append(text)
    return any(task_id in board_tasks(text) for text in texts)


_ENTRY = re.compile(r"^### (D-\d+) · (\S+) · (.*) · class ([123]) · (.+)$")


def log_entries(text):
    """The entries of a decision log in the default form, in order."""
    entries = []
    current = None
    in_fence = False
    for line in text.split("\n"):
        if line.startswith("```"):
            in_fence = not in_fence
            current = None
            continue
        if in_fence:
            continue
        match = _ENTRY.match(line)
        if match:
            current = {"id": match.group(1), "date": match.group(2), "about": match.group(3),
                       "class": int(match.group(4)), "status": match.group(5), "text": ""}
            entries.append(current)
        elif line.startswith("#"):
            current = None
        elif current is not None:
            current["text"] += line + "\n"
    for entry in entries:
        entry.update({"fields": labelled(entry["text"])})
    return entries


_DELEGATION = re.compile(r"^## (G-\d+) · (.*)$")


def delegations(text):
    """The entries of a delegations file: number mapped to title, fields and the lines of the entry."""
    found = {}
    current = None
    in_fence = False
    for line in text.split("\n"):
        if line.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        match = _DELEGATION.match(line)
        if match:
            current = {"title": match.group(2), "lines": []}
            found[match.group(1)] = current
        elif line.startswith("#"):
            current = None
        elif current is not None and line.strip():
            current["lines"].append(line.rstrip())
    for entry in found.values():
        entry["fields"] = labelled("\n".join(entry["lines"]))
    return found


def _outside_the_entries(text):
    """A delegations file without its entries and without empty lines."""
    kept, inside, in_fence = [], False, False
    for line in text.split("\n"):
        if line.startswith("```"):
            in_fence = not in_fence
        elif not in_fence and _DELEGATION.match(line):
            inside = True
        elif not in_fence and line.startswith("#"):
            inside = False
        if not inside and line.strip():
            kept.append(line.rstrip())
    return kept


def delegation_text(number, entry):
    """An entry without its status: what the author approves, and what stays as it is afterwards."""
    return "\n".join(["## %s · %s" % (number, entry["title"])]
                     + [line for line in entry["lines"] if not line.startswith("Status:")])


def delegation_edits(before, after, approved):
    """What a change of the delegations file does that is the author's to do, one line for each; none where it only
    proposes, withdraws, or puts in force what the author approved.

    `approved` says whether the author approved a text (`delegation_text`)."""
    found = []
    if _outside_the_entries(before) != _outside_the_entries(after) and before.strip():
        found.append("the text around the entries")
    old, new = delegations(before), delegations(after)
    for number in old:
        if number not in new and not old[number]["fields"].get("Status", "").startswith("proposed"):
            found.append("%s, which was approved, is gone" % number)
    for number, entry in new.items():
        status = entry["fields"].get("Status", "")
        was = old.get(number, {}).get("fields", {}).get("Status", "")
        if was and not was.startswith("proposed") and \
                delegation_text(number, old[number]) != delegation_text(number, entry):
            found.append("%s, which was approved, is changed in more than its status" % number)
        elif status.startswith("in force"):
            if not was.startswith("in force") and (
                    was.startswith("withdrawn") or not approved(delegation_text(number, entry))):
                found.append("%s is put in force" % number)
        elif not status.startswith(("proposed", "withdrawn on ")):
            found.append("%s has the status \"%s\"" % (number, status))
        elif status.startswith("proposed") and was and not was.startswith("proposed"):
            found.append("%s goes back to proposed" % number)
    return found


# ---------------------------------------------------------------------------
# lessons

_LESSON = re.compile(r"^### (L-([a-z]+)-(\d+)) · (\S+) · stage (\d+) · from (.+)$")
LESSON_FIELDS = ("When", "Do", "Why", "Evidence", "Verified", "Scope", "Status", "Applied")
LESSON_STATUSES = ("standing", "provisional", "active", "promoted", "retired", "rejected")
LEARNED_IN_EFFECT = ("provisional", "active")
IN_EFFECT = ("standing", "provisional", "active")


def lessons(text):
    """The entries of a lessons file, each with its fields and the lines it was written in."""
    found = []
    current = None
    in_fence = False
    for line in text.split("\n"):
        if line.startswith("```"):
            in_fence = not in_fence
        match = None if in_fence else _LESSON.match(line)
        if match:
            current = {"id": match.group(1), "role": match.group(2), "date": match.group(4),
                       "stage": int(match.group(5)), "from": match.group(6), "lines": [line]}
            found.append(current)
        elif line.startswith("#") and not in_fence:
            current = None
        elif current is not None:
            current["lines"].append(line.rstrip())
    for entry in found:
        while entry["lines"] and not entry["lines"][-1].strip():
            entry["lines"].pop()
        entry["fields"] = labelled("\n".join(entry["lines"][1:]))
        # "active 2026-12-20" and "active, 2026-12-20" are the same status
        words = entry["fields"].get("Status", "").split()
        entry["status"] = words[0].rstrip(",;:.") if words else ""
    return found


def standing_lesson_edits(before, after):
    """What a change of a lessons file does to author-owned `standing` entries; empty when none are touched."""
    old = {entry["id"]: entry for entry in lessons(before)}
    new = {entry["id"]: entry for entry in lessons(after)}
    found = []
    for lesson_id, entry in old.items():
        if entry["status"] != "standing":
            continue
        if lesson_id not in new:
            found.append("%s (standing) is removed" % lesson_id)
        elif new[lesson_id]["status"] != "standing":
            found.append("%s leaves `standing` (%s)" % (lesson_id, new[lesson_id]["status"]))
        else:
            old_fixed = [line for line in entry["lines"] if not line.startswith("Applied:")]
            new_fixed = [line for line in new[lesson_id]["lines"] if not line.startswith("Applied:")]
            if old_fixed != new_fixed:
                found.append("%s (standing) is changed" % lesson_id)
    for lesson_id, entry in new.items():
        if entry["status"] == "standing" and old.get(lesson_id, {}).get("status") != "standing":
            found.append("%s is set to `standing`" % lesson_id)
    return found


def lessons_in_effect(root, pmap, role):
    """The text a role reads: its lessons in effect and those for every role, from the default branch.

    Author-owned `standing` entries are read even when `learning` is `off`; learned entries (`provisional`
    and `active`) are omitted when `learning` is `off`. Empty when no entry applies.
    """
    if role not in ROLES:
        return ""
    allowed = IN_EFFECT if pmap.learning else ("standing",)
    ref = pmap.default_ref()
    standing_blocks, learned_blocks = [], []
    for name in (role + ".md", "all.md"):
        text = show(root, ref, pmap.path("lessons") + "/" + name)
        if text is None:
            continue
        for entry in lessons(text):
            if entry["status"] not in allowed:
                continue
            rendered = "\n".join(entry["lines"])
            if entry["status"] == "standing":
                standing_blocks.append(rendered)
            else:
                learned_blocks.append(rendered)
    blocks = standing_blocks + learned_blocks
    if not blocks:
        return ""
    head = ("Lessons in effect for the role " + role + ". A lesson only adds to the rules. If one seems to "
            "conflict with a rule, a brief or another lesson, follow the rule and tell the Coordinator.")
    if standing_blocks:
        head += (" Entries with `Status: standing` are the author's standing rules: they hold in every mode, "
                 "autopilot included, and the Coordinator never decides against them.")
    return head + "\n\n" + "\n\n".join(blocks) + "\n"


# ---------------------------------------------------------------------------
# role markers: a session's role is kept under the session's id


def marker_dir(folder):
    return common_dir(folder) / MARKER_FOLDER


def _marker_path(folder, session_id):
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", session_id)
    return marker_dir(folder) / (safe + ".json")


def _role_skill_prefixes(role):
    prefixes = [".claude/skills/team-protocol/"]
    if role == "coordinator":
        prefixes.append(".claude/skills/team-coordinate/")
    elif role == "reviewer":
        prefixes.append(".claude/skills/team-review-")
    return tuple(prefixes)


def role_texts_digest(lock, role):
    """Digest of the deployed files and settings entries that a session of `role` keeps in memory."""
    if not isinstance(lock, dict) or not role:
        return ""
    files = lock.get("files")
    if not isinstance(files, dict) or not files:
        return ""
    agent_path = ".claude/agents/%s.md" % role
    prefixes = _role_skill_prefixes(role)
    relevant = {
        path: sha
        for path, sha in files.items()
        if path == agent_path or path.startswith(prefixes)
    }
    payload = json.dumps(
        {"files": relevant, "settings": lock.get("settings_entries") or {}},
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def session_texts_digest(folder, role):
    """Current `role_texts_digest` read from `folder`'s `team/deploy-lock.json`, or `""`."""
    try:
        lock = json.loads((Path(folder) / LOCK_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    return role_texts_digest(lock, role)


def historical_texts_digest(folder, version, role):
    """`role_texts_digest` for an earlier deployed `version` found in git history of `team/deploy-lock.json`, or `""`."""
    if not version or not role:
        return ""
    revs = git(folder, "log", "-n", "30", "--format=%H", "--", LOCK_FILE, check=False).splitlines()
    for rev in revs:
        if not rev:
            continue
        raw = show(folder, rev, LOCK_FILE)
        if not raw:
            continue
        try:
            lock = json.loads(raw)
        except ValueError:
            continue
        if isinstance(lock, dict) and str(lock.get("team_version") or "") == version:
            return role_texts_digest(lock, role)
    return ""


def write_marker(folder, session_id, role, task, by="hook", slot=None):
    """Record what a session says it is. `by` tells who wrote it: a hook, which ran inside that session, or the status
    server, which writes the marker before the session exists. Such a marker counts once a hook of the session has seen
    it (`stamp_marker`): until then nothing shows that the team's hooks are there at all. `slot` names the slot that the
    server reserved for it (tools/slots.py)."""
    path = _marker_path(folder, session_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    known = read_marker(folder, session_id) or {}
    # The release and role-resident texts that the session began with: what it has read stays what it is.
    same_role = bool(known) and known.get("role") == role
    texts = known.get("texts") if (same_role and known.get("texts")) else session_texts_digest(folder, role)
    data = {"session": session_id, "role": role, "task": task, "folder": str(folder), "set": int(time.time()),
            "team": known.get("team") if known else team_version(folder),
            "texts": texts, "by": by, "seen": int(time.time()) if by == "hook" else known.get("seen")}
    if slot or known.get("slot"):
        data["slot"] = slot or known["slot"]
    write_whole(path, json.dumps(data))
    return data


def drop_marker(folder, session_id):
    """Take a marker back that the server wrote for a session it then did not start."""
    _marker_path(folder, session_id).unlink(missing_ok=True)


def marker_state(folder, session_id):
    """("missing" | "damaged" | "whole", the marker or None). A damaged marker is not a missing one: its file shows that
    the session set a role, and which one cannot be read, so nothing is allowed on the strength of it."""
    if not session_id:
        return "missing", None
    try:
        data = json.loads(_marker_path(folder, session_id).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return "missing", None
    except (OSError, ValueError):
        return "damaged", None
    if not isinstance(data, dict) or data.get("role") not in ROLES or not isinstance(data.get("task"), str):
        return "damaged", None
    return "whole", data


def read_marker(folder, session_id):
    """The marker of a session, or None where it has none that can be read (`marker_state` tells the two apart)."""
    return marker_state(folder, session_id)[1]


def is_stamped(marker):
    """Whether a hook has run in the session of this marker. Markers of older releases were all counted so."""
    return bool(marker) and (marker.get("by") != "server" or bool(marker.get("seen")))


def stamp_marker(folder, session_id):
    """Called by a hook as a session starts or gets a prompt: a marker that the server wrote is seen from now on."""
    marker = read_marker(folder, session_id)
    if marker and not is_stamped(marker):
        write_whole(_marker_path(folder, session_id), json.dumps(dict(marker, seen=int(time.time()))))


DAMAGED = ("the role marker of this session is damaged, so its role cannot be read, and the team does nothing for it. "
           "Start a fresh session and set the role there; tell the Coordinator that this one ended")


def other_version(marker):
    """Why a session does not go on with the plugin that is loaded now, or None. The version is the one it began with: what it
    read and what holds it then belong together. A project that holds the team's files itself is not asked: its sessions are
    told of an update and go on (`mode_line.py`)."""
    if not as_plugin() or marker.get("team") == loaded_version():
        return None
    return ("this session began with the release %s of the team, and the plugin that is loaded now is %s. Its guards would be of one "
            "release and what it has read of another, so it changes nothing any more. Start a fresh session"
            % (marker.get("team") or "that nobody noted", loaded_version()))


def beside_the_files(folder):
    """Why the plugin takes nothing up in a project that holds the team's files as well, or None."""
    there = tracked_installation(folder) if as_plugin() else None
    if there and any(bridged(place) for place in _places_of(folder)):
        return ("this project loads the team as the plugin %s, and %s still holds the team's own files from before that. Nothing is done for the "
                "team until it has the default branch: in a worktree merge it (`git merge origin/<default branch>`), and in the project's main "
                "folder the author runs `git pull --ff-only`. Then start a fresh session. What is there: %s"
                % (PLUGIN, there, next(_what_loads_the_team(there)).relative_to(there)))
    return there and ("the team is loaded twice in this session: as the plugin %s, and from the files that %s holds, so every hook of it would "
                      "run twice. Open the project from its plain folder: its own copy of the team works there as before" % (PLUGIN, there))


def marker_problem(folder, session_id):
    """Why the marker of a session does not carry what the session does for the team, or None. A session without a
    marker has no problem: it is none of the team's."""
    state, marker = marker_state(folder, session_id)
    if state == "damaged":
        return DAMAGED
    why = marker and (beside_the_files(folder) or other_version(marker))
    if why:
        return why
    if marker and not is_stamped(marker):
        return ("the team's hooks have not seen the start of this session, so its role is not in force yet. Set it here: "
                "%s set %s %s" % (call_of("role", folder), marker["role"], marker["task"]))
    return None


SHARED_MARKER = "last.json"  # written until 0.8.0 beside the sessions' markers, and read by nothing any more


def marker_just_set(folder, role, task, within):
    """The marker that a session of this worktree wrote for this role and task in the last `within` seconds, or None.

    `role.py` runs in a session's shell, where it does not learn the session's id. What it shares with the
    marker that the guard wrote a moment before is the worktree, the role and the task. Sessions that set
    a role at the same moment each have a worktree of their own, so none is told of another's marker.
    """
    here, now = os.path.realpath(str(folder)), time.time()
    for path in sorted(marker_dir(folder).glob("*.json")) if marker_dir(folder).is_dir() else []:
        if path.name == SHARED_MARKER:
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if (isinstance(data, dict) and data.get("role") == role and data.get("task") == task and is_stamped(data)
                and os.path.realpath(str(data.get("folder") or "")) == here and now - (data.get("set") or 0) <= within):
            return data
    return None


def role_of(folder, hook_input):
    """The role and the task of whoever a hook was called for: those its session set.

    A worker has the role and the task of the session that started it. The kind it was started
    as gives it nothing: nobody gains a role by being started (docs/DESIGN.md, Section 5.7).
    A damaged marker raises: a guard then refuses, where "no role" would let the call through.
    """
    state, marker = marker_state(folder, hook_input.get("session_id", ""))
    if state == "damaged":
        raise Refusal(DAMAGED)
    if marker:
        return marker.get("role"), marker.get("task")
    return None, None


def not_its_kind(role, kind):
    """Why a worker of this kind has no place in a session with this role, or None when it has one.

    A worker of a role's kind belongs only in a session that set that role. Any other kind, such as
    the built-in ones, is held by the role of its session.
    """
    kind = bare(kind)
    if kind not in ROLES or kind == role:
        return None
    return ("a worker of the kind `%s` in %s. A session starts workers of its own role's kind only, and nobody "
            "gains a role by being started. For reading and searching, the built-in read-only kind may be used"
            % (kind, "the session of the %s" % role if role else "a session that has set no role"))


def check_kind(folder, hook_input):
    """Refuse a call that comes from a worker of a role's kind in a session that is not that role's."""
    if hook_input.get("agent_id"):
        why = not_its_kind(role_of(folder, hook_input)[0], hook_input.get("agent_type"))
        if why:
            raise Refusal("this call comes from " + why)


# ---------------------------------------------------------------------------
# workers: what is recorded of each subagent that a role's session starts (docs/DESIGN.md, Section 5.7)

WORKER_FOLDER = "workers"


def worker_dir(folder):
    """Where the records of workers are kept: beside the role markers, in the git folder all worktrees share."""
    return marker_dir(folder) / WORKER_FOLDER


def _worker_path(folder, agent_id, ending=".json"):
    return worker_dir(folder) / (re.sub(r"[^A-Za-z0-9_.-]", "_", agent_id) + ending)


def read_worker(folder, agent_id):
    try:
        return json.loads(_worker_path(folder, agent_id).read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return None


def write_worker(folder, record):
    path = _worker_path(folder, record["agent"])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=1), encoding="utf-8")
    return record


def worker_report(folder, agent_id):
    """The file that holds what a worker said last, run by run."""
    return _worker_path(folder, agent_id, ".report.md")


def workers_of(folder):
    """The records of the workers that sessions of this worktree started, oldest first."""
    here = os.path.realpath(str(folder))
    found = []
    for path in sorted(worker_dir(folder).glob("*.json")) if worker_dir(folder).is_dir() else []:
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if os.path.realpath(str(record.get("folder") or "")) == here:
            found.append(record)
    return sorted(found, key=lambda record: record.get("started") or 0)


def worker_branch(session_folder, role, task, taken=()):
    """The branch a writing worker makes, and what it is cut from: `<the session's branch>-w<n>`.

    A session with no branch, such as the Reviewer's on a detached checkout, gets a name that carries
    its task, cut from the commit it stands on.
    """
    base = git(session_folder, "symbolic-ref", "--quiet", "--short", "HEAD", check=False)
    start = base or git(session_folder, "rev-parse", "HEAD", check=False)
    if not base:
        match = TASK_ID.fullmatch(task or "")
        base = ("s%s/%s%s-%s" % (match.group(1), match.group(2).lower(), match.group(3), role) if match
                else "%s-%s" % (role, (task or "work").lower()))
    used = set(taken)
    listed = git(session_folder, "for-each-ref", "--format=%(refname:short)", "refs/heads/" + base + "-w*", check=False)
    used.update(line for line in listed.split("\n") if line)
    number = 1
    while "%s-w%d" % (base, number) in used:
        number += 1
    return "%s-w%d" % (base, number), start


# ---------------------------------------------------------------------------
# the scheduling rule: how many writing workers one task may use at once (docs/DESIGN.md, Section 5.7)

WORKER_LIMIT = 2  # the team's own limit, where the author has set none
LIMIT_FILE = "workers.json"  # the limit that the author typed last, in the author's record
RAISED_BUILD = re.compile(r"(?<![\w-])E1(?![\w-])")


def worker_limit(root):
    """The limit of writing workers that one task may use at once for parallel pieces, and since when it holds: the
    number the author typed last with `/team-worker-parallel`, or the team's own, with None.

    It lies in the author's record, which only the hook of typed commands writes, so it holds the moment it is typed.
    """
    try:
        data = json.loads((common_dir(root) / AUTHOR_FOLDER / LIMIT_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = None
    limit = data.get("limit") if isinstance(data, dict) else None
    if isinstance(limit, int) and not isinstance(limit, bool) and limit >= 0:
        return limit, data.get("since")
    return WORKER_LIMIT, None


def writers_allowed(root, pmap, role, task_id):
    """How many writing workers the brief of a task allows its owner, with the reason when it allows none.

    Parallel pieces stay within the author's limit. A build that rule E1 raised has its one writing worker whatever
    the limit: the line `Parallel` of the brief's body names the rule in place of pieces.
    """
    if not TASK_ID.fullmatch(task_id or ""):
        return 0, "the %s holds no task with a brief" % role
    task = Task.in_worktree(root, pmap, task_id)
    names = task.briefs()
    brief, body = task.record(names[-1]) if names else ({}, "")
    if brief.get("owner") != role:
        return 0, "only the owner of %s, the %s, may use writing workers for it" % (task_id, brief.get("owner") or "role its brief names")
    try:
        wanted = int(brief.get("workers") or 0)
    except (TypeError, ValueError):
        return 0, "the brief of %s has no number under `workers`" % task_id
    if wanted <= 0:
        return 0, "the brief of %s allows no writing worker" % task_id
    if wanted == 1 and RAISED_BUILD.search(labelled(body).get("Parallel", "")):
        return 1, None  # a raised build is no parallel work
    limit, since = worker_limit(root)
    if wanted > limit:
        return 0, ("the brief of %s names %d writing worker%s, above the limit of %d %s. Only the author raises it, by "
                   "typing `/team-worker-parallel %d`. Until then the pieces are done one after another, or with fewer "
                   "workers: tell the Coordinator"
                   % (task_id, wanted, "" if wanted == 1 else "s", limit, "that the author set" if since else "of the team's own",
                      wanted))
    return wanted, None


def session_of(root, hook_input):
    """For a call that comes from a worker: the folder of its session, and whether the worker has a worktree of its own."""
    if not hook_input.get("agent_id"):
        return None, False
    marker = read_marker(root, hook_input.get("session_id", ""))
    folder = (marker or {}).get("folder")
    if not folder or not os.path.isdir(folder):
        return None, False
    here = project_root(hook_input.get("cwd") or os.getcwd()) or worker_home(root, hook_input)  # it may have gone outside
    return Path(folder), bool(here) and os.path.realpath(str(here)) != os.path.realpath(folder)


def own_worktrees(root, hook_input):
    """The worktrees that are the caller's own: its session's, those of the workers that sessions of it started, and for a
    worker the one folder it works in. Empty for a session that has set no role."""
    if hook_input.get("agent_id"):
        home = worker_home(root, hook_input)
        return [os.path.realpath(str(home))] if home else []
    folder = (read_marker(root, hook_input.get("session_id", "")) or {}).get("folder")
    if not folder or not os.path.isdir(folder):
        return []
    workers = [record.get("worktree") for record in workers_of(folder)]
    return [os.path.realpath(str(worktree_root(folder) or folder))] + [os.path.realpath(path) for path in workers if path]


def another_s_worktree(folder, root, hook_input):
    """The worktree that holds a folder, where it belongs to this project and is not the caller's own; None otherwise."""
    own = own_worktrees(root, hook_input)
    there = worktree_root(existing_folder(Path(folder))) if own else None
    if there is None or common_dir(there).resolve() != common_dir(root).resolve():
        return None
    there = os.path.realpath(str(there))
    return None if any(there == mine or there.startswith(mine + os.sep) for mine in own) else there


def worker_home(root, hook_input):
    """The one folder a worker works in: its own worktree, or its session's folder. From its record, which a
    change of folder inside a command does not move; from the call's folder where no record was written."""
    record = read_worker(root, hook_input.get("agent_id") or "") or {}
    home = record.get("worktree") or record.get("folder")
    return Path(home) if home else project_root(hook_input.get("cwd") or os.getcwd())


def map_for(root, hook_input):
    """The project map a call is judged by: its own worktree's, and for a worker the map of its session's folder.

    A worker in a worktree of its own holds a copy of the map there. What the guards allow it is read
    from its session's folder, so that its own copy decides nothing (docs/protection.md, Section 7).
    """
    folder, _ = session_of(root, hook_input)
    if folder is not None and (folder / MAP_FILE).is_file() and common_dir(folder) == common_dir(root):
        return ProjectMap.load(folder)
    return ProjectMap.load(root)


# ---------------------------------------------------------------------------
# signaling bus: active-host mode and guard-verified pending tickets (docs/session-bus.md, Section 3)


def bus_folder(folder):
    """Where the signaling bus keeps host.json, registry.json, mailbox state, and pending tickets."""
    return common_dir(folder) / BUS_FOLDER


def bus_host(folder):
    """Read `<git-common-dir>/team-bus/host.json`, or an empty dict if absent or unreadable."""
    try:
        data = json.loads((bus_folder(folder) / "host.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, TeamError):
        return {}
    return data if isinstance(data, dict) else {}


def bus_host_mode(folder):
    """Active host mode for a project: `'cli'` when the CLI bus lock is active, else `'desktop'`."""
    data = bus_host(folder)
    if data.get("host_mode") == "cli" and data.get("active", True) is not False:
        return "cli"
    return "desktop"


def _bus_pending_dir(folder):
    return bus_folder(folder) / "pending"


def stage_bus_ticket(folder, session_id, role, task, argv, cwd, now=None):
    """Write a short-lived caller-verified ticket before `bus.py` executes."""
    ts = float(time.time() if now is None else now)
    pending = _bus_pending_dir(folder)
    pending.mkdir(parents=True, exist_ok=True)
    for stale in pending.glob("*.json"):
        try:
            old = json.loads(stale.read_text(encoding="utf-8"))
            if not isinstance(old, dict) or ts - float(old.get("at") or 0) > 120.0:
                stale.unlink(missing_ok=True)
        except (OSError, ValueError):
            try:
                stale.unlink(missing_ok=True)
            except OSError:
                pass
    nonce = secrets.token_hex(12)
    ticket = {
        "id": nonce,
        "session": str(session_id or ""),
        "role": str(role or ""),
        "task": str(task or ""),
        "argv": [str(arg) for arg in argv],
        "cwd": str(cwd or ""),
        "at": ts,
    }
    target = pending / (nonce + ".json")
    partial = pending / (nonce + ".partial")
    partial.write_text(json.dumps(ticket, ensure_ascii=False), encoding="utf-8")
    os.replace(partial, target)
    return ticket


def _bus_ticket_signature(argv):
    """Canonical routing signature of `bus.py` argv, excluding free-text `--prompt`/`--message` prose
    where static `shlex` tokenization and shell `$VAR`, newline, or `\\`` expansion diverge."""
    sig = []
    skip_next = False
    for token in (argv or ()):
        s = str(token)
        if skip_next:
            skip_next = False
            continue
        if s in ("--prompt", "--message"):
            sig.append(s)
            skip_next = True
            continue
        if s.startswith("--prompt="):
            sig.append("--prompt")
            continue
        if s.startswith("--message="):
            sig.append("--message")
            continue
        sig.append(s)
    return sig


def consume_bus_ticket(folder, argv, max_age=30.0, now=None):
    """Atomically consume the newest valid caller ticket matching `argv`, or return None."""
    ts = float(time.time() if now is None else now)
    pending = _bus_pending_dir(folder)
    if not pending.is_dir():
        return None
    wanted = [str(arg) for arg in argv]
    wanted_sig = _bus_ticket_signature(wanted)
    matches = []
    for path in pending.glob("*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict):
            continue
        age = ts - float(data.get("at") or 0)
        if age > 120.0:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
            continue
        if age < -5.0 or age > float(max_age):
            continue
        if data.get("argv") == wanted or _bus_ticket_signature(data.get("argv") or ()) == wanted_sig:
            matches.append((float(data.get("at") or 0), path, data))
    matches.sort(key=lambda entry: entry[0], reverse=True)
    for _, path, data in matches:
        try:
            path.unlink()
            return data
        except FileNotFoundError:
            continue
        except OSError:
            continue
    return None


def is_task_record_path(pmap, task_id, path, role=None):
    """Whether `path` is a valid top-level protocol record inside `<tasks>/<task_id>/` (issue 153).

    Task folders hold only protocol records (`brief`, `brief-<n>`, `inner-<n>`, `report-<n>`,
    `review-<n>`, `dropped.md`), managed by role permissions and never widened by `may_write`.
    """
    tasks_prefix = pmap.path("tasks").rstrip("/") + "/"
    if not path.startswith(tasks_prefix):
        return False
    folder, _, name = path[len(tasks_prefix):].partition("/")
    if not name or "/" in name:
        return False
    if task_id and folder != task_id:
        return False
    if role is None:
        return bool(TASK_RECORD_FILES.fullmatch(name))
    if role == "coordinator":
        return name == "dropped.md"
    if role == "reviewer":
        return bool(REVIEW_TASK_FILES.fullmatch(name))
    return bool(OWNER_TASK_FILES.fullmatch(name))


def may_write_task_folder_problems(pmap, may_write):
    """Entries in a brief's `may_write` list that target `<tasks>/` (issue 153)."""
    if not isinstance(may_write, list):
        return []
    tasks_dir = pmap.path("tasks").rstrip("/")
    probe_rec = tasks_dir + "/S0-T0/brief.md"
    probe_sub = tasks_dir + "/S0-T0/sub/file.md"
    bad = []
    for entry in may_write:
        if not isinstance(entry, str):
            continue
        clean = entry.strip().lstrip("./").rstrip("/")
        if (clean == tasks_dir or clean.startswith(tasks_dir + "/")
                or matches_any(probe_rec, [entry]) or matches_any(probe_sub, [entry])):
            bad.append(entry)
    return bad


def latest_marker_for_folder(root, folder):
    """The newest role marker whose recorded `folder` equals `folder`, or None (issue 152)."""
    here = os.path.realpath(str(folder))
    best = None
    best_set = -1
    mdir = marker_dir(root)
    for path in sorted(mdir.glob("*.json")) if mdir.is_dir() else []:
        if path.name == SHARED_MARKER:
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict) or not data.get("role"):
            continue
        recorded = data.get("folder") or ""
        if recorded and os.path.realpath(str(recorded)) == here:
            stamp = int(data.get("set") or 0)
            if stamp >= best_set:
                best_set = stamp
                best = data
    return best


def without_links(text):
    return re.sub(r"https?://\S+", " ", text)


def looks_like_a_path(word):
    """Whether a slash-containing token looks like a filesystem path rather than prose alternatives."""
    if word.endswith("/") or word.startswith((".", "~", "/")) or bool(re.search(r"\.[A-Za-z0-9]{1,5}$", word)):
        return True
    if word.count("/") >= 2:
        parts = word.split("/")
        if all(re.fullmatch(r"[A-Za-z]{2,}", seg) for seg in parts) and parts[0].lower() not in _PROJECT_ROOT_WORDS:
            return False
        return True
    return False


def repository_names(root, pmap):
    """The names by which the project's repository is known on GitHub: `owner/name`, and the name."""
    url = git(root, "remote", "get-url", pmap.remote, check=False)
    match = re.search(r"github\.com[:/]([^/\s]+)/([^/\s]+?)(?:\.git)?/?$", url)
    return [match.group(1) + "/" + match.group(2), match.group(2)] if match else []


def screen_issue(root, pmap, text):
    """Why an issue part may not be filed: a simple screen for project content, not a proof that there is none."""
    problems = []
    if "```" in text:
        problems.append("it holds a fenced block, which looks like the content of a file")
    if any(line.lstrip().startswith("|") and re.search(r"\|\s*-?\d", line) for line in text.split("\n")):
        problems.append("it holds a table of numbers")
    runs = sorted(set(re.findall(r"\br-\d{2,}\b", text)))
    if runs:
        problems.append("it names runs: %s" % ", ".join(runs))
    if re.search(r"https?://", text):
        problems.append("it holds a link")
    for name in repository_names(root, pmap):
        if re.search(r"(?<![A-Za-z0-9_-])" + re.escape(name) + r"(?![A-Za-z0-9_-])", text, re.I):
            problems.append("it names the project's repository, %s: the project's label stands in for it" % name)
            break
    req_prefix = pmap.path("requests")
    for word in sorted(set(_ISSUE_PATH.findall(without_links(text)))):
        word = word.rstrip(".,;:)").lstrip("(")
        if not looks_like_a_path(word) or word.startswith(TEAM_ISSUE_FILES):
            continue
        if re.fullmatch(re.escape(req_prefix) + r"/TR-\d+\.md", word):
            continue
        problems.append("it names %s, which is not one of the team's files" % word)
    return problems


def extract_screened_issue_body(root, pmap, request_id):
    """Validate and return the screened `## Issue` body of a team request, or raise TeamError."""
    if not re.fullmatch(r"TR-\d+", request_id or ""):
        raise TeamError("%r is not the id of a request: TR-<number>" % request_id)
    req_dir = pmap.path("requests")
    path = Path(root) / req_dir / (request_id + ".md")
    if not path.is_file():
        raise TeamError("there is no request %s in %s" % (request_id, req_dir))
    header, body = split_record(read_text(path))
    allowed = ("drafted", "approved") if pmap.request_filing == "auto" else ("approved",)
    if header.get("status") not in allowed:
        raise TeamError("the request %s has the status %r. Only a request %s is filed, "
                        "and only once" % (request_id, header.get("status"),
                                           "that is drafted or approved" if pmap.request_filing == "auto"
                                           else "the author has approved"))
    if header.get("issue"):
        raise TeamError("the request %s has already been filed, as issue %s. A request is filed once"
                        % (request_id, header.get("issue")))
    match = re.search(r"^## Issue\s*\n(.*?)(?=^## |\Z)", body, re.S | re.M)
    if not match or not match.group(1).strip():
        raise TeamError("the request %s has no part \"## Issue\"" % request_id)
    issue = match.group(1).strip("\n")
    if not issue.strip():
        raise TeamError("the request %s has an empty \"## Issue\" part" % request_id)
    problems = screen_issue(root, pmap, issue)
    if problems:
        raise TeamError("the issue part of %s is not printed, because it seems to hold content of the "
                        "project:\n  - %s\nAn issue describes the problem only in terms of the team's own parts"
                        % (request_id, "\n  - ".join(problems)))
    return issue


# ---------------------------------------------------------------------------
# hooks: input, refusal, and what a guard does when it cannot decide


def read_hook_input():
    text = sys.stdin.read()
    data = json.loads(text) if text.strip() else {}
    if not isinstance(data, dict):
        raise TeamError("the hook input is not a JSON object")
    return data


class Refusal(Exception):
    """Raised by a guard to refuse a tool call; its text is shown to Claude."""


def run_guard(decide, name):
    """Run a guard. It allows by returning, and refuses by raising Refusal.

    Claude Code blocks a tool call only on exit code 2, and lets it through on every
    other failure of a hook. So a guard that cannot decide refuses and says why
    (docs/implementation-plan.md, I5).
    """
    try:
        decide(read_hook_input())
    except Refusal as refusal:
        sys.stderr.write("[team " + name + "] " + str(refusal) + "\n")
        return 2
    except Exception as error:  # noqa: BLE001 - a guard that fails must not let the call through
        sys.stderr.write("[team " + name + "] the guard could not decide, so it refuses: "
                         + type(error).__name__ + ": " + str(error) + "\n")
        return 2
    return 0
