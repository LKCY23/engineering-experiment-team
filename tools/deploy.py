#!/usr/bin/env python3
"""Puts the Engineering Experiment Team into a project, and checks, updates or removes that copy.

    deploy.py plan    --project <path> [--to <tag>] [--migrate]
    deploy.py install --project <path> [--to <tag>]
    deploy.py status  --project <path>
    deploy.py update  --project <path> [--to <tag>] [--migrate]
    deploy.py remove  --project <path>

It is run from the team repository and is not copied into a project. The files are read
from a release tag in git, never from the working folder. It never commits, never pushes
and never uses the network (docs/deployment.md).

Exit codes: 0 done; 2 refused, or `status` found a difference; 1 a wrong call.
"""
from __future__ import annotations

import sys

if sys.version_info < (3, 12):
    sys.stderr.write("[team deploy] this needs Python 3.12 or later, and was started with %d.%d (%s)\n"
                     % (sys.version_info[0], sys.version_info[1], sys.executable))
    sys.exit(2)

import argparse  # noqa: E402
import datetime  # noqa: E402
import fnmatch  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402
import shlex  # noqa: E402
import subprocess  # noqa: E402
from pathlib import Path  # noqa: E402

TEAM = Path(__file__).resolve().parents[1]
RELEASE = re.compile(r"v(\d+)\.(\d+)\.(\d+)")
ROLES = ("coordinator", "developer", "experimenter", "reviewer", "mathematician", "librarian", "analyst")

LOCK = "team/deploy-lock.json"
MAP = "team/project.json"
MODELS = "team/models.json"
MAIN_FOLDER = "<main folder>"  # in the settings fragment: the main folder of the project it is deployed into
SETTINGS = ".claude/settings.json"
CLAUDE_MD = "CLAUDE.md"
CODEOWNERS = ".github/CODEOWNERS"
BLOCK = ("<!-- engineering-experiment-team: begin", "<!-- engineering-experiment-team: end -->")
OWNERS = ("# engineering-experiment-team: begin", "# engineering-experiment-team: end")

# Where the project map is looked for when the default path of a record does not exist.
LOOKED_FOR = {
    "plan": ("*plan*.md",),
    "decision_log": ("*decision*log*.md", "*path*log*.md", "*decisions*.md"),
    "experiment_log": ("*experiment*log*.md", "*lab*notebook*.md"),
}
# The records of the map that must exist for the team to work; the other folders appear with the work.
NEEDED = ("plan", "decision_log", "experiment_log", "board", "delegations", "lessons")


class Refused(Exception):
    """The script will not do what was asked. Nothing was written."""


def git(folder, *args, check=True):
    done = subprocess.run(["git", "-C", str(folder)] + list(args), capture_output=True)
    if check and done.returncode != 0:
        raise Refused("git " + " ".join(args) + ": " + done.stderr.decode("utf-8", "replace").strip())
    return done.stdout if done.returncode == 0 else None


def checksum(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def version_text(version):
    return "%d.%d.%d" % version


# ---------------------------------------------------------------------------
# a release of the team: the files of one tag, read from git


class Release:
    def __init__(self, tag):
        match = RELEASE.fullmatch(tag)
        if not match:
            raise Refused("%r is not a release tag of the team. A release is named v<number>.<number>.<number>; "
                          "a commit that carries no release tag is never deployed" % tag)
        if git(TEAM, "rev-parse", "--verify", "--quiet", "refs/tags/" + tag, check=False) is None:
            raise Refused("the release tag %s does not exist in %s" % (tag, TEAM))
        self.tag = tag
        self.version = tuple(int(part) for part in match.groups())
        self.commit = git(TEAM, "rev-list", "-n", "1", "refs/tags/" + tag).decode().strip()
        names = git(TEAM, "ls-tree", "-r", "--name-only", "-z", "refs/tags/" + tag).decode("utf-8")
        self.names = [name for name in names.split("\0") if name]

    def read(self, name):
        return git(TEAM, "show", "refs/tags/%s:%s" % (self.tag, name))

    def text(self, name):
        return self.read(name).decode("utf-8")

    def label(self):
        return "%s (%s, %s)" % (version_text(self.version), self.tag, self.commit[:7])

    def team_files(self):
        """The team's files of this release, by their path in a project (docs/deployment.md, Section 3)."""
        files = {}
        for name in self.names:
            base = name.rsplit("/", 1)[-1]
            if base == ".gitkeep":
                continue
            if re.fullmatch(r"agents/[^/]+\.md", name) or re.match(r"skills/team-[^/]+/", name):
                target = ".claude/" + name
            elif re.fullmatch(r"hooks/[^/]+\.py", name):
                target = ".claude/hooks/team/" + base
            elif re.fullmatch(r"ci/team-ci[^/]*\.yml", name):
                target = ".github/workflows/" + base  # the workflow of pull requests, and that of the default branch
            elif name in ("tools/authorlib.py", "tools/installed.py", "tools/check.py", "tools/role.py", "tools/teamlib.py", "VERSION"):
                target = ".claude/team/" + base
            else:
                continue
            files[target] = self.read(name)
        return files

    def migration_notes(self, deployed):
        """The migration notes that lead from a deployed version across a major version to this release."""
        found = []
        for name in self.names:
            match = re.fullmatch(r"migrations/(\d+)\.(\d+)\.(\d+)-to-(\d+)\.(\d+)\.(\d+)\.md", name)
            if match and deployed[0] < int(match.group(4)) <= self.version[0]:
                found.append((tuple(int(part) for part in match.groups()[3:]), name))
        return [name for _, name in sorted(found)]


def releases():
    tags = (git(TEAM, "tag", "--list", "v*") or b"").decode().split("\n")
    found = [tag for tag in tags if RELEASE.fullmatch(tag)]
    return sorted(found, key=lambda tag: tuple(int(part) for part in RELEASE.fullmatch(tag).groups()))


def release_named(tag):
    if tag:
        return Release(tag)
    found = releases()
    if not found:
        raise Refused("the team repository %s has no release tag yet, so there is nothing to deploy" % TEAM)
    return Release(found[-1])


# ---------------------------------------------------------------------------
# the project


class Project:
    def __init__(self, folder):
        self.root = Path(folder).resolve()
        if not self.root.is_dir():
            raise Refused("%s is not a folder" % folder)
        top = git(self.root, "rev-parse", "--show-toplevel", check=False)
        if top is None:
            raise Refused("%s is not a git repository. The copy of the team must be committed" % self.root)
        if Path(top.decode().strip()).resolve() != self.root:
            raise Refused("--project must name the top folder of the repository, which is %s" % top.decode().strip())

    def exists(self, path):
        return (self.root / path).is_file()

    def read(self, path):
        return (self.root / path).read_bytes() if self.exists(path) else None

    def text(self, path):
        data = self.read(path)
        return None if data is None else data.decode("utf-8")

    def lock(self):
        text = self.text(LOCK)
        if text is None:
            return None
        try:
            return json.loads(text)
        except ValueError as error:
            raise Refused("%s is not valid JSON (%s). Restore it from git" % (LOCK, error))

    def map(self):
        text = self.text(MAP)
        if text is None:
            return None
        try:
            data = json.loads(text)
        except ValueError as error:
            raise Refused("%s is not valid JSON (%s)" % (MAP, error))
        if not isinstance(data, dict):
            raise Refused("%s is not a list of fields" % MAP)
        return data

    def never_committed(self, path):
        """Whether the checkout's commit does not hold a file: it was written, and not committed yet."""
        return git(self.root, "cat-file", "-e", "HEAD:" + path, check=False) is None

    def unsaved(self, paths):
        """Those of the paths that hold a change git has not committed, untracked files included."""
        paths = sorted(path for path in paths if (self.root / path).exists())
        if not paths:
            return []
        out = git(self.root, "status", "--porcelain", "-z", "--untracked-files=all", "--", *paths).decode("utf-8")
        return sorted({entry[3:] for entry in out.split("\0") if entry})


# ---------------------------------------------------------------------------
# the shared files: the settings, the block in CLAUDE.md, the block in CODEOWNERS


def no_entries():
    return {"hooks": [], "deny": [], "settings": {}, "env": {}, "created": []}


class Settings:
    """`.claude/settings.json`, changed only in the team's own entries, in the order it has."""

    def __init__(self, text):
        self.existed = text is not None
        self.original = text
        if text is None or not text.strip():
            self.data, self.indent, self.end = {}, 2, "\n"
            return
        try:
            self.data = json.loads(text)
        except ValueError as error:
            raise Refused("%s is not valid JSON (%s). Nothing is changed" % (SETTINGS, error))
        if not isinstance(self.data, dict):
            raise Refused("%s is not a list of settings. Nothing is changed" % SETTINGS)
        indent = re.search(r"^([ \t]+)\S", text, re.M)
        self.indent = "\t" if indent and indent.group(1).startswith("\t") else (len(indent.group(1)) if indent else 2)
        self.end = "\n" if text.endswith("\n") else ""

    def take_out(self, entries):
        """Take out exactly the entries a lock lists, and the containers the script made for them."""
        entries = entries or no_entries()
        hooks = self.data.get("hooks") if isinstance(self.data.get("hooks"), dict) else {}
        for item in entries.get("hooks", []):
            listed = hooks.get(item["event"])
            if isinstance(listed, list) and item["entry"] in listed:
                listed.remove(item["entry"])
        deny = self.data.get("permissions", {}).get("deny") if isinstance(self.data.get("permissions"), dict) else None
        for rule in entries.get("deny", []):
            if isinstance(deny, list) and rule in deny:
                deny.remove(rule)
        for key, value in entries.get("settings", {}).items():
            if key in self.data and self.data[key] == value:
                del self.data[key]
        env = self.data.get("env") if isinstance(self.data.get("env"), dict) else {}
        for name, value in (entries.get("env") or {}).items():
            if env.get(name) == value:
                del env[name]
        for name in reversed(entries.get("created", [])):
            if name == "file":
                continue
            holder, key = self.data, name
            if "." in name:
                first, key = name.split(".", 1)
                holder = self.data.get(first, {})
            if isinstance(holder, dict) and key in holder and holder[key] in ([], {}):
                del holder[key]

    def gone(self, entries):
        """The entries of a lock that the file no longer holds."""
        entries = entries or no_entries()
        missing = []
        hooks = self.data.get("hooks") if isinstance(self.data.get("hooks"), dict) else {}
        for item in entries.get("hooks", []):
            if item["entry"] not in (hooks.get(item["event"]) or []):
                missing.append("the %s hook %s" % (item["event"], command_of(item["entry"])))
        for key, value in entries.get("settings", {}).items():
            if self.data.get(key, None) != value or key not in self.data:
                missing.append("the setting %s" % key if key == "sandbox" else "the setting %s: %s" % (key, json.dumps(value)))
        env = self.data.get("env") if isinstance(self.data.get("env"), dict) else {}
        for name, value in (entries.get("env") or {}).items():
            if env.get(name) != value:
                missing.append("the variable %s under `env`" % name)
        deny = self.data.get("permissions", {}).get("deny") if isinstance(self.data.get("permissions"), dict) else None
        for rule in entries.get("deny", []):
            if rule not in (deny or []):
                missing.append("the deny rule %s" % rule)
        return missing

    def add(self, fragment):
        """Add each entry of the fragment that is not there yet; returns what was added, for the lock."""
        added = no_entries()
        if not self.existed:
            added["created"].append("file")
        for key, value in fragment.items():
            if key in ("hooks", "permissions", "env"):
                continue
            if key in self.data:
                if self.data[key] != value and key == "sandbox":
                    raise Refused("%s already holds a `sandbox` setting that is not the team's. The author decides "
                                  "which holds: take it out and list what it allowed under `sandbox` in %s, or set "
                                  "`sandbox.mode` to `off` there. Nothing is changed" % (SETTINGS, MAP))
                if self.data[key] != value:
                    raise Refused("%s already sets `%s` to %s, and the team needs %s. The author decides which "
                                  "holds; change the setting and run this again. Nothing is changed"
                                  % (SETTINGS, key, json.dumps(self.data[key]), json.dumps(value)))
                continue
            self.data[key] = value
            added["settings"][key] = value
        for name, value in fragment.get("env", {}).items():  # a variable of the team's among the project's own
            if "env" not in self.data:
                self.data["env"] = {}
                added["created"].append("env")
            if not isinstance(self.data["env"], dict):
                raise Refused("`env` in %s is not a list of variables. Nothing is changed" % SETTINGS)
            if name not in self.data["env"]:
                self.data["env"][name] = value
                added["env"][name] = value
            elif self.data["env"][name] != value:
                raise Refused("%s already sets the variable `%s` to %s under `env`, and the team needs %s. The author "
                              "decides which holds; change the setting and run this again. Nothing is changed"
                              % (SETTINGS, name, json.dumps(self.data["env"][name]), json.dumps(value)))
        for event, entries in fragment.get("hooks", {}).items():
            if "hooks" not in self.data:
                self.data["hooks"] = {}
                added["created"].append("hooks")
            if not isinstance(self.data["hooks"], dict):
                raise Refused("`hooks` in %s is not a list of events. Nothing is changed" % SETTINGS)
            if event not in self.data["hooks"]:
                self.data["hooks"][event] = []
                added["created"].append("hooks." + event)
            for entry in entries:
                if entry not in self.data["hooks"][event]:
                    self.data["hooks"][event].append(entry)
                    added["hooks"].append({"event": event, "entry": entry})
        for rule in fragment.get("permissions", {}).get("deny", []):
            if "permissions" not in self.data:
                self.data["permissions"] = {}
                added["created"].append("permissions")
            if "deny" not in self.data["permissions"]:
                self.data["permissions"]["deny"] = []
                added["created"].append("permissions.deny")
            if rule not in self.data["permissions"]["deny"]:
                self.data["permissions"]["deny"].append(rule)
                added["deny"].append(rule)
        return added

    def render(self, created_by_script=False):
        """The file's new text; None when the script made the file and nothing of anyone else is in it."""
        if created_by_script and self.data == {}:
            return None
        if self.original is not None and self.original.strip():
            try:
                if json.loads(self.original) == self.data and list_order(json.loads(self.original)) == list_order(self.data):
                    return self.original
            except ValueError:
                pass
        return json.dumps(self.data, indent=self.indent, ensure_ascii=False) + self.end


def list_order(value):
    """The order of the keys of a JSON value, so that two equal values in another order are told apart."""
    if isinstance(value, dict):
        return [(key, list_order(inner)) for key, inner in value.items()]
    if isinstance(value, list):
        return [list_order(inner) for inner in value]
    return None


def command_of(entry):
    commands = [hook.get("command", "") for hook in entry.get("hooks", []) if isinstance(hook, dict)]
    return re.split(r"[;\s]", commands[0].rsplit("/", 1)[-1])[0] if commands else json.dumps(entry)


def span(text, markers, name):
    """Where a marked block lies in a text: (start, end), or None when there is none."""
    start = None
    position = 0
    for line in text.splitlines(keepends=True):
        if start is None and line.startswith(markers[0]):
            start = position
        elif start is not None and line.rstrip("\r\n") == markers[1]:
            return start, position + len(line)
        position += len(line)
    if start is not None:
        raise Refused("the team's block in %s has no end line. Restore the file from git; nothing is changed" % name)
    return None


def put_block(text, block, markers, name):
    """A text with the team's block in it: replaced where it stands, or added at the end."""
    block = block.rstrip("\n") + "\n"
    if not text:
        return block
    found = span(text, markers, name)
    if found:
        return text[:found[0]] + block + text[found[1]:]
    return text + ("" if text.endswith("\n\n") else "\n" if text.endswith("\n") else "\n\n") + block


def drop_block(text, markers, name):
    """A text without the team's block; None when nothing else is in it."""
    found = span(text, markers, name)
    if not found:
        return text
    before, after = text[:found[0]], text[found[1]:]
    if not after and before.endswith("\n\n"):
        before = before[:-1]  # the empty line that put_block set before the block
    rest = before + after
    return rest if rest.strip() else None


def block_of(text, markers, name):
    found = span(text, markers, name) if text else None
    return text[found[0]:found[1]] if found else None


def owner_pattern(pattern):
    """A path pattern of the project map, as CODEOWNERS writes it."""
    pattern = "/" + pattern.lstrip("/")
    return pattern[:-2] if pattern.endswith("/**") else pattern


def owners_block(release, pmap):
    account = str(pmap.get("author_account") or "")
    if not account or account == "TODO":
        raise Refused("`github_identity` is `machine`, and %s names no `author_account`: the code owners cannot be "
                      "written. Nothing is changed" % MAP)
    lines = []
    for group in sorted(pmap.get("reserved", {})):
        for pattern in pmap["reserved"][group]:
            line = "%s @%s" % (owner_pattern(pattern), account.lstrip("@"))
            if line not in lines:
                lines.append(line)
    return release.text("templates/CODEOWNERS.block").replace("{entries}", "\n".join(lines)).rstrip("\n") + "\n"


def protected_paths(files):
    """What no shell command and no edit may change: the team's files, the project map, the lock, the settings.

    Returns (path, whether it is a folder) pairs. A folder that holds only the team's files is named whole.
    """
    found = {}
    for path in files:
        if path.startswith((".claude/hooks/team/", ".claude/team/")):
            found[path.rsplit("/", 1)[0]] = True
        elif path.startswith(".claude/skills/"):
            found["/".join(path.split("/")[:3])] = True
        else:
            found[path] = False
    for path in (MAP, LOCK, SETTINGS):
        found[path] = False
    return sorted(found.items())


# The `git` commands that run outside the sandbox, as `excludedCommands` patterns: the nine of
# teamlib.GIT_OUTSIDE, which the command guard reads (docs/protection.md, Section 4). A test compares the two.
GIT_OUTSIDE = ("git merge *", "git pull *", "git switch *", "git checkout *", "git restore *", "git reset *",
               "git push", "git push *", "git branch *", "git worktree *")

# What the sandbox closes to every shell command by itself, whatever its settings say (docs/dependencies.md):
# the team's role files, skills and hooks, and the settings. The rest of the team's files are closed by name.
CLOSED_BY_THE_SANDBOX = (".claude/agents/", ".claude/skills/", ".claude/hooks/")


# What the team's hooks keep in the git folder, closed to every shell: teamlib.RECORD_FOLDERS. A test compares the two.
RECORD_FOLDERS = ("team-roles", "team-author")


def git_folder(root):
    """The git folder that all worktrees of the project share."""
    common = git(root, "rev-parse", "--path-format=absolute", "--git-common-dir", check=False)
    return Path(common.decode().strip()) if common else Path(root) / ".git"


def main_folder(root):
    """The main folder of the repository, also when the script is run on a linked worktree."""
    return git_folder(root).parent


def outside(pattern):
    """Whether a sealed pattern names a place outside the project: a full path, or one under the home folder."""
    return pattern.startswith(("/", "~/"))


def everywhere(root, path):
    """The places of a sealed path of the project: in the session's own worktree, in the main folder, and in the
    other worktrees. `./` means the session's own worktree, and a file that git ignores lies in the main folder."""
    main = main_folder(root).as_posix()
    return ["./" + path, main + "/" + path, main + "/.claude/worktrees/*/" + path]


def fragment_of(release, root):
    """The release's settings fragment for this project.

    A hook's command names the project's main folder, where the hook is taken from when the folder that the session
    started in does not hold it: a session that was moved into the project (docs/protection.md, Section 7).
    """
    fragment = json.loads(release.text("hooks/settings-fragment.json"))
    main = shlex.quote(main_folder(root).as_posix())
    for entries in fragment.get("hooks", {}).values():
        for entry in entries:
            for hook in entry["hooks"]:
                hook["command"] = hook["command"].replace(MAIN_FOLDER, main)
    return fragment


def main_folder_notes(project, pmap):
    """What `status` says of the main folder, from which a session whose worktree the app makes takes its settings
    (docs/protection.md, Section 7): whether its lock is this worktree's and the default branch's."""
    def version(data):
        try:
            return str(json.loads(data)["team_version"])
        except (ValueError, KeyError, TypeError):
            return "none"

    main = main_folder(project.root)
    there = (main / LOCK).read_bytes() if (main / LOCK).is_file() else b""
    found = []
    here = (project.root / LOCK).read_bytes()
    if there != here:
        found.append("this worktree (team %s)" % version(here))
    if isinstance(pmap, dict) and pmap.get("remote") and pmap.get("default_branch"):
        branch = "%s/%s" % (pmap["remote"], pmap["default_branch"])
        tip = git(project.root, "show", "%s:%s" % (branch, LOCK), check=False)
        if tip is not None and tip != there:
            found.append("%s as last fetched (team %s)" % (branch, version(tip)))
    if not found:
        return []
    return ["note: the main folder %s holds the team %s and differs from %s. A session whose worktree the app makes "
            "takes its settings, skills and hooks from there: bring it up to date before any session starts"
            % (main, version(there), " and from ".join(found))]


def unignored_sealed(project, pmap):
    """The sealed patterns inside the project whose folder git does not ignore (docs/protection.md, Section 5)."""
    found = []
    for pattern in (pmap or {}).get("sealed", []) if isinstance(pmap, dict) else []:
        pattern = str(pattern).strip().rstrip("/")
        if not pattern or outside(pattern):
            continue
        cut = min([pattern.index(char) for char in "*?[" if char in pattern] or [len(pattern)])
        start = pattern if cut == len(pattern) else pattern[:cut].rsplit("/", 1)[0] if "/" in pattern[:cut] else ""
        if start and git(project.root, "check-ignore", "-q", "--no-index", start.lstrip("/") + "/x", check=False) is None:
            found.append(pattern)
    return found


def sandbox_settings(pmap, files, root):
    """The settings that let Claude Code itself hold what the hooks only watch: (the `sandbox` setting, deny rules).

    The sandbox is enforced by the operating system on every shell command, whatever its text. Its boundary
    is the session's own worktree: a command writes there, in the repository's git store, in a temporary
    folder, in the folders the map lists under `write`, and in the run folder of the main folder, and
    nowhere else. It reads every path but the sealed ones, and reaches every host unless `domains` narrows
    it. Nine `git` commands run outside it. The deny rules hold the sealed paths and the team's files
    against Claude's own file tools, which run outside the sandbox. All of it comes from the project map
    (docs/protection.md, Section 5; docs/deployment.md, Section 6). Nothing is generated unless the map's
    `sandbox.mode` is `on`.
    """
    box = pmap.get("sandbox")
    if not isinstance(box, dict) or box.get("mode") != "on":
        return None, []
    sealed = []
    for given in pmap.get("sealed", []):
        pattern = str(given).rstrip("/")
        pattern = pattern if outside(pattern) else pattern.lstrip("/")
        if str(given).strip() and not pattern:
            pattern = "/"
        if pattern and pattern not in sealed:
            sealed.append(pattern)
    deny_read = []
    for pattern in sealed:
        cut = min([pattern.index(char) for char in "*?[" if char in pattern] or [len(pattern)])
        start = pattern if cut == len(pattern) else pattern[:cut].rsplit("/", 1)[0] if "/" in pattern[:cut] else ""
        if start in ("", "~", "/"):
            raise Refused("the sealed pattern %r of %s begins with a wildcard, or names a folder as wide as the home "
                          "folder or the computer, so the sandbox cannot be told which folder to close. Name the "
                          "folder first, as in data/test/**. Nothing is changed" % (pattern, MAP))
        for folder in [start] if outside(start) else everywhere(root, start):
            if folder not in deny_read:
                deny_read.append(folder)
    protected = protected_paths(files)
    # Closed for writing in the session's own worktree and in every other worktree under the main folder: a
    # worker's worktree lies there, and `./` does not reach it (docs/protection.md, Section 7).
    worktrees = main_folder(root).as_posix() + "/.claude/worktrees/*/"
    closed = [path for path, _ in protected if not path.startswith(CLOSED_BY_THE_SANDBOX) and path != SETTINGS]
    # The records of the hooks lie in the git folder, which a shell must write in to commit.
    records = [(git_folder(root) / name).as_posix() for name in RECORD_FOLDERS]
    filesystem = {"denyWrite": ["./" + path for path in closed] + [worktrees + path for path in closed] + records}
    if deny_read:
        filesystem["denyRead"] = deny_read
    write = [str(path) for path in box.get("write") or []]
    runs = (pmap.get("paths") or {}).get("runs")
    if runs:
        run_folder = str(main_folder(root) / runs.strip("/"))
        if run_folder not in write:
            write.append(run_folder)
    if write:
        filesystem["allowWrite"] = write
    setting = {"enabled": True, "allowUnsandboxedCommands": box.get("retry") is True, "autoAllowBashIfSandboxed": False,
               "excludedCommands": list(GIT_OUTSIDE) + [str(command) for command in box.get("outside") or []],
               "filesystem": filesystem,
               "network": {"allowedDomains": [str(domain) for domain in box.get("domains") or ["*"]]}}
    if box.get("weaker_network_for_gh", True) is not False:
        setting["enableWeakerNetworkIsolation"] = True

    def file_rule(tool, pattern):
        """A permission rule takes `//` for a full path, `~/` for the home folder, `./` for the project."""
        return "%s(%s)" % (tool, "/" + pattern if pattern.startswith("/") else pattern if outside(pattern) else "./" + pattern)

    rules = [file_rule("Read", place) for pattern in sealed
             for place in ([pattern] if outside(pattern) else [pattern] + everywhere(root, pattern)[1:])]
    rules += [file_rule("Edit", path + ("/**" if folder else "")) for path, folder in protected]
    return setting, rules


# ---------------------------------------------------------------------------
# the project's own files, created once


def candidates(project, patterns):
    """Files of the project, at most two folders deep, whose names match one of the patterns."""
    skipped = ("node_modules", "__pycache__", "venv", "env", "build", "dist")
    found = []
    for folder in [project.root] + sorted(path for path in project.root.iterdir()
                                          if path.is_dir() and not path.name.startswith(".") and path.name not in skipped):
        for path in sorted(folder.iterdir()):
            if path.is_file() and any(fnmatch.fnmatch(path.name.lower(), pattern) for pattern in patterns):
                found.append(path.relative_to(project.root).as_posix())
    return found


def draft_map(release, project):
    """The project map as the script drafts it: what it finds filled in, `TODO` where it cannot tell."""
    data = json.loads(release.text("templates/project.json"))
    notes = []
    for key, patterns in LOOKED_FOR.items():
        if project.exists(data["paths"][key]):
            continue
        found = candidates(project, patterns)
        if len(found) == 1:
            named = data["paths"][key]
            for lists in (data["writes"], data["reserved"]):  # who writes the file, and who merges it, name it too
                for who, paths in lists.items():
                    lists[who] = [found[0] if path == named else path for path in paths]
            data["paths"][key] = found[0]
            notes.append("paths.%s: found %s" % (key, found[0]))
            if key == "decision_log":
                data["decision_log_form"] = "own"
                notes.append("decision_log_form: own, because the project has its log already")
        elif found:
            data["paths"][key] = "TODO"
            notes.append("paths.%s: TODO, one of %s" % (key, ", ".join(found)))
    remotes = (git(project.root, "remote", check=False) or b"").decode().split()
    if remotes:
        data["remote"] = "origin" if "origin" in remotes else remotes[0]
        head = git(project.root, "symbolic-ref", "--quiet", "--short", "refs/remotes/%s/HEAD" % data["remote"], check=False)
        if head:
            data["default_branch"] = head.decode().strip().split("/", 1)[1]
        url = (git(project.root, "remote", "get-url", data["remote"], check=False) or b"").decode().strip()
        owner = re.search(r"github\.com[:/]([^/\s]+)/", url)
        if owner and data.get("author_account") == "TODO":
            data["author_account"] = owner.group(1)
            notes.append("author_account: %s, from the remote's address; confirm it" % owner.group(1))
    else:
        branch = git(project.root, "symbolic-ref", "--quiet", "--short", "HEAD", check=False)
        if branch:
            data["default_branch"] = branch.decode().strip()
    url = (git(TEAM, "remote", "get-url", "origin", check=False) or b"").decode().strip()
    team = re.search(r"github\.com[:/]([^/\s]+/[^/\s]+?)(?:\.git)?/?$", url)
    if team and data.get("team_repository") == "TODO":
        data["team_repository"] = team.group(1)
    return data, notes


def project_files(release, project, pmap):
    """The project's own files that the script creates when they are missing: path mapped to content."""
    files = {}
    paths = pmap.get("paths", {})

    def named(key, default):
        path = str(paths.get(key) or default).rstrip("/")
        return None if path == "TODO" else path

    for key, default, template in (("board", "team/board.md", "board.md"), ("delegations", "team/delegations.md", "delegations.md"),
                                   ("plan", "plan/research-plan.md", "research-plan.md"),
                                   ("decision_log", "plan/decision-log.md", "decision-log.md"),
                                   ("experiment_log", "plan/experiment-log.md", "experiment-log.md")):
        path = named(key, default)
        if path:
            files[path] = release.read("templates/" + template)
    files[MODELS] = release.read("templates/models.json")
    lessons = named("lessons", "team/lessons")
    if lessons:
        template = release.text("templates/lessons.md")
        today = datetime.date.today().isoformat()
        for role in ROLES + ("all",):
            title = "every role" if role == "all" else role.capitalize()
            text = template.replace("{role}", role).replace("{date}", today).replace("{title}", title)
            files["%s/%s.md" % (lessons, role)] = text.encode("utf-8")
    return files


def map_gaps(release, project, pmap):
    """What the author still has to do in the project map: fields to fill, fields to add, records that are missing."""
    todo, absent, missing = [], [], []

    def walk(value, where):
        if value == "TODO":
            todo.append(where)
        elif isinstance(value, dict):
            for key, inner in value.items():
                walk(inner, where + "." + key if where else key)
        elif isinstance(value, list):
            for inner in value:
                walk(inner, where)

    walk(pmap, "")
    template = json.loads(release.text("templates/project.json"))
    for key, value in template.items():
        if key not in pmap:
            absent.append(key)
        elif isinstance(value, dict) and key in ("paths", "writes", "reserved", "commands", "sandbox") \
                and isinstance(pmap[key], dict):
            absent.extend("%s.%s" % (key, inner) for inner in value if inner not in pmap[key])
    paths = pmap.get("paths", {}) if isinstance(pmap.get("paths"), dict) else {}
    for key in NEEDED:
        path = str(paths.get(key) or "")
        if path and path != "TODO" and not (project.root / path).exists():
            missing.append("%s (paths.%s)" % (path, key))
    return todo, absent, missing


# ---------------------------------------------------------------------------
# working out what would be done, and doing it


class Plan:
    """Every path a command would touch, with the action. Nothing is written before all of it is worked out."""

    def __init__(self, title):
        self.title = title
        self.actions = []  # (action, path, note, content): content None for delete, keep and skip
        self.notes = []
        self.lines = []

    def add(self, action, path, note="", content=None):
        self.actions.append((action, path, note, content))

    def writes(self):
        return [(action, path, content) for action, path, _, content in self.actions
                if action in ("create", "replace", "merge", "delete")]

    def count(self, *actions):
        return sum(1 for action, _, _, _ in self.actions if action in actions)

    def render(self):
        lines = [self.title]
        width = max([len(path) for _, path, _, _ in self.actions] + [1])
        for action, path, note, _ in sorted(self.actions, key=lambda item: item[1]):
            lines.append(("  %-8s %-*s  %s" % (action, width, path, note)).rstrip())
        counts = ", ".join("%d %s" % (self.count(action), action) for action in
                           ("create", "replace", "merge", "delete", "keep", "skip") if self.count(action))
        lines.append("%d paths: %s" % (len(self.actions), counts or "nothing to do"))
        lines.extend("note: " + note for note in self.notes)
        return "\n".join(lines) + "\n"


def edited_by_hand(project, lock):
    """The team's files of a lock that no longer equal it: (edited, missing)."""
    edited, missing = [], []
    for path, expected in sorted(lock.get("files", {}).items()):
        data = project.read(path)
        if data is None:
            missing.append(path)
        elif checksum(data) != expected:
            edited.append(path)
    return edited, missing


def shared_files(plan, project, release, pmap, lock, files):
    """Plan the three shared files; returns the entries and the block's checksum for the new lock."""
    old = (lock or {}).get("settings_entries") or no_entries()
    settings = Settings(project.text(SETTINGS))
    settings.take_out(old)
    fragment = fragment_of(release, project.root)
    sandbox, rules = sandbox_settings(pmap, files, project.root)
    if sandbox is not None:
        fragment["sandbox"] = sandbox
        fragment.setdefault("permissions", {}).setdefault("deny", []).extend(rules)
    added = settings.add(fragment)
    if "file" in old.get("created", []) and "file" not in added["created"]:
        added["created"].insert(0, "file")
    text = settings.render()
    if text != project.text(SETTINGS):
        count = "%d hook entries%s%s" % (len(added["hooks"]), "".join(", " + key for key in list(added["settings"]) + list(added["env"])),
                                         ", %d deny rules" % len(added["deny"]) if added["deny"] else "")
        plan.add("merge" if project.exists(SETTINGS) else "create", SETTINGS, "the team's entries: " + count, text.encode("utf-8"))
    else:
        plan.add("keep", SETTINGS, "the team's entries are in place")

    block = release.text("templates/CLAUDE.block.md").rstrip("\n") + "\n"
    current = project.text(CLAUDE_MD)
    new = put_block(current, block, BLOCK, CLAUDE_MD)
    if new != current:
        plan.add("merge" if current is not None else "create", CLAUDE_MD, "the team's block", new.encode("utf-8"))
    else:
        plan.add("keep", CLAUDE_MD, "the team's block is in place")

    current = project.text(CODEOWNERS)
    if pmap.get("github_identity") == "machine":
        new = put_block(current, owners_block(release, pmap), OWNERS, CODEOWNERS)
        if new != current:
            plan.add("merge" if current is not None else "create", CODEOWNERS, "the code owners of the reserved paths",
                     new.encode("utf-8"))
        else:
            plan.add("keep", CODEOWNERS, "the code owners are in place")
    elif current is not None and span(current, OWNERS, CODEOWNERS):
        new = drop_block(current, OWNERS, CODEOWNERS)
        plan.add("merge" if new is not None else "delete", CODEOWNERS, "single-account mode: the team's block is taken out",
                 None if new is None else new.encode("utf-8"))
    else:
        plan.add("skip", CODEOWNERS, "single-account mode")
    return added, checksum(block.encode("utf-8"))


def new_lock(release, files, entries, block):
    return {"team_version": version_text(release.version), "source_tag": release.tag, "source_commit": release.commit,
            "deployed_on": datetime.date.today().isoformat(),
            "files": {path: checksum(data) for path, data in sorted(files.items())},
            "settings_entries": entries, "claude_md_block": block}


def lock_bytes(lock):
    return (json.dumps(lock, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def plan_install(project, release):
    lock = project.lock()
    if lock is not None:
        raise Refused("the team is already deployed here, in version %s: %s exists. Use `update`, or `remove` first"
                      % (lock.get("team_version"), LOCK))
    plan = Plan("install %s into %s" % (release.label(), project.root))
    files = release.team_files()
    for path, data in files.items():
        current = project.read(path)
        if current is None:
            plan.add("create", path, "", data)
        elif current == data:
            plan.add("keep", path, "already equal to the release")
        else:
            plan.add("replace", path, "the project's own file of this name is replaced", data)
    pmap = project.map()
    if pmap is None:
        pmap, found = draft_map(release, project)
        todo, _, _ = map_gaps(release, project, pmap)
        plan.add("create", MAP, "drafted: %d fields to fill" % len(todo), (json.dumps(pmap, indent=2) + "\n").encode("utf-8"))
        plan.notes.extend(found)
    else:
        plan.add("keep", MAP, "the project's own")
    for path, data in sorted(project_files(release, project, pmap).items()):
        if (project.root / path).exists():
            plan.add("keep", path, "the project's own")
        else:
            plan.add("create", path, "from the template", data)
    entries, block = shared_files(plan, project, release, pmap, None, files)
    plan.add("create", LOCK, "", lock_bytes(new_lock(release, files, entries, block)))
    plan.lines = ["Command:         install",
                  "Team version:    %s (%s)" % (version_text(release.version), release.commit[:7]),
                  "Team's files:    %d added, %d replaced" % (sum(1 for path in files if not project.exists(path)),
                                                               sum(1 for action, path, _, _ in plan.actions
                                                                   if action == "replace" and path in files)),
                  "Shared files:    " + shared_summary(plan)]
    return plan, pmap


def shared_summary(plan):
    said = []
    for action, path, note, _ in plan.actions:
        if path in (SETTINGS, CLAUDE_MD, CODEOWNERS) and action in ("create", "merge", "delete"):
            said.append("%s: %s" % (path, note))
    return "; ".join(said) or "unchanged"


def plan_update(project, release, migrate):
    lock = project.lock()
    if lock is None:
        raise Refused("the team is not deployed here: there is no %s. Use `install`" % LOCK)
    edited, _ = edited_by_hand(project, lock)
    if edited:
        raise Refused("these files of the team were edited by hand, so nothing is changed: %s. A deployed file is "
                      "never edited in a project: restore them from git, and bring the change to the team repository"
                      % ", ".join(edited))
    deployed = tuple(int(part) for part in str(lock.get("team_version", "0.0.0")).split("."))
    notes = []
    if release.version[0] > deployed[0]:
        names = release.migration_notes(deployed)
        notes = [release.text(name) for name in names]
        if not migrate:
            shown = "\n\n".join(notes) if notes else "(this release carries no migration note, which a major release must)"
            raise Refused("the update from %s to %s crosses a major version: a record format or a rule changes. Read "
                          "the migration note, do what it says for this project, then run the update with --migrate. "
                          "Nothing is changed.\n\n%s" % (lock.get("team_version"), version_text(release.version), shown))
    pmap = project.map()
    if pmap is None:
        raise Refused("%s is missing. Restore it from git; nothing is changed" % MAP)
    plan = Plan("update %s to %s in %s" % (lock.get("team_version"), release.label(), project.root))
    files = release.team_files()
    for path, data in files.items():
        current = project.read(path)
        if current is None:
            plan.add("create", path, "", data)
        elif current == data:
            plan.add("keep", path, "unchanged in this release")
        else:
            plan.add("replace", path, "", data)
    removed = sorted(path for path in lock.get("files", {}) if path not in files)
    for path in removed:
        if project.exists(path):
            plan.add("delete", path, "no longer part of the team")
    entries, block = shared_files(plan, project, release, pmap, lock, files)
    plan.add("replace", LOCK, "", lock_bytes(new_lock(release, files, entries, block)))
    _, absent, _ = map_gaps(release, project, pmap)
    plan.notes.extend(notes)
    plan.lines = ["Command:         update",
                  "Team version:    %s (%s) to %s (%s)" % (lock.get("team_version"), str(lock.get("source_commit", ""))[:7],
                                                           version_text(release.version), release.commit[:7]),
                  "Team's files:    %d replaced, %d added, %d removed"
                  % (sum(1 for action, path, _, _ in plan.actions if action == "replace" and path in files),
                     sum(1 for action, path, _, _ in plan.actions if action == "create" and path in files),
                     sum(1 for path in removed if project.exists(path))),
                  "Shared files:    " + shared_summary(plan),
                  "Project map:     fields to add by hand: %s" % (", ".join(absent) or "none")]
    return plan, pmap


def plan_remove(project):
    lock = project.lock()
    if lock is None:
        raise Refused("the team is not deployed here: there is no %s" % LOCK)
    edited, _ = edited_by_hand(project, lock)
    if edited:
        raise Refused("these files of the team were edited by hand, so nothing is removed: %s. Restore them from git "
                      "first, or keep what you need of them elsewhere" % ", ".join(edited))
    plan = Plan("remove the team, version %s, from %s" % (lock.get("team_version"), project.root))
    for path in sorted(lock.get("files", {})):
        if project.exists(path):
            plan.add("delete", path, "")
    entries = lock.get("settings_entries") or no_entries()
    if project.exists(SETTINGS):
        settings = Settings(project.text(SETTINGS))
        settings.take_out(entries)
        text = settings.render(created_by_script="file" in entries.get("created", []))
        if text is None:
            plan.add("delete", SETTINGS, "the script made it, and nothing else is in it")
        elif text != project.text(SETTINGS):
            plan.add("merge", SETTINGS, "the team's entries are taken out", text.encode("utf-8"))
    for path, markers in ((CLAUDE_MD, BLOCK), (CODEOWNERS, OWNERS)):
        current = project.text(path)
        if current is not None and span(current, markers, path):
            new = drop_block(current, markers, path)
            plan.add("merge" if new is not None else "delete", path, "the team's block is taken out",
                     None if new is None else new.encode("utf-8"))
    plan.add("delete", LOCK, "")
    plan.lines = ["Command:         remove",
                  "Team version:    %s (%s)" % (lock.get("team_version"), str(lock.get("source_commit", ""))[:7]),
                  "Team's files:    %d removed" % sum(1 for path in lock.get("files", {}) if project.exists(path)),
                  "Shared files:    " + shared_summary(plan),
                  "Left in place:   the project map, the board, the logs, the lessons and every other record"]
    return plan


def carry_out(project, plan, first=False):
    """Write what a plan holds. Refuses first if anything it would write holds an unsaved change.

    `first` is for an update or a removal of a deployment that was never committed: all it rewrites is
    what the script itself wrote and the team's own entries in the shared files, so there is no commit
    to keep them for, and the refusal would only force a commit of a half-finished deployment.
    """
    writes = plan.writes()
    unsaved = [] if first else project.unsaved([path for _, path, _ in writes])
    if unsaved:
        raise Refused("these files hold changes that are not committed, and the script would write them: %s. Commit "
                      "or discard the changes first. Nothing is changed" % ", ".join(unsaved))
    temporary = []
    try:
        for action, path, content in writes:
            if content is None:
                continue
            target = project.root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            partial = target.with_name(target.name + ".team-deploy-tmp")
            partial.write_bytes(content)
            temporary.append((partial, target))
    except OSError as error:
        for partial, _ in temporary:
            partial.unlink(missing_ok=True)
        raise Refused("a file could not be written (%s). Nothing is changed" % error)
    for partial, target in temporary:
        os.replace(partial, target)
    for action, path, content in writes:
        if content is None:
            target = project.root / path
            target.unlink(missing_ok=True)
            folder = target.parent
            while folder != project.root and folder.is_dir() and not any(folder.iterdir()):
                folder.rmdir()
                folder = folder.parent


# ---------------------------------------------------------------------------
# the commands


def command_plan(project, options):
    try:
        if project.lock() is None:
            plan, _ = plan_install(project, release_named(options.to))
        else:
            plan, _ = plan_update(project, release_named(options.to), options.migrate)
        unsaved = project.unsaved([path for _, path, _ in plan.writes()])
        sys.stdout.write(plan.render())
        if unsaved:
            sys.stdout.write("It would be refused: these files hold changes that are not committed: %s\n" % ", ".join(unsaved))
    except Refused as refusal:
        sys.stdout.write("It would be refused: %s\n" % refusal)
    return 0


def after_words(project, release, pmap):
    todo, absent, missing = map_gaps(release, project, pmap)
    lines = []
    if todo:
        lines.append("Project map:     fields to fill: %s" % ", ".join(todo))
    if absent:
        lines.append("Project map:     fields to add by hand: %s" % ", ".join(absent))
    if missing:
        lines.append("Project map:     records that do not exist yet: %s" % ", ".join(missing))
    return lines


FIRST_NOTE = "note: this deployment was never committed, so its files were rewritten with no commit to return to"


def command_install(project, options):
    release = release_named(options.to)
    plan, pmap = plan_install(project, release)
    carry_out(project, plan)
    lines = plan.lines + after_words(project, release, project.map() or pmap)
    lines += ["note: " + note for note in plan.notes]
    lines.append("Nothing is committed. Complete %s with the author, run `status`, then commit." % MAP)
    sys.stdout.write("\n".join(lines) + "\n")
    return 0


def command_update(project, options):
    release = release_named(options.to)
    plan, pmap = plan_update(project, release, options.migrate)
    first = project.never_committed(LOCK)
    carry_out(project, plan, first)
    lines = plan.lines + [FIRST_NOTE] * first + ["Nothing is committed. Run `status`, then commit."]
    if plan.notes:
        lines += ["", "The migration notes of this update:", ""] + plan.notes
    sys.stdout.write("\n".join(lines) + "\n")
    return 0


def command_remove(project, options):
    plan = plan_remove(project)
    first = project.never_committed(LOCK)
    carry_out(project, plan, first)
    sys.stdout.write("\n".join(plan.lines + [FIRST_NOTE] * first + ["Nothing is committed."]) + "\n")
    return 0


def command_status(project, options):
    lock = project.lock()
    if lock is None:
        sys.stdout.write("The team is not deployed in %s: there is no %s.\nstatus:          not deployed\n" % (project.root, LOCK))
        return 2
    differences = []
    found = releases()
    newest = found[-1] if found else None
    lines = ["Team version:    deployed %s (%s, %s); newest release %s"
             % (lock.get("team_version"), lock.get("source_tag"), str(lock.get("source_commit", ""))[:7],
                newest[1:] if newest else "none")]
    edited, missing = edited_by_hand(project, lock)
    differences += ["edited by hand: " + path for path in edited] + ["missing: " + path for path in missing]
    lines.append("Team's files:    %d, of which %d edited by hand and %d missing"
                 % (len(lock.get("files", {})), len(edited), len(missing)))
    shared = []
    try:
        if not project.exists(SETTINGS):
            shared.append("%s is missing" % SETTINGS)
        else:
            shared += ["%s no longer holds %s" % (SETTINGS, entry)
                       for entry in Settings(project.text(SETTINGS)).gone(lock.get("settings_entries"))]
        block = block_of(project.text(CLAUDE_MD), BLOCK, CLAUDE_MD)
        if block is None:
            shared.append("%s no longer holds the team's block" % CLAUDE_MD)
        elif checksum(block.encode("utf-8")) != lock.get("claude_md_block"):
            shared.append("the team's block in %s was changed" % CLAUDE_MD)
    except Refused as refusal:
        shared.append(str(refusal))
    pmap = None
    gaps = []
    try:
        pmap = project.map()
        if pmap is None:
            differences.append("missing: " + MAP)
        else:
            release = Release(lock["source_tag"]) if lock.get("source_tag") in found else None
            owners = block_of(project.text(CODEOWNERS), OWNERS, CODEOWNERS)
            if pmap.get("github_identity") == "machine":
                if release is None:
                    shared.append("the code owners cannot be checked: the release %s is not in the team repository"
                                  % lock.get("source_tag"))
                elif owners is None:
                    shared.append("%s holds no block of the team, and the mode is `machine`: run `update`" % CODEOWNERS)
                elif owners != owners_block(release, pmap):
                    shared.append("the block in %s no longer matches `reserved`: run `update`" % CODEOWNERS)
            elif owners is not None:
                shared.append("%s holds the team's block, and the mode is `single`: run `update`" % CODEOWNERS)
            recorded = lock.get("settings_entries") or no_entries()
            sandbox, rules = sandbox_settings(pmap, lock.get("files", {}), project.root)
            if recorded.get("settings", {}).get("sandbox") != sandbox or \
                    [rule for rule in recorded.get("deny", []) if rule.startswith(("Read(", "Edit("))] != rules:
                shared.append("the sandbox settings no longer match `sandbox` and `sealed` in %s: run `update`" % MAP)
            if release is not None:
                wanted = [entry for entries in fragment_of(release, project.root).get("hooks", {}).values() for entry in entries]
                if any(item["entry"] not in wanted for item in recorded.get("hooks", [])):
                    shared.append("the hook entries name another main folder than %s: run `update`" % main_folder(project.root))
                todo, absent, lacking = map_gaps(release, project, pmap)
                gaps += ["fields to fill: " + ", ".join(todo)] if todo else []
                gaps += ["fields to add by hand: " + ", ".join(absent)] if absent else []
                gaps += ["records that do not exist: " + ", ".join(lacking)] if lacking else []
    except Refused as refusal:
        differences.append(str(refusal))
    differences += shared
    lines.append("Shared files:    %s" % ("; ".join(shared) or "the team's entries and blocks are in place"))
    lines.append("Project map:     %s" % ("; ".join(gaps) or "complete"))
    if git(project.root, "check-ignore", "-q", ".scratch/x", check=False) is None:
        lines.append("note: `.scratch/` is not ignored by git here. Add it to .gitignore: the roles keep trial outputs there")
    if git(project.root, "check-ignore", "-q", ".claude/worktrees/x", check=False) is None:
        lines.append("note: `.claude/worktrees/` is not ignored by git here. Add it to .gitignore: Claude Code makes a "
                     "worker's worktree there, and `git add -A` in this folder would put it into a commit as a link")
    lines += main_folder_notes(project, pmap)
    try:
        local = json.loads(project.text(".claude/settings.local.json") or "{}").get("env") or {}
    except (ValueError, AttributeError):
        local = {}
    for name, value in ((lock.get("settings_entries") or {}).get("env") or {}).items():
        if isinstance(local, dict) and name in local and local[name] != value:
            lines.append("note: .claude/settings.local.json sets %s to %s in this folder, and wins over the team's %s"
                         % (name, json.dumps(local[name]), json.dumps(value)))
    for pattern in unignored_sealed(project, pmap):
        lines.append("note: the sealed path %s is not ignored by git. Add it to .gitignore: held-out data stays "
                     "out of git, where the sandbox cannot close it" % pattern)
    for difference in differences:
        lines.append("  difference: " + difference)
    said = "no difference" if not differences else "%d differences" % len(differences)
    lines.append("status:          %s%s" % (said, "; the project map has gaps" if gaps else ""))
    sys.stdout.write("\n".join(lines) + "\n")
    return 2 if differences else 0


COMMANDS = {"plan": command_plan, "install": command_install, "status": command_status,
            "update": command_update, "remove": command_remove}


def parser():
    parse = argparse.ArgumentParser(prog="deploy.py", description="Deploys the Engineering Experiment Team into a project.")
    parse.add_argument("command", choices=sorted(COMMANDS))
    parse.add_argument("--project", required=True, metavar="PATH", help="the top folder of the project's repository")
    parse.add_argument("--to", metavar="TAG", help="the release to install or update to; the newest one otherwise")
    parse.add_argument("--migrate", action="store_true", help="with update: cross a major version, after reading its note")
    return parse


def main(arguments):
    options = parser().parse_args(arguments)
    if options.to and options.command not in ("plan", "install", "update"):
        sys.stderr.write("[team deploy] --to goes with install, update and plan\n")
        return 1
    if options.migrate and options.command not in ("plan", "update"):
        sys.stderr.write("[team deploy] --migrate goes with update\n")
        return 1
    try:
        return COMMANDS[options.command](Project(options.project), options)
    except Refused as refusal:
        sys.stderr.write("[team deploy] refused: %s\n" % refusal)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
