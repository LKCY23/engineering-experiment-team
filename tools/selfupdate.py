#!/usr/bin/env python3
"""Updates the team in a project to a release: the whole way, on the author's one command, `/team-update`.

    selfupdate.py --project <folder> --to <tag> [--show] [--migrate] [--no-merge]

It runs from the installed copy of the release that it updates to (tools/installed.py), so the newest release's own rules
do the work, whatever the project holds. It is started by the hook of the project that the author typed the command in,
and is not copied into a project. Order: what would change; a worktree on a branch of its own, beside the project's
folder; `deploy.py update`; the checks; commit, push, pull request; the delivery at exactly that commit once GitHub's checks
have passed; then, in the background, the main folder. It stops before the pull request where a check fails, where the map
needs the author, or where the release changes a record format.

A project that loads the team as a plugin holds none of its files, so nothing of it changes: the release is there already,
in a folder of its own, and the project is put on it (`installed.switch`), only while nobody holds a role in it.

Exit codes: 0 done, or nothing to do; 3 it needs the author; 2 it could not be done. Nothing reaches the project on 2 and 3.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEAM = HERE.parent
DEPLOY = HERE / "deploy.py"
sys.path.insert(0, str(HERE))
AFTER = TEAM / "author" / "skills" / "team-deploy" / "after_merge.py"
NEEDS_THE_AUTHOR, NOT_DONE = 3, 2


class Stop(Exception):
    def __init__(self, text, code=NOT_DONE):
        super().__init__(text)
        self.code = code


def run(*args, cwd=None, check=True, timeout=300):
    try:
        done = subprocess.run([str(arg) for arg in args], cwd=str(cwd) if cwd else None, capture_output=True, text=True,
                              timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Stop("%s could not be run: %s" % (args[0], error))
    if check and done.returncode != 0:
        raise Stop("%s: %s" % (" ".join(str(arg) for arg in args[:5]), (done.stderr or done.stdout).strip()[-600:]))
    return done


def git(folder, *args, check=True):
    return run("git", "-C", folder, *args, check=check).stdout.strip()


def number(text):
    return tuple(int(part) for part in text.lstrip("v").split("."))


class Project:
    def __init__(self, folder):
        self.main = main_folder_of(folder)
        remotes = git(self.main, "remote").split()
        if not remotes:
            raise Stop("%s has no remote" % self.main)
        self.remote = "origin" if "origin" in remotes else remotes[0]
        git(self.main, "fetch", "--quiet", "--prune", self.remote)
        head = git(self.main, "symbolic-ref", "--quiet", "--short", "refs/remotes/%s/HEAD" % self.remote, check=False)
        self.base = head.split("/", 1)[1] if "/" in head else "main"
        self.ref = "%s/%s" % (self.remote, self.base)
        lock = git(self.main, "show", self.ref + ":team/deploy-lock.json", check=False)
        if not lock:
            raise Stop("the default branch of %s does not hold the team. A first installation is `/team-deploy`" % self.main)
        self.has = json.loads(lock)["team_version"]

    def gh(self, *args, check=True):
        return run("gh", *args, cwd=self.main, check=check).stdout.strip()


def changes(project, tag):
    """The changelog's entries between the release that the project holds and this one, newest first."""
    found = []
    for part in re.split(r"(?m)^(?=## )", (TEAM / "CHANGELOG.md").read_text(encoding="utf-8")):
        match = re.match(r"## (\d+\.\d+\.\d+)", part)
        if match and number(project.has) < number(match.group(1)) <= number(tag):
            found.append(part.strip())
    return "\n\n".join(found)


def main_folder_of(folder):
    return Path(git(folder, "worktree", "list", "--porcelain").split("\n")[0].split(" ", 1)[1])


def by_the_plugin(folder):
    """Whether the team is no part of this project's files: it has a project map, and neither a lock nor the team's files."""
    import teamlib
    return (folder / teamlib.MAP_FILE).is_file() and not (folder / teamlib.LOCK_FILE).is_file() and not teamlib.tracked_installation(folder)


class OnThePlugin:
    """A project whose sessions load the team as a plugin."""

    def __init__(self, folder):
        import installed
        self.main = folder
        self.has = installed.chosen(folder) or "0.0.0"


def put_on(project, tag, show):
    """Another release for a project that holds none of the team's files. Nothing is committed, and no pull request is opened."""
    import installed
    now = "no release yet" if project.has == "0.0.0" else project.has
    if number(tag) == number(project.has):
        print("The project uses %s, which is the newest release." % project.has)
        return 0
    if number(tag) < number(project.has):
        raise Stop("the project uses %s, which is newer than %s. `deploy.py switch` puts it on an older one" % (project.has, tag))
    notes = changes(project, tag) if project.has != "0.0.0" else ""
    if show:
        print("The project uses %s; %s is there. What it brings:\n\n%s" % (now, tag, notes))
        return 0
    try:
        said = installed.switch(project.main, tag)
    except installed.Missing as why:
        raise Stop(str(why), NEEDS_THE_AUTHOR)
    lines = [said, "Nothing in the project changed. Sessions of the team that are started from now on have the new release. In a terminal "
             "`team-status cli-start` starts them; in the app the project's team environment does."]
    lines += ["Your command %s now comes from this release." % name for name in installed.links(TEAM)]
    print("\n".join(lines + (["What it brings:", "", notes] if notes else [])))
    return 0


def place_of(project, tag):
    return TEAM.with_name(TEAM.name + ".work") / ("%s %s" % (project.main.name, tag.lstrip("v")))


def new_fields(place):
    """Fields of the release's map that the project's map does not have, with the value that holds without them."""
    mine = json.loads((place / "team" / "project.json").read_text(encoding="utf-8"))
    template = json.loads((TEAM / "templates" / "project.json").read_text(encoding="utf-8"))
    return {key: value for key, value in template.items() if key not in mine}


def prepare(project, tag, migrate):
    place, branch = place_of(project, tag), "team/update-" + tag.lstrip("v")
    if not place.exists():
        place.parent.mkdir(parents=True, exist_ok=True)
        git(project.main, "worktree", "prune")
        if git(project.main, "rev-parse", "--verify", "--quiet", "refs/heads/" + branch, check=False):
            raise Stop("the branch %s exists already, without its worktree. Look at what it holds before it is used" % branch)
        git(project.main, "worktree", "add", "--quiet", "--no-track", "-b", branch, place, project.ref)
    elif run("git", "-C", place, "merge-base", "--is-ancestor", project.ref, "HEAD", check=False).returncode != 0:
        git(place, "merge", "--quiet", "--no-edit", project.ref)
    keep(place, "Team: prepared before")
    done = run(sys.executable, DEPLOY, "update", "--project", place, "--to", tag, *(["--migrate"] if migrate else []), check=False)
    said = (done.stdout + done.stderr).strip()
    if done.returncode != 0:
        major = number(tag)[0] != number(project.has)[0] and not migrate
        raise Stop(said[-1800:] + ("\nThis release changes a record format or a rule. `/team-update migrate` takes it with its "
                                   "migration note" if major else ""), NEEDS_THE_AUTHOR if major else NOT_DONE)
    keep(place, "Team: update the Engineering Experiment Team to " + tag.lstrip("v"))
    return place, branch, said


def keep(place, what):
    if git(place, "status", "--porcelain"):
        git(place, "add", "--all")
        git(place, "commit", "--quiet", "-m", what)


def prove(place):
    status = run(sys.executable, DEPLOY, "status", "--project", place, check=False)
    if '"TODO"' in (place / "team" / "project.json").read_text(encoding="utf-8"):
        raise Stop("the project map holds a field that is still TODO. `/team-deploy` with the change of the map", NEEDS_THE_AUTHOR)
    if status.returncode != 0:
        raise Stop("`deploy.py status` is not clean:\n" + (status.stdout + status.stderr).strip()[-900:], NEEDS_THE_AUTHOR)
    checked = run(sys.executable, place / ".claude" / "team" / "check.py", cwd=place, check=False)
    if checked.returncode != 0:
        raise Stop("a check of the project fails with the new release:\n" + checked.stdout.strip()[-900:], NEEDS_THE_AUTHOR)
    return (checked.stdout.strip().split("\n") or [""])[-1]


def pull_request(project, place, branch, tag, notes, proved):
    git(place, "push", "--quiet", "--set-upstream", project.remote, branch)
    opened = json.loads(project.gh("pr", "list", "--state", "open", "--head", branch, "--json", "number,url") or "[]")
    if opened:
        return opened[0]["number"], opened[0]["url"]
    body = ("The author typed `/team-update`.\n\n%s %s to %s. %s\n\n%s\n" % (
        "The team's files, its entries in the shared files, and the lock:", project.has, tag.lstrip("v"), proved, notes))
    url = project.gh("pr", "create", "--head", branch, "--base", project.base, "--title",
                     "Team: update the Engineering Experiment Team to " + tag.lstrip("v"), "--body", body[:60000]).split("\n")[-1]
    return int(url.rstrip("/").rsplit("/", 1)[-1]), url


def merge(project, place, pull):
    """Deliver exactly this commit, which the author's command stands behind: now, or by the wait that follows (`follow`)."""
    import delivery
    import teamlib
    try:
        said, _ = delivery.deliver_for_the_author(project.main, pull, git(place, "rev-parse", "HEAD"))
    except teamlib.TeamError as why:
        return False, "it could not be merged: %s" % str(why)[-600:]
    return True, said


def required_checks(project):
    """What a delivery waits for: the names that the project's map on the default branch gives."""
    import teamlib
    raw = git(project.main, "show", project.ref + ":team/project.json", check=False)
    return teamlib.ProjectMap(json.loads(raw) if raw else {}, project.main).delivery_checks


def follow(project, place, branch, pull):
    """Wait for the merge in the background, then bring the main folder up to date and take the worktree away."""
    place.parent.mkdir(parents=True, exist_ok=True)
    with open(place.parent / (place.name + ".log"), "a", encoding="utf-8") as log:
        subprocess.Popen([sys.executable, "-u", str(AFTER), str(project.main), str(pull), "--remote", project.remote, "--wait",
                          os.environ.get("TEAM_DEPLOY_WAIT", "86400"), "--every", os.environ.get("TEAM_DEPLOY_EVERY", "30"), "--take-away", str(place), "--branch", branch],
                         stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True, cwd=str(TEAM))


def main(argv=None):
    parse = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parse.add_argument("--project", required=True)
    parse.add_argument("--to", required=True)
    parse.add_argument("--show", action="store_true", help="say what the update would bring, and change nothing")
    parse.add_argument("--migrate", action="store_true", help="also across a change of a record format")
    parse.add_argument("--no-merge", action="store_true", help="stop at the open pull request")
    args = parse.parse_args(argv)
    try:
        tag, folder = "v" + args.to.lstrip("v"), main_folder_of(args.project)
        if by_the_plugin(folder):
            return put_on(OnThePlugin(folder), tag, args.show)
        project = Project(args.project)
        if number(tag) == number(project.has):
            print("The project holds %s, which is the newest release." % project.has)
            return 0
        if number(tag) < number(project.has):
            raise Stop("the project holds %s, which is newer than %s. Nothing goes back" % (project.has, tag))
        notes = changes(project, tag)
        if args.show:
            print("The project holds %s; %s is there. What it brings:\n\n%s" % (project.has, tag, notes))
            return 0
        place, branch, _ = prepare(project, tag, args.migrate)
        proved = prove(place)
        pull, url = pull_request(project, place, branch, tag, notes, proved)
        lines = ["Update from %s to %s: PR %d, %s" % (project.has, tag.lstrip("v"), pull, url), "Checks of the team: %s." % proved]
        merged, said = (False, "left open, as asked") if args.no_merge else merge(project, place, pull)
        follow(project, place, branch, pull)
        lines.append("PR %d: %s." % (pull, said))
        if merged:
            lines.append("The main folder follows by itself after the merge. Sessions that are open keep the older texts until they "
                         "are started fresh, and say so.")
        fields = new_fields(place)
        if fields:
            lines.append("New in the project map, and as good as there with these values: %s. `/team-deploy` changes them."
                         % "; ".join("`%s`: %s" % (key, json.dumps(value)) for key, value in fields.items()))
        raw_prot = project.gh("api", "repos/{owner}/{repo}/branches/%s/protection" % project.base, check=False)
        try:
            prot = json.loads(raw_prot) if raw_prot else {}
        except ValueError:
            prot = {}
        contexts = (prot.get("required_status_checks") or {}).get("contexts")
        missing = [name for name in required_checks(project) if name not in contexts] if isinstance(contexts, list) else []
        if missing:
            lines.append("Branch protection on %s does not yet require %s: type `/team-deploy settings` to add it."
                         % (project.base, ", ".join("`%s`" % name for name in missing)))
        lines.append("What it brings is written in the pull request.")
        print("\n".join(lines))
        return 0 if merged or args.no_merge else NEEDS_THE_AUTHOR
    except Stop as why:
        print(str(why))
        return why.code


if __name__ == "__main__":
    sys.exit(main())
