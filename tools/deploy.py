#!/usr/bin/env python3
"""Makes a project ready for the Engineering Experiment Team as a plugin; and puts the team into a project as files of it, and
checks, updates or removes that copy.

    deploy.py setup   --project <path>                 the project's own files for the plugin: none of the team's is among them
    deploy.py switch  --project <path> --to <tag>      the release that the project's sessions load
    deploy.py bridge  --project <path> [--show]        a project that holds the team's files, over to the plugin
    deploy.py plan    --project <path> [--to <tag>] [--migrate]
    deploy.py install --project <path> [--to <tag>]
    deploy.py status  --project <path>
    deploy.py update  --project <path> [--to <tag>] [--migrate]
    deploy.py remove  --project <path>

`setup` and `switch` are for a project whose sessions load the team as a plugin (docs/plugin.md, Section 3), and `bridge`
brings one there that holds the team's files (its Section 7). They take what they write from the release that this script
lies in. The other commands are for a project that holds the team's files itself
(docs/deployment.md): they read them from a release tag in git, never from the working folder. The script is not copied into
a project. It never commits, never pushes and never uses the network.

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


# The texts of the roles and the skills are written for the plugin, where a tool is `eet role` and a skill has the plugin's name
# in front. A project that holds the team's files itself has neither: there the same texts name the files, and the bare names.
ONLY_IN_THE_PLUGIN = (
    "If the shell does not find `eet`, the team's plugin is not loaded in this session, and none of the team's guards are here "
    "either: stop, change nothing, and tell the author to open the session again through the team, with `team-status resume <slot>` "
    "in a terminal or from the project's team environment in the app.\n\n")
OTHER_WORDS = (
    ("Everything in the team's plugin, and the project map",
     "Everything under `.claude/agents/`, `.claude/skills/team-*`, `.claude/hooks/team/` and `.claude/team/`, the project map and the lock"),
    ("In the app, never name `cwd`: the session would have neither the team's environment nor its guards. Start it with `use_worktree: true`: "
     "it then has a worktree of its own, the environment of your session, and the team with it. Where the project's main folder is not "
     "trusted in the app, the app makes no worktree and starts it in your folder without a question; it cannot set its role there, and the "
     "author opens the main folder in the app once and trusts it. "
     "For a worktree that is there already, start it with `use_worktree: false`: it stands in your folder and has the environment of "
     "your session. It begins with `cd <worktree> && eet role set <role> <task>`, and puts `cd <worktree> &&` before every later shell command "
     "as well, since the app sets its shell back to your folder. ", ""),
)


def as_tracked(text):
    """A text of a role or a skill as a project holds it that has the team's files in it."""
    text = text.replace(ONLY_IN_THE_PLUGIN, "")
    for plugin, tracked in OTHER_WORDS:
        text = text.replace(plugin, tracked)
    text = re.sub(r"`agents/([^`/]+\.md)` in the team's plugin", r"`.claude/agents/\1`", text)
    text = re.sub(r"(?<![\w:/.-])eet (role|bus|check|deliver)\b", r"python3 .claude/team/\1.py", text)
    return re.sub(r"(?<![\w-])eet:(?=[a-z<])", "", text)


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
            elif name in ("tools/authorlib.py", "tools/bus.py", "tools/installed.py", "tools/check.py", "tools/deliver.py", "tools/delivery.py", "tools/role.py", "tools/slots.py",
                          "tools/teamlib.py", "VERSION"):
                target = ".claude/team/" + base
            else:
                continue
            files[target] = self.read(name)
            if target.endswith(".md"):
                files[target] = as_tracked(files[target].decode("utf-8")).encode("utf-8")
        return files

    def migration_notes(self, deployed):
        """The migration notes that lead from a deployed version across a major version to this release."""
        found = []
        for name in self.names:
            match = re.fullmatch(r"migrations/(\d+)\.(\d+)\.(\d+)-to-(\d+)\.(\d+)\.(\d+)\.md", name)
            if match and deployed[0] < int(match.group(4)) <= self.version[0]:
                found.append((tuple(int(part) for part in match.groups()[3:]), name))
        return [name for _, name in sorted(found)]


class OwnFiles:
    """The release that this script lies in, read from its folder: an installed release is one, and holds no git."""

    def __init__(self):
        self.version = tuple(int(part) for part in (TEAM / "VERSION").read_text(encoding="utf-8").strip().split("."))

    def read(self, name):
        return (TEAM / name).read_bytes()

    def text(self, name):
        return self.read(name).decode("utf-8")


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
                missing.append("the setting %s: %s" % (key, json.dumps(value)))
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
    """The sealed patterns inside the project whose folder git does not ignore (docs/protection.md, Section 5, rule 2)."""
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


def deny_rules(pmap, root):
    """The deny rules that close the map's sealed paths to Claude Code's own tools, and to the shell commands that it
    recognises (docs/protection.md, Section 5, rule 2; docs/deployment.md, Section 6).

    A path inside the project is written for the session's own worktree, for the main folder and for the worktrees
    under `.claude/worktrees`.
    """
    sealed = []
    for given in pmap.get("sealed", []):
        pattern = str(given).rstrip("/")
        pattern = pattern if outside(pattern) else pattern.lstrip("/")
        if str(given).strip() and not pattern:
            pattern = "/"
        if pattern and pattern not in sealed:
            sealed.append(pattern)
    for pattern in sealed:
        cut = min([pattern.index(char) for char in "*?[" if char in pattern] or [len(pattern)])
        start = pattern if cut == len(pattern) else pattern[:cut].rsplit("/", 1)[0] if "/" in pattern[:cut] else ""
        if start in ("", "~", "/"):
            raise Refused("the sealed pattern %r of %s begins with a wildcard, or names a folder as wide as the home "
                          "folder or the computer, so it does not tell which folder to close. Name the folder first, as "
                          "in data/test/**. Nothing is changed" % (pattern, MAP))

    def rule(pattern):
        """A permission rule takes `//` for a full path, `~/` for the home folder, `./` for the project."""
        return "Read(%s)" % ("/" + pattern if pattern.startswith("/") else pattern if outside(pattern) else "./" + pattern)

    return [rule(place) for pattern in sealed
            for place in ([pattern] if outside(pattern) else [pattern] + everywhere(root, pattern)[1:])]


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
            absent.append(key + (" (the field `away` is not read any more: this is its name now)"
                                 if key == "autopilot" and "away" in pmap else ""))
        elif isinstance(value, dict) and key in ("paths", "writes", "reserved", "commands", "compute") \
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
    rules = deny_rules(pmap, project.root)
    if rules:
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
    import installed
    link = installed.project_place(main_folder(project.root)) / installed.LINK
    if link.is_symlink():
        raise Refused("this project loads the team as a plugin, in the release %s, and does not hold its files as well. To go back to the "
                      "files, close the team's sessions and take the link away first: %s" % (installed.chosen(main_folder(project.root)), link))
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
    if is_bridged(lock):
        raise Refused("this project loads the team as a plugin, and an update would put the team's files back beside it. `switch` puts it on "
                      "another release, and `bridge` of that release renews the checks that GitHub runs. Nothing is changed")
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
    own_account = is_bridged(lock) and (project.map() or {}).get("github_identity") == "machine"
    for path, markers in ((CLAUDE_MD, BLOCK), (CODEOWNERS, OWNERS)):
        if path == CODEOWNERS and own_account:
            plan.notes.append("the code owners stay: GitHub holds the team's account to them. Nothing writes them from `reserved` any more, so "
                              "a change of `reserved` is made in both by hand")
            continue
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
# a project whose sessions load the team as a plugin (docs/plugin.md, Section 3)

PROJECT_CHECKS = ["project-tests", "project-integrity"]


def here_as_plugin(project):
    """Refuse a project that holds the team's files itself: with the plugin beside them every hook would run twice."""
    import teamlib
    project.lock()  # one that cannot be read is said as such
    if teamlib.holds_the_team(project.root):
        raise Refused("%s holds the team's files itself, and the plugin does not run beside them. A project like this is brought over with "
                      "`bridge` first, and its main folder then gets the merged state (docs/plugin.md, Section 7). Nothing is changed"
                      % (teamlib.tracked_installation(project.root) or project.root))


# --- the bridge: a project that holds the team's files, over to the plugin (docs/plugin.md, Section 7)

def is_bridged(lock):
    return isinstance(lock, dict) and lock.get("bridge") is True


def the_installed_release():
    """The release that this script lies in, as its installation recorded it. Its files go into a project, so it must be one that
    was published and is whole, and no working folder."""
    import installed
    number = version_text(OwnFiles().version)
    try:
        if TEAM != installed.version_folder(number).resolve():
            raise installed.Missing("%s is no installed release" % TEAM)
        return OwnFiles(), installed.manifest(installed.usable(number))
    except installed.Missing as why:
        raise Refused("`bridge` runs from an installed release (docs/plugin.md, Section 2): %s. Nothing is changed" % why)


def files_for_github():
    """The files that a bridged project keeps, of the release that this script lies in: path mapped to content."""
    import teamlib
    files = {".claude/team/" + name: (TEAM / "tools" / name).read_bytes() for name in teamlib.FOR_GITHUB}
    files.update({".github/workflows/" + path.name: path.read_bytes() for path in sorted((TEAM / "ci").glob("team-ci*.yml"))})
    return files


def settings_over_the_bridge(plan, project, pmap, lock):
    """The settings without the team's hooks, variables and settings. The deny rules on the sealed paths stay where they are, as
    the project's own from now on: the lock names none of them any more."""
    entries, rules = lock.get("settings_entries") or no_entries(), deny_rules(pmap, project.root)
    settings = Settings(project.text(SETTINGS))
    settings.take_out(dict(entries, deny=[rule for rule in entries.get("deny", []) if rule not in rules]))
    if rules:
        settings.add({"permissions": {"deny": rules}})
    text = settings.render(created_by_script="file" in entries.get("created", []) or not settings.existed)
    if text is not None and ".claude/hooks/team/" in text:
        raise Refused("%s names the team's hooks in entries that the lock does not hold, so they were put there or changed by hand. Take them "
                      "out first: an entry whose file is gone would stop every tool call. Nothing is changed" % SETTINGS)
    if text == project.text(SETTINGS):
        plan.add("keep", SETTINGS, "nothing of the team's is in it; %d deny rules for the sealed paths" % len(rules))
    elif text is None:
        plan.add("delete", SETTINGS, "the script made it, and nothing else is in it")
    else:
        plan.add("merge" if settings.existed else "create", SETTINGS, "the team's hooks and settings leave; %d deny rules for the sealed paths "
                 "stay, the project's own from now on" % len(rules), text.encode("utf-8"))


def owners_over_the_bridge(plan, project, release, pmap):
    """The code owners of the reserved paths. Where the team works under an account of its own, GitHub holds it to them, and
    no hook does that in its place: they stay. With one account they say nothing."""
    current = project.text(CODEOWNERS)
    if pmap.get("github_identity") == "machine":
        new = put_block(current, owners_block(release, pmap), OWNERS, CODEOWNERS)
        if new == current:
            plan.add("keep", CODEOWNERS, "the code owners stay: GitHub holds the team's account to them")
        else:
            plan.add("merge" if current is not None else "create", CODEOWNERS, "the code owners stay: GitHub holds the team's account to them",
                     new.encode("utf-8"))
    elif current is not None and span(current, OWNERS, CODEOWNERS):
        new = drop_block(current, OWNERS, CODEOWNERS)
        plan.add("merge" if new is not None else "delete", CODEOWNERS, "single-account mode: the team's block is taken out",
                 None if new is None else new.encode("utf-8"))


def who_names_what_leaves(project, pmap, leaving):
    """The project's own files that name one that leaves. The records say what was, and are not asked."""
    names = sorted(path for path in leaving if path.startswith((".claude/team/", ".claude/hooks/team/", ".github/")))
    if not names:
        return []
    records = {"team"} | {str(path).split("/", 1)[0] for key, path in (pmap.get("paths") or {}).items() if key in ("plan", "decision_log", "archive")}
    found = git(project.root, "grep", "-l", "-z", "-F", *[part for name in names for part in ("-e", name)], check=False) or b""
    return [name for name in found.decode("utf-8").split("\0") if name and name not in leaving and name not in (SETTINGS, CLAUDE_MD)
            and name.split("/", 1)[0] not in records and not name.startswith((".claude/team/", ".github/workflows/team-ci"))]


def plan_bridge(project, release, source):
    """A project that holds the team's files, over to the plugin; or one that is there already, with the checks of this release."""
    import teamlib
    lock, pmap = project.lock(), project.map()
    if lock is None:
        raise Refused("the team's files are not deployed here: there is no %s, so there is nothing to bring over. A project that begins "
                      "with the plugin takes `setup`" % LOCK)
    if pmap is None:
        raise Refused("%s is missing. Restore it from git; nothing is changed" % MAP)
    edited, _ = edited_by_hand(project, lock)
    if edited:
        raise Refused("these files of the team were edited by hand, so nothing is changed: %s. Restore them from git, and bring the change to "
                      "the team repository" % ", ".join(edited))
    number, deployed = version_text(release.version), tuple(int(part) for part in str(lock.get("team_version", "0.0.0")).split("."))
    if deployed > release.version or deployed[0] != release.version[0]:
        raise Refused("the project holds the release %s of the team, and this is %s. The bridge leads to the same release or a later one, and "
                      "across no major version: `update` goes first. Nothing is changed" % (version_text(deployed), number))
    if teamlib.record_format(project.root) != teamlib.RECORD_FORMAT:
        raise Refused("the project's records have the form %s, and the release %s reads the form %d. Nothing is changed"
                      % (teamlib.record_format(project.root), number, teamlib.RECORD_FORMAT))
    plan, files = Plan("bring %s over to the plugin, release %s" % (project.root, number)), files_for_github()
    for path, data in files.items():
        current = project.read(path)
        plan.add("create" if current is None else "keep" if current == data else "replace", path, "GitHub's checks run it", data)
    leaving = [path for path in sorted(lock.get("files", {})) if path not in files and project.exists(path)]
    for path in leaving:
        plan.add("delete", path, "the plugin has it")
    left = [path for path in teamlib.came_back(project.root) if path not in leaving and path != SETTINGS]  # the settings are looked at below
    if left:
        raise Refused("%s here, and the lock does not name %s. The team's files leave together, and what loads the team beside the plugin runs "
                      "every hook twice: take %s out first. Nothing is changed"
                      % (", ".join(left[:6]) + (" and %d more are" % (len(left) - 6) if len(left) > 6 else " are" if len(left) > 1 else " is"),
                         *(("them", "them") if len(left) > 1 else ("it", "it"))))
    settings_over_the_bridge(plan, project, pmap, lock)
    current = project.text(CLAUDE_MD)
    if current is not None and span(current, BLOCK, CLAUDE_MD):
        new = drop_block(current, BLOCK, CLAUDE_MD)
        plan.add("merge" if new is not None else "delete", CLAUDE_MD, "the team's block is taken out", None if new is None else new.encode("utf-8"))
    owners_over_the_bridge(plan, project, release, pmap)
    new = {"bridge": True, "team_version": number, "source_tag": source["tag"], "source_commit": source["commit"],
           "deployed_on": datetime.date.today().isoformat(), "files": {path: checksum(data) for path, data in sorted(files.items())},
           "settings_entries": no_entries(), "claude_md_block": ""}
    same = is_bridged(lock) and dict(new, deployed_on=lock.get("deployed_on")) == lock
    plan.add("keep" if same else "replace", LOCK, "it names what stays, and that this is a bridge", None if same else lock_bytes(new))
    named = who_names_what_leaves(project, pmap, leaving)
    if named:
        plan.notes.append("these files of the project name a file that leaves: %s" % ", ".join(named[:8] + ["and %d more" % (len(named) - 8)] * (len(named) > 8)))
    plan.lines = ["Command:         bridge",
                  "Team version:    %s, to the plugin of %s" % (lock.get("team_version"), number),
                  "Team's files:    %d leave, %d stay for GitHub's checks" % (len(leaving), len(files)),
                  "Shared files:    " + shared_summary(plan)]
    return plan


def command_bridge(project, options):
    release, source = the_installed_release()
    plan = plan_bridge(project, release, source)
    if options.show:
        sys.stdout.write(plan.render())
        return 0
    carry_out(project, plan)
    main, number = main_folder(project.root), version_text(release.version)
    sys.stdout.write("\n".join(plan.lines + ["note: " + note for note in plan.notes + ignored_notes(project)] + [
        "Nothing is committed. Then, in this order:",
        "  1. Commit it, and open a pull request whose title begins with \"Team: \".",
        "  2. Before it is merged, close every session of Claude Code in the project, the author's own as well: a session whose hook",
        "     files are gone has its tool calls stopped.",
        "  3. Merge it, and bring the main folder up to date: git -C %s pull --ff-only" % shlex.quote(str(main)),
        "  4. Put the project on this release: python3 %s switch --project %s --to v%s" % (shlex.quote(str(TEAM / "tools/deploy.py")),
                                                                                             shlex.quote(str(main)), number),
        "  5. Each open branch merges the default branch before the team goes on in it."]) + "\n")
    return 0


def map_for_the_plugin(release, project):
    """The drafted map, without what only a project with the team's files has: its lock, and the checks of the team in GitHub."""
    import teamlib
    data, notes = draft_map(release, project)
    data = dict({"record_format": teamlib.RECORD_FORMAT}, **data)
    data["guarded"] = [path for path in data["guarded"] if path != LOCK]
    data["delivery"]["checks"] = list(PROJECT_CHECKS)
    data["reserved"]["R1"].insert(2, "ci/**")  # what decides whether a pull request passes is the author's to merge
    return data, notes


def checks_of_the_project(release, pmap):
    """The checks that the project owns from now on: its workflow, and the integrity check with its one configuration. They name
    nothing of the team, and a project may take them out again (docs/project-ci.md)."""
    files = {name: release.read("templates/project-ci/" + name) for name in
             (".github/workflows/project-ci.yml", "ci/integrity.py", "ci/integrity.json")}
    branch = str(pmap.get("default_branch") or "main")
    workflow = files[".github/workflows/project-ci.yml"].decode("utf-8")
    files[".github/workflows/project-ci.yml"] = workflow.replace("branches: [main]", "branches: [%s]" % json.dumps(branch) if branch != "main" else
                                                                 "branches: [main]").encode("utf-8")
    return files


def plan_setup(project, release):
    here_as_plugin(project)
    plan = Plan("set up %s for the plugin, release %s" % (project.root, version_text(release.version)))
    pmap = project.map()
    if pmap is None:
        pmap, found = map_for_the_plugin(release, project)
        todo, _, _ = map_gaps(release, project, pmap)
        plan.add("create", MAP, "drafted: %d fields to fill" % len(todo), (json.dumps(pmap, indent=2) + "\n").encode("utf-8"))
        plan.notes.extend(found)
    else:
        plan.add("keep", MAP, "the project's own")
    for path, data in sorted(dict(project_files(release, project, pmap), **checks_of_the_project(release, pmap)).items()):
        if os.path.lexists(project.root / path):
            plan.add("keep", path, "the project's own")
        else:
            plan.add("create", path, "from the template", data)
    if any(action == "create" and path.endswith("project-ci.yml") for action, path, _, _ in plan.actions):
        plan.notes.append(".github/workflows/project-ci.yml names no test command yet, and `project-tests` fails until it does. The two checks "
                          "can be required by GitHub once both have reported on a pull request")
        if is_bridged(project.lock()):
            plan.notes.append("this project still has the team's checks: `tests`, `team-check` and `review-gate` stay required until the project's "
                              "own two report. In %s the author then puts these two under `delivery.checks`, and `ci/**` under `reserved.R1`" % MAP)
    rules = deny_rules(pmap, project.root)
    if rules:
        settings = Settings(project.text(SETTINGS))
        added = settings.add({"permissions": {"deny": rules}})["deny"]
        if added:
            plan.add("merge" if project.exists(SETTINGS) else "create", SETTINGS, "%d deny rules for the sealed paths, the project's own "
                     "from now on" % len(added), settings.render().encode("utf-8"))
        else:
            plan.add("keep", SETTINGS, "it closes the sealed paths")
    return plan, pmap


def ignored_notes(project):
    return ["`%s/` is not ignored by git here. Add it to .gitignore: %s" % (folder, why) for folder, why in (
        (".scratch", "the roles keep trial outputs there"), (".claude/worktrees", "the worktrees of sessions and workers lie there"))
            if git(project.root, "check-ignore", "-q", folder + "/x", check=False) is None]


def put_on(project, tag):
    """The project on an installed release, or why not. A copy of this script that is no installed release puts it on none."""
    import installed
    try:
        said = installed.switch(project.root, tag)
    except installed.Missing as why:
        raise Refused(str(why))
    folder = installed.version_folder(installed.chosen(main_folder(project.root)))
    return said + "".join(" `%s` in a terminal is now the one of this release." % name for name in installed.links(folder))


def how_to_start(project):
    import installed
    main = main_folder(project.root)
    link = installed.project_place(main) / installed.LINK
    return ["In a terminal:   team-status cli-start %s" % shlex.quote(str(main)),
            "In the app:      open %s once and trust it, also where the environment is made for another folder:" % main,
            "                 for a project whose main folder is not trusted the app makes no worktree, and a new role lands in",
            "                 the folder of the session that started it.",
            "                 Then an environment for that folder, with a worktree for each session and these variables, and every",
            "                 session of the team started in it:",
            "                   CLAUDE_CODE_PLUGIN_DIRS=%s" % link,
            "                   CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=0",
            "                   CLAUDE_CODE_DISABLE_AUTO_MEMORY=1"]


def command_setup(project, options):
    import installed
    release = OwnFiles()
    plan, pmap = plan_setup(project, release)
    carry_out(project, plan)
    number = version_text(release.version)
    lines = ["Command:         setup",
             "Team version:    %s, as a plugin: none of the team's files is in the project" % number,
             "Project files:   %d created, %d kept as they are" % (plan.count("create"), plan.count("keep"))]
    lines += ["  %-7s %s" % (action, path) for action, path, _, _ in plan.actions if action in ("create", "merge")]
    lines += after_words(project, release, project.map() or pmap)
    if TEAM == installed.version_folder(number).resolve():
        chosen = installed.chosen(main_folder(project.root))
        lines.append("Release:         %s" % (put_on(project, number) if chosen in (None, number) else
                                              "%s, as before. `deploy.py switch` changes it" % chosen))
        lines += how_to_start(project)
    else:
        lines.append("Release:         none: %s is no installed release, so the project was put on none" % TEAM)
    lines += ["note: " + note for note in plan.notes + ignored_notes(project)]
    lines.append("Nothing is committed. Complete %s with the author, run `setup` once more, which adds what follows from it, then commit." % MAP)
    sys.stdout.write("\n".join(lines) + "\n")
    return 0


def command_switch(project, options):
    if not options.to:
        raise Refused("`switch` names the release: --to v<number>.<number>.<number>")
    import installed
    here_as_plugin(project)
    first = installed.chosen(main_folder(project.root)) is None
    sys.stdout.write("\n".join([put_on(project, options.to)] + (how_to_start(project) if first else [])) + "\n")
    return 0


def of_the_bridge(project, lock, pmap):
    """What `status` says of a bridge: (its lines, what is not as it should be)."""
    import teamlib
    edited, missing = edited_by_hand(project, lock)
    wrong = ["edited by hand: " + path for path in edited] + ["missing: " + path for path in missing]
    wrong += ["the team's own file is here again, beside the plugin: " + path for path in teamlib.came_back(project.root)]
    if block_of(project.text(CLAUDE_MD), BLOCK, CLAUDE_MD) is not None:
        wrong.append("%s holds the team's block again: run `bridge`" % CLAUDE_MD)
    if pmap.get("github_identity") == "machine" and block_of(project.text(CODEOWNERS), OWNERS, CODEOWNERS) != owners_block(OwnFiles(), pmap):
        wrong.append("the block in %s does not match `reserved`: run `bridge`" % CODEOWNERS)
    return ["GitHub's checks: of %s, %d files" % (lock.get("team_version"), len(lock.get("files", {})))], wrong


def status_of_the_plugin(project, lock=None):
    """`status` for a project whose sessions load the plugin. `lock` is that of a bridge."""
    import installed
    pmap, chosen = project.map(), installed.chosen(main_folder(project.root))
    todo, absent, missing = map_gaps(OwnFiles(), project, pmap)
    settings, again = Settings(project.text(SETTINGS)), "bridge" if lock else "setup"
    open_ones = settings.gone(dict(no_entries(), deny=deny_rules(pmap, project.root)))
    bridge, wrong = of_the_bridge(project, lock, pmap) if lock else ([], [])
    lines = ["Team version:    %s, as a plugin" % (chosen or ("none chosen: run `switch` once the main folder has the merged bridge" if lock else
                                                             "none chosen: run `setup` or `switch`"))] + bridge
    lines += ["Project map:     %s" % ("; ".join(["fields to fill: " + ", ".join(todo)] * bool(todo) + ["records that do not exist: " + ", ".join(missing)] * bool(missing)) or "complete")]
    lines += ["  difference: %s no longer holds %s: run `%s`" % (SETTINGS, rule, again) for rule in open_ones]
    lines += ["  difference: " + one for one in wrong]
    open_ones += wrong
    try:
        installed.usable(chosen) if chosen else None
    except installed.Missing as why:
        open_ones.append(str(why))
        lines.append("  difference: %s" % why)
    lines += ["note: " + note for note in ignored_notes(project)]
    lines.append("status:          %s" % ("%d differences" % len(open_ones) if open_ones else "no difference"))
    sys.stdout.write("\n".join(lines) + "\n")
    return 2 if open_ones or not chosen and not lock else 0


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
    sys.stdout.write("\n".join(plan.lines + ["note: " + note for note in plan.notes] + [FIRST_NOTE] * first + ["Nothing is committed."]) + "\n")
    return 0


def command_status(project, options):
    lock = project.lock()
    if is_bridged(lock) and project.map() is not None:
        return status_of_the_plugin(project, lock)
    if lock is None and project.map() is not None:
        import teamlib
        if not teamlib.tracked_installation(project.root):
            return status_of_the_plugin(project)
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
    own_sandbox = False
    try:
        if not project.exists(SETTINGS):
            shared.append("%s is missing" % SETTINGS)
        else:
            settings = Settings(project.text(SETTINGS))
            shared += ["%s no longer holds %s" % (SETTINGS, entry) for entry in settings.gone(lock.get("settings_entries"))]
            box = settings.data.get("sandbox")
            own_sandbox = isinstance(box, dict) and box.get("enabled") is True and \
                "sandbox" not in (lock.get("settings_entries") or {}).get("settings", {})  # an earlier release wrote one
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
            if [rule for rule in recorded.get("deny", []) if rule.startswith(("Read(", "Edit("))] != deny_rules(pmap, project.root):
                shared.append("the deny rules no longer match `sealed` in %s: run `update`" % MAP)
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
    if pmap is not None and "sandbox" in pmap:
        lines.append("note: `sandbox` in %s has no effect any more. It can be taken out" % MAP)
    if own_sandbox:
        lines.append("note: %s turns Claude Code's sandbox on. That is the project's own setting: the team does not need it, "
                     "and git, the network and other work of the roles meet what it refuses" % SETTINGS)
    for pattern in unignored_sealed(project, pmap):
        lines.append("note: the sealed path %s is not ignored by git. Add it to .gitignore: held-out data stays "
                     "out of git, where no rule closes it" % pattern)
    for difference in differences:
        lines.append("  difference: " + difference)
    said = "no difference" if not differences else "%d differences" % len(differences)
    lines.append("status:          %s%s" % (said, "; the project map has gaps" if gaps else ""))
    sys.stdout.write("\n".join(lines) + "\n")
    return 2 if differences else 0


COMMANDS = {"plan": command_plan, "install": command_install, "status": command_status,
            "update": command_update, "remove": command_remove, "setup": command_setup, "switch": command_switch,
            "bridge": command_bridge}


def parser():
    parse = argparse.ArgumentParser(prog="deploy.py", description="Deploys the Engineering Experiment Team into a project.")
    parse.add_argument("command", choices=sorted(COMMANDS))
    parse.add_argument("--project", required=True, metavar="PATH", help="the top folder of the project's repository")
    parse.add_argument("--to", metavar="TAG", help="the release to install, update or switch to; for the first two the newest one otherwise")
    parse.add_argument("--show", action="store_true", help="with bridge: say what it would do, and write nothing")
    parse.add_argument("--migrate", action="store_true", help="with update: cross a major version, after reading its note")
    return parse


def main(arguments):
    options = parser().parse_args(arguments)
    if options.to and options.command not in ("plan", "install", "update", "switch"):
        sys.stderr.write("[team deploy] --to goes with install, update, switch and plan\n")
        return 1
    if options.migrate and options.command not in ("plan", "update"):
        sys.stderr.write("[team deploy] --migrate goes with update\n")
        return 1
    if options.show and options.command != "bridge":
        sys.stderr.write("[team deploy] --show goes with bridge\n")
        return 1
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        return COMMANDS[options.command](Project(options.project), options)
    except Refused as refusal:
        sys.stderr.write("[team deploy] refused: %s\n" % refusal)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
