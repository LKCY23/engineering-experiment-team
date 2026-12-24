"""Waits for the author's merge of a deployment pull request, then brings the project's main folder up to date and
connects the project to the status page. Part of the author's command `team-deploy` (docs/deployment.md, Section 9).

It runs in the background from the moment the pull request is open. It merges on its own in one case: where the author has
approved the pull request at the commit it has, by typing the command that merges it, and its checks have passed since. It
changes no branch, and where the main folder is not simply behind it changes nothing there and says why.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

TEAM = Path(__file__).resolve().parents[3]
DONE, STILL_OPEN, CLOSED, IN_THE_WAY = 0, 3, 4, 5


def git(folder, *args):
    done = subprocess.run(["git", "-C", str(folder)] + list(args), capture_output=True, text=True)
    return done.returncode, done.stdout.strip(), done.stderr.strip()


def main_folder(project):
    """The folder of the main worktree: the one Claude Code takes the settings, hooks and skills from."""
    code, out, _ = git(project, "worktree", "list", "--porcelain")
    return Path(out.split("\n")[0].split(" ", 1)[1]) if code == 0 and out.startswith("worktree ") else None


def pull_request(folder, number):
    """The pull request's state and base as GitHub has them; None where GitHub did not answer."""
    try:
        done = subprocess.run(["gh", "pr", "view", str(number), "--json", "state,baseRefName,headRefOid"],
                              cwd=str(folder), capture_output=True, text=True, timeout=60)
        return json.loads(done.stdout) if done.returncode == 0 else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def deliver(folder, number, head):
    """Deliver what the author approved at this commit: whether there is nothing left to try at it."""
    sys.path.insert(0, str(TEAM / "tools"))
    import authorlib
    import delivery
    import teamlib
    if not authorlib.approved_pull(folder, number, head):
        return False
    try:
        said, outcome = delivery.deliver_for_the_author(folder, number, head)
    except teamlib.TeamError as why:
        print("Pull request %d was not merged, and the approval is taken back: %s" % (number, why))
        return True
    if outcome is not None:
        print("Pull request %d at %s: %s." % (number, head[:7], said))
    return outcome is not None


def wait(folder, number, seconds, every):
    """The pull request once it is no longer open, or None where the time is up."""
    end = time.monotonic() + seconds
    while True:
        pull = pull_request(folder, number)
        if pull and pull.get("state") == "OPEN" and deliver(folder, number, pull.get("headRefOid") or ""):
            pull = pull_request(folder, number)
        if pull and pull.get("state") in ("MERGED", "CLOSED"):
            return pull
        if time.monotonic() >= end:
            return None
        time.sleep(every)


def bring_up_to_date(folder, remote, base):
    """Move the main folder to the merged default branch, only where it is simply behind: (whether, what happened)."""
    code, branch, _ = git(folder, "symbolic-ref", "--quiet", "--short", "HEAD")
    if branch != base:
        return False, "%s is on %s and not on `%s`. Nothing was changed there" % (folder, "`%s`" % branch if branch else "no branch", base)
    code, _, error = git(folder, "fetch", "--quiet", remote, base)
    if code:
        return False, "%s could not be fetched: %s" % (remote, error)
    before = git(folder, "rev-parse", "--short", "HEAD")[1]
    diff_code, diff_out, _ = git(folder, "diff", "--name-only", "HEAD..FETCH_HEAD")
    if diff_code == 0 and diff_out:
        for rel in diff_out.splitlines():
            if not rel:
                continue
            local = Path(folder) / rel
            if local.is_file() and not local.is_symlink() and git(folder, "ls-files", "--error-unmatch", "--", rel)[0] != 0:
                shown = subprocess.run(["git", "-C", str(folder), "show", "FETCH_HEAD:" + rel], capture_output=True)
                if shown.returncode == 0 and local.read_bytes() == shown.stdout:
                    dest = Path(folder) / ".scratch" / "team-deploy-moved" / rel
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(local), str(dest))
    code, _, error = git(folder, "merge", "--quiet", "--ff-only", "FETCH_HEAD")
    if code:
        return False, ("%s has something of its own in the way, and nothing was changed there. git says: %s"
                       % (folder, " ".join(error.split())))
    after = git(folder, "rev-parse", "--short", "HEAD")[1]
    return True, "%s is up to date: %s" % (folder, after if after == before else "%s to %s" % (before, after))


def behind(folder):
    """The other worktrees that do not hold the main folder's commit yet."""
    head, found, path = git(folder, "rev-parse", "HEAD")[1], [], None
    for line in git(folder, "worktree", "list", "--porcelain")[1].split("\n"):
        if line.startswith("worktree "):
            path = Path(line.split(" ", 1)[1])
            if path != folder and path.is_dir() and git(path, "merge-base", "--is-ancestor", head, "HEAD")[0] != 0:
                found.append(path)
    return found


def take_away(folder, place, branch):
    """Remove the worktree of an update and its local branch, once nothing in it can be lost."""
    if not place.is_dir():
        return "%s is gone already" % place
    if git(place, "status", "--porcelain")[1]:
        return "%s holds changes that are not committed, and is left" % place
    code, _, error = git(folder, "worktree", "remove", str(place))
    if code:
        return "%s could not be taken away: %s" % (place, error)
    if branch:
        git(folder, "branch", "--quiet", "-D", branch)
    return "%s is taken away" % place


def connect(folder):
    """Turn the status tool on for the project, so that its sessions are recorded from their next start."""
    sys.path.insert(0, str(TEAM))
    from status.server import web
    projects = web.Projects()
    known = str(folder) in projects.folders()
    projects.add(folder)
    return "the status page %s this project" % ("already shows" if known else "now shows")


def main(argv=None):
    parse = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parse.add_argument("project", help="a folder of the project")
    parse.add_argument("number", type=int, help="the number of the deployment pull request")
    parse.add_argument("--remote", default="origin")
    parse.add_argument("--wait", type=float, default=0, help="how many seconds to wait for the merge")
    parse.add_argument("--every", type=float, default=30, help="seconds between two looks")
    parse.add_argument("--take-away", help="a worktree to remove after the merge, where it holds nothing uncommitted")
    parse.add_argument("--branch", help="the local branch of that worktree")
    parse.add_argument("--no-dashboard", action="store_true", help="do not connect the status page")
    args = parse.parse_args(argv)
    folder = main_folder(args.project)
    if folder is None:
        print("%s is not in a git repository" % args.project)
        return 2
    pull = wait(folder, args.number, args.wait, args.every)
    if pull is None:
        print("Pull request %d is not merged yet. Run this again after the merge." % args.number)
        return STILL_OPEN
    if pull["state"] == "CLOSED":
        print("Pull request %d was closed without a merge. Nothing was changed." % args.number)
        return CLOSED
    print("Pull request %d is merged." % args.number)
    moved, said = bring_up_to_date(folder, args.remote, pull["baseRefName"])
    print(said)
    if args.take_away:
        print(take_away(folder, Path(args.take_away), args.branch))
    if not moved:
        return IN_THE_WAY
    for path in behind(folder):
        print("behind: %s. Its session merges `%s` before its next push" % (path, pull["baseRefName"]))
    if not args.no_dashboard:
        try:
            print(connect(folder))
        except Exception as error:  # noqa: BLE001 - the folder is up to date all the same, and that is what counts
            print("the status page could not be connected: %s" % error)
    return DONE


if __name__ == "__main__":
    sys.exit(main())
