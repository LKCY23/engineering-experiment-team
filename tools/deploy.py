#!/usr/bin/env python3
"""Makes a project ready for the Engineering Experiment Team, puts it on a release, and says where it stands.

    deploy.py setup   --project <path>                 the project's own files: none of the team's is among them
    deploy.py switch  --project <path> --to <tag>      the release that the project's sessions load
    deploy.py status  --project <path>

The team is a plugin (docs/plugin.md). A project holds its records and its own checks, and nothing of the team's code. What
`setup` writes comes from the release that this script lies in, and is the project's own from then on. The script never commits,
never pushes and never uses the network.

A project that still holds the team's files, from a release before 0.26.0, is brought over with `deploy.py bridge` of the release
0.27.1 (docs/plugin.md, Section 7).

Exit codes: 0 done; 2 refused, or `status` found a difference; 1 a wrong call.
"""
from __future__ import annotations

import sys

if sys.version_info < (3, 12):
    sys.stderr.write("[team deploy] this needs Python 3.12 or later, and was started with %d.%d (%s)\n"
                     % (sys.version_info[0], sys.version_info[1], sys.executable))
    sys.exit(2)

sys.dont_write_bytecode = True  # a release is not changed once it is there, and this loads others of its tools

import argparse  # noqa: E402
import datetime  # noqa: E402
import fnmatch  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402
import shlex  # noqa: E402
import subprocess  # noqa: E402
from pathlib import Path  # noqa: E402

TEAM = Path(__file__).resolve().parents[1]
ROLES = ("coordinator", "developer", "experimenter", "reviewer", "mathematician", "librarian", "analyst")

MAP = "team/project.json"
MODELS = "team/models.json"
SETTINGS = ".claude/settings.json"
WORKFLOW = ".github/workflows/project-ci.yml"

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

def version_text(version):
    return "%d.%d.%d" % version

class OwnFiles:
    """The release that this script lies in, read from its folder: an installed release holds no git."""

    def __init__(self):
        self.version = tuple(int(part) for part in (TEAM / "VERSION").read_text(encoding="utf-8").strip().split("."))

    def read(self, name):
        return (TEAM / name).read_bytes()

    def text(self, name):
        return self.read(name).decode("utf-8")

# ---------------------------------------------------------------------------
# the project

class Project:
    def __init__(self, folder):
        self.root = Path(folder).resolve()
        if not self.root.is_dir():
            raise Refused("%s is not a folder" % folder)
        top = git(self.root, "rev-parse", "--show-toplevel", check=False)
        if top is None:
            raise Refused("%s is not a git repository" % self.root)
        if Path(top.decode().strip()).resolve() != self.root:
            raise Refused("--project must name the top folder of the repository, which is %s" % top.decode().strip())

    def exists(self, path):
        return (self.root / path).is_file()

    def read(self, path):
        return (self.root / path).read_bytes() if self.exists(path) else None

    def text(self, path):
        data = self.read(path)
        return None if data is None else data.decode("utf-8")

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

    def unsaved(self, paths):
        """Those of the paths that hold a change git has not committed, untracked files included."""
        paths = sorted(path for path in paths if (self.root / path).exists())
        if not paths:
            return []
        out = git(self.root, "status", "--porcelain", "-z", "--untracked-files=all", "--", *paths).decode("utf-8")
        return sorted({entry[3:] for entry in out.split("\0") if entry})

class Settings:
    """`.claude/settings.json`: only deny rules are added to it, and the rest keeps the order and the form it has."""

    def __init__(self, text):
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

    def lacks(self, rules):
        """Those of the deny rules that the file does not hold."""
        permissions = self.data.get("permissions")
        held = permissions.get("deny") if isinstance(permissions, dict) else None
        return [rule for rule in rules if rule not in (held if isinstance(held, list) else [])]

    def deny(self, rules):
        """Add the deny rules that are not there yet; returns them."""
        added = self.lacks(rules)
        if added:
            permissions = self.data.setdefault("permissions", {})
            held = permissions.setdefault("deny", []) if isinstance(permissions, dict) else None
            if not isinstance(held, list):
                raise Refused("`permissions` in %s does not have the form that Claude Code reads. Nothing is changed" % SETTINGS)
            held.extend(added)
        return added

    def render(self):
        return json.dumps(self.data, indent=self.indent, ensure_ascii=False) + self.end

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
    recognises (docs/protection.md, Section 5, rule 2).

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

def checks_of_the_project(release, pmap):
    """The checks that the project owns from now on: its workflow, and the integrity check with its one configuration. They name
    nothing of the team, and a project may take them out again (docs/project-ci.md)."""
    files = {name: release.read("templates/project-ci/" + name) for name in
             (WORKFLOW, "ci/integrity.py", "ci/integrity.json")}
    branch = str(pmap.get("default_branch") or "main")
    workflow = files[WORKFLOW].decode("utf-8")
    files[WORKFLOW] = workflow.replace("branches: [main]", "branches: [%s]" % json.dumps(branch) if branch != "main" else
                                                                 "branches: [main]").encode("utf-8")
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
    """Every path that `setup` would touch, with the action. Nothing is written before all of it is worked out."""

    def __init__(self):
        self.actions = []  # (action, path, content): create, merge or keep
        self.notes = []

    def add(self, action, path, content=None):
        self.actions.append((action, path, content))

    def writes(self):
        return [(path, content) for action, path, content in self.actions if action != "keep"]

    def count(self, action):
        return sum(1 for one, _, _ in self.actions if one == action)

def carry_out(project, plan):
    """Write what a plan holds. Refuses first if anything it would write holds an unsaved change."""
    writes = plan.writes()
    unsaved = project.unsaved([path for path, _ in writes])
    if unsaved:
        raise Refused("these files hold changes that are not committed, and the script would write them: %s. Commit "
                      "or discard the changes first. Nothing is changed" % ", ".join(unsaved))
    temporary = []
    try:
        for path, content in writes:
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

# ---------------------------------------------------------------------------
# the commands

def holds_no_file_of_the_team(project):
    """Refuse a project that still holds the team's own files: with the plugin beside them every hook would run twice."""
    import teamlib
    if teamlib.holds_the_team(project.root):
        raise Refused("%s. Its main folder then gets the merged state. Nothing is changed"
                      % teamlib.holds_them(teamlib.tracked_installation(project.root) or project.root))


def plan_setup(project, release):
    holds_no_file_of_the_team(project)
    plan, pmap = Plan(), project.map()
    if pmap is None:
        pmap, found = draft_map(release, project)
        plan.add("create", MAP, (json.dumps(pmap, indent=2) + "\n").encode("utf-8"))
        plan.notes.extend(found)
    else:
        plan.add("keep", MAP)
    for path, data in sorted(dict(project_files(release, project, pmap), **checks_of_the_project(release, pmap)).items()):
        plan.add("keep" if os.path.lexists(project.root / path) else "create", path, data)
    if ("create", WORKFLOW) in [(action, path) for action, path, _ in plan.actions]:
        plan.notes.append("%s names no test command yet, and `project-tests` fails until it does. The two checks can be required by GitHub once "
                          "both have reported on a pull request" % WORKFLOW)
    rules = deny_rules(pmap, project.root)
    if rules:
        settings = Settings(project.text(SETTINGS))
        if settings.deny(rules):
            plan.add("merge" if project.exists(SETTINGS) else "create", SETTINGS, settings.render().encode("utf-8"))
        else:
            plan.add("keep", SETTINGS)
    return plan, pmap

def ignored_notes(project):
    return ["`%s/` is not ignored by git here. Add it to .gitignore: %s" % (folder, why) for folder, why in (
        (".scratch", "the roles keep trial outputs there"), (".claude/worktrees", "the worktrees of sessions and workers lie there"))
            if git(project.root, "check-ignore", "-q", folder + "/x", check=False) is None]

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

def put_on(project, tag):
    """The project on an installed release, or why not. A copy of this script that is no installed release puts it on none."""
    import installed
    try:
        said = installed.switch(project.root, tag)
    except installed.Missing as why:
        raise Refused(str(why))
    folder = installed.version_folder(installed.chosen(main_folder(project.root)))
    said += "".join(" `%s` in a terminal is now the one of this release." % name for name in installed.links(folder))
    return " ".join([said] + installed.without_the_old_commands())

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
    lines += ["  %-7s %s" % (action, path) for action, path, _ in plan.actions if action != "keep"]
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
    holds_no_file_of_the_team(project)
    first = installed.chosen(main_folder(project.root)) is None
    sys.stdout.write("\n".join([put_on(project, options.to)] + (how_to_start(project) if first else [])) + "\n")
    return 0

def command_status(project, options):
    import installed
    import teamlib
    pmap, chosen = project.map(), installed.chosen(main_folder(project.root))
    holds_no_file_of_the_team(project)
    if pmap is None:
        sys.stdout.write("%s is no project of the team: there is no %s. `setup` begins one.\nstatus:          not set up\n" % (project.root, MAP))
        return 2
    todo, _, missing = map_gaps(OwnFiles(), project, pmap)
    differences = ["%s does not hold %s: run `setup`" % (SETTINGS, rule) for rule in Settings(project.text(SETTINGS)).lacks(deny_rules(pmap, project.root))]
    differences += ["one of the team's own files is here, beside the plugin: " + path for path in teamlib.came_back(project.root)]
    try:
        installed.usable(chosen) if chosen else None
    except installed.Missing as why:
        differences.append(str(why))
    gaps = ["fields to fill: " + ", ".join(todo)] * bool(todo) + ["records that do not exist: " + ", ".join(missing)] * bool(missing)
    lines = ["Team version:    %s" % ("%s, as a plugin" % chosen if chosen else "none chosen: run `setup` or `switch`"),
             "Project map:     %s" % ("; ".join(gaps) or "complete")]
    lines += ["  difference: " + one for one in differences]
    lines += ["note: " + note for note in ignored_notes(project)]
    lines += ["note: the sealed path %s is not ignored by git. Add it to .gitignore: held-out data stays out of git, where no rule closes it"
              % pattern for pattern in unignored_sealed(project, pmap)]
    if teamlib.bridged(project.root):
        lines.append("note: the workflows `team-ci*.yml`, `.claude/team/` and %s are left from the time when GitHub ran the team's checks. No session needs "
                     "them. They are taken out once GitHub requires the project's own checks alone (docs/plugin.md, Section 7)" % teamlib.LOCK_FILE)
    lines.append("status:          %s" % ("%d differences" % len(differences) if differences else "no difference"))
    sys.stdout.write("\n".join(lines) + "\n")
    return 2 if differences or not chosen else 0

COMMANDS = {"setup": command_setup, "switch": command_switch, "status": command_status}


def parser():
    parse = argparse.ArgumentParser(prog="deploy.py", description="Makes a project ready for the Engineering Experiment Team.")
    parse.add_argument("command", choices=sorted(COMMANDS))
    parse.add_argument("--project", required=True, metavar="PATH", help="the top folder of the project's repository")
    parse.add_argument("--to", metavar="TAG", help="with switch: the release")
    return parse


def main(arguments):
    options = parser().parse_args(arguments)
    if options.to and options.command != "switch":
        sys.stderr.write("[team deploy] --to goes with switch\n")
        return 1
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        return COMMANDS[options.command](Project(options.project), options)
    except Refused as refusal:
        sys.stderr.write("[team deploy] refused: %s\n" % refusal)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
