#!/usr/bin/env python3
"""Does the steps of the author's command `team-deploy` that a session's shell may not do (docs/deployment.md, Section 9).

It is a hook that the command brings with it: Claude Code registers it when the author types /team-deploy, in any
session. It acts only on a call of the form `echo team-deploy <step>`, with the steps
below and no other, and it tells the session what came of it. So the command works inside a project of the team too.

    look        where the project stands, and what would be done
    prepare     a worktree in the team repository, the update in it, and the checks; with the map of .scratch/team-map.json
    open        the commit, the branch on GitHub, the pull request; then it waits for the merge in the background
    merge       merges that pull request, where the author typed `/team-deploy merge`
    settings    the repository's settings beside the team's; sets them where the author typed `/team-deploy settings`
    finish      after the merge: what the wait reported; takes the worktree and its local branch away

It never commits to a project's own branches, opens no data file, and merges nothing that the author did not name.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEAM = HERE.parents[2]
STEPS = ("look", "prepare", "open", "merge", "settings", "finish")
DEPLOY = TEAM / "tools" / "deploy.py"
sys.path.insert(0, str(TEAM / "tools"))


class Stop(Exception):
    """Why a step was not done. Nothing after it was done either."""


def run(*args, cwd=None, check=True, timeout=240):
    try:
        done = subprocess.run([str(arg) for arg in args], cwd=str(cwd) if cwd else None, capture_output=True, text=True,
                              timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Stop("%s could not be run: %s" % (Path(str(args[0])).name, error))
    if check and done.returncode != 0:
        raise Stop("%s said: %s" % (" ".join(str(arg) for arg in args[:4]), (done.stderr or done.stdout).strip()[-700:]))
    return done


def git(folder, *args, check=True):
    return run("git", "-C", folder, *args, check=check).stdout.strip()


def version(tag):
    return tuple(int(part) for part in tag.lstrip("v").split("."))


class Project:
    """The project that a step is for, read from its main folder and from its remote."""

    def __init__(self, folder):
        top = run("git", "-C", folder, "worktree", "list", "--porcelain", check=False)
        if top.returncode != 0:
            raise Stop("%s is in no git repository" % folder)
        self.main = Path(top.stdout.split("\n")[0].split(" ", 1)[1])
        if self.main.resolve() == TEAM.resolve():
            raise Stop("this is the team repository. Name the project's folder after the step")
        here = git(folder, "rev-parse", "--show-toplevel", check=False)
        self.here = Path(here) if here else self.main
        remotes = git(self.main, "remote", check=False).split()
        self.remote = "origin" if "origin" in remotes else (remotes[0] if remotes else "")
        if not self.remote:
            raise Stop("%s has no remote" % self.main)
        fetched = run("git", "-C", self.main, "fetch", "--quiet", "--prune", self.remote, check=False)
        self.fetched = fetched.returncode == 0
        head = git(self.main, "symbolic-ref", "--quiet", "--short", "refs/remotes/%s/HEAD" % self.remote, check=False)
        self.base = head.split("/", 1)[1] if "/" in head else "main"
        self.ref = "%s/%s" % (self.remote, self.base)
        lock = git(self.main, "show", self.ref + ":team/deploy-lock.json", check=False)
        self.installed = json.loads(lock).get("team_version") if lock else None
        mine = self.main / "team" / "deploy-lock.json"
        self.in_folder = json.loads(mine.read_text(encoding="utf-8")).get("team_version") if mine.is_file() else None

    def branch(self, release):
        return "team/deploy-" + release.lstrip("v")

    def worktree(self, release):
        return TEAM / ".scratch" / "deploy" / ("%s %s" % (self.main.name, release.lstrip("v")))

    def gh(self, *args, check=True):
        return run("gh", *args, cwd=self.main, check=check).stdout.strip()

    def pull_requests(self):
        found = json.loads(self.gh("pr", "list", "--state", "all", "--limit", "60", "--json",
                                   "number,title,state,headRefName,url") or "[]")
        return [pull for pull in found if pull["title"].startswith("Team: ")]


def newest_release():
    run("git", "-C", TEAM, "fetch", "--quiet", "--tags", check=False)
    tags = [tag for tag in git(TEAM, "tag", "--list", "v*").split() if re.fullmatch(r"v\d+\.\d+\.\d+", tag)]
    if not tags:
        raise Stop("the team repository has no release")
    return max(tags, key=version)


# ---------------------------------------------------------------------------
# the steps


def required_checks(project):
    """The checks that a delivery waits for, by the project's map; `review-gate` came with 0.16.0."""
    import teamlib
    raw = git(project.main, "show", project.ref + ":team/project.json", check=False)
    names = teamlib.ProjectMap(json.loads(raw) if raw else {}, project.main).delivery_checks
    if project.installed and version(project.installed) < (0, 16, 0):
        names = [name for name in names if name != "review-gate"]
    return tuple(names)


def settings_differences(project):
    repo = json.loads(project.gh("api", "repos/{owner}/{repo}"))
    wanted = {"allow_squash_merge": True, "allow_merge_commit": False, "allow_rebase_merge": False,
              "allow_auto_merge": True, "delete_branch_on_merge": True}
    found = ["%s is %s, the team wants %s" % (key, repo.get(key), value) for key, value in wanted.items() if repo.get(key) != value]
    raw = project.gh("api", "repos/{owner}/{repo}/branches/%s/protection" % project.base, check=False)
    try:
        protection = json.loads(raw)
    except ValueError:
        protection = {}
    checks = (protection.get("required_status_checks") or {}).get("contexts") or []
    missing = [name for name in required_checks(project) if name not in checks]
    if missing:
        found.append("the checks %s are not required on %s" % (", ".join(missing), project.base))
    if not (protection.get("enforce_admins") or {}).get("enabled"):
        found.append("the protection of %s does not hold for admins" % project.base)
    return found, wanted, protection, checks


def look(project, words, typed):
    release = newest_release()
    lines = ["Team repository: %s, newest release %s" % (TEAM, release),
             "Project: %s, default branch %s%s" % (project.main, project.ref, "" if project.fetched else " (the remote was not reached)"),
             "Installed on the default branch: %s; in the main folder: %s" % (project.installed or "nothing", project.in_folder or "nothing")]
    dirty = git(project.main, "status", "--porcelain", "--untracked-files=all", check=False)
    branch = git(project.main, "symbolic-ref", "--quiet", "--short", "HEAD", check=False)
    behind = git(project.main, "rev-list", "--count", "HEAD.." + project.ref, check=False)
    lines.append("Main folder: on %s, %s behind, %s" % (branch or "no branch", behind or "?", "%d changes of its own" % len(dirty.split("\n"))
                                                       if dirty else "nothing uncommitted"))
    barred = [name for name in git(project.main, "branch", "--all", "--list", "records/*", "*/records/*", "--format=%(refname:short)").split()
              if "/records/" in "/" + name and not name.endswith("/records")]
    if barred:
        lines.append("In the way of the branch `records`: " + ", ".join(barred))
    plan = re.search(r'"plan":\s*"([^"]+)"', git(project.main, "show", project.ref + ":team/project.json", check=False) or "")
    if plan:
        text = git(project.main, "show", "%s:%s" % (project.ref, plan.group(1)), check=False)
        lines.append("Plan: " + ("published" if re.search(r"(?im)^\W*status\W*:?\W*published|`?Status: published`?", text) else "not published"))
    for pull in project.pull_requests():
        if pull["state"] == "OPEN":
            lines.append("Open: PR %d \"%s\" %s" % (pull["number"], pull["title"], pull["url"]))
    for line in git(project.main, "worktree", "list", "--porcelain").split("\n"):
        if line.startswith("worktree ") and str(TEAM / ".scratch" / "deploy") in line:
            lines.append("Left from a deployment: " + line.split(" ", 1)[1])
    try:
        found, *_ = settings_differences(project)
        lines.append("GitHub settings: " + ("; ".join(found) if found else "as the team wants them"))
    except Stop as why:
        lines.append("GitHub settings: not read (%s)" % why)
    if project.worktree(release).exists() and not any(pull["headRefName"] == project.branch(release) for pull in project.pull_requests()):
        lines.append("So: %s is prepared in %s and not opened; `prepare` shows it again" % (release, project.worktree(release)))
    elif project.installed is None:
        lines.append("So: a first installation of %s" % release)
    elif version(project.installed) < version(release):
        lines.append("So: an update from %s to %s" % (project.installed, release))
    else:
        lines.append("So: up to date with %s; what is left is a change of the map, if one is wanted" % release)
    return lines


def changes(project, release):
    """The changelog's entries between the installed release and the new one."""
    text = run("git", "-C", TEAM, "show", release + ":CHANGELOG.md").stdout
    found = []
    for part in re.split(r"(?m)^(?=## )", text):
        match = re.match(r"## (\d+\.\d+\.\d+)", part)
        if match and (project.installed is None or version(match.group(1)) > version(project.installed)) \
                and version(match.group(1)) <= version(release):
            found.append(part.strip())
    return "\n\n".join(found)


def keep(place, what):
    """Commit what the worktree holds, on its own branch: the script writes over nothing that is not committed."""
    if git(place, "status", "--porcelain"):
        run("git", "-C", place, "add", "--all")
        run("git", "-C", place, "commit", "--quiet", "-m", what)


def deployed(project, place, command, release):
    done = run(sys.executable, DEPLOY, command, "--project", place, "--to", release, check=False)
    lines = ["$ deploy.py %s --to %s" % (command, release)] + (done.stdout + done.stderr).strip().split("\n")[-14:]
    if done.returncode != 0:
        raise Stop("\n".join(lines))
    keep(place, "Team: " + command + " " + release)
    return lines


def prepare(project, words, typed):
    release = next((word if word.startswith("v") else "v" + word for word in words if re.fullmatch(r"v?\d+\.\d+\.\d+", word)), None) \
        or newest_release()
    place, branch = project.worktree(release), project.branch(release)
    proposed = project.here / ".scratch" / "team-map.json"
    if project.installed and version(project.installed) >= version(release) and not proposed.is_file():
        raise Stop("%s is installed already, and no map is proposed in %s" % (release, proposed))
    if not place.exists():
        place.parent.mkdir(parents=True, exist_ok=True)
        exists = git(project.main, "rev-parse", "--verify", "--quiet", "refs/heads/" + branch, check=False)
        if exists:
            raise Stop("the branch %s exists already, without its worktree. Look at what it holds before it is used again" % branch)
        run("git", "-C", project.main, "worktree", "add", "--quiet", "--no-track", "-b", branch, place, project.ref)
    keep(place, "Team: prepared before")
    lines = []
    if not (place / "team" / "deploy-lock.json").is_file():
        lines += deployed(project, place, "install", release)
    if proposed.is_file():
        text = proposed.read_text(encoding="utf-8")
        try:
            if not isinstance(json.loads(text), dict):
                raise ValueError("not a list of fields")
        except ValueError as error:
            raise Stop("%s is no map: %s" % (proposed, error))
        (place / "team" / "project.json").write_text(text if text.endswith("\n") else text + "\n", encoding="utf-8")
        keep(place, "Team: the map")
        lines.append("The proposed map was taken from %s" % proposed)
    lines += deployed(project, place, "update", release)
    status = run(sys.executable, DEPLOY, "status", "--project", place, check=False)
    lines += ["$ deploy.py status"] + (status.stdout + status.stderr).strip().split("\n")[-10:]
    if (place / ".claude" / "team" / "check.py").is_file():
        checked = run(sys.executable, place / ".claude" / "team" / "check.py", cwd=place, check=False)
        shown = [line for line in checked.stdout.split("\n") if "[ ]" in line or "passed" in line or "fail" in line.lower()]
        lines += ["$ check.py"] + (shown or checked.stdout.strip().split("\n"))[-14:]
    changed = git(place, "diff", "--unified=0", project.ref, "--", "team/project.json", check=False)
    if changed:
        lines += ["The map changes:"] + [line for line in changed.split("\n") if line[:1] in "+-" and line[:3] not in ("+++", "---")][:40]
    files = [line for line in git(place, "diff", "--name-only", project.ref).split("\n") if line]
    lines.append("%d files differ from %s, in %s. Nothing is pushed, and nothing has reached the project" % (len(files), project.ref, place))
    return lines


def release_of(project):
    """The release whose worktree stands ready: the newest one that was prepared."""
    folder = TEAM / ".scratch" / "deploy"
    found = [match.group(1) for path in (folder.iterdir() if folder.is_dir() else ())
             for match in [re.fullmatch(re.escape(project.main.name) + r" (\d+\.\d+\.\d+)", path.name)] if match and (path / ".git").exists()]
    if not found:
        raise Stop("nothing is prepared. The step before this one is `prepare`")
    return "v" + max(found, key=version)


def open_pull_request(project, words, typed):
    release = release_of(project)
    place, branch = project.worktree(release), project.branch(release)
    status = run(sys.executable, DEPLOY, "status", "--project", place, check=False)
    if status.returncode != 0:
        raise Stop("not opened: `deploy.py status` is not clean.\n" + (status.stdout + status.stderr).strip()[-900:])
    if '"TODO"' in (place / "team" / "project.json").read_text(encoding="utf-8"):
        raise Stop("not opened: the map holds a field that is still TODO")
    checked = run(sys.executable, place / ".claude" / "team" / "check.py", cwd=place, check=False)
    if checked.returncode != 0:
        raise Stop("not opened: a check fails.\n" + checked.stdout.strip()[-900:])
    name = release.lstrip("v")
    title = ("Team: install the Engineering Experiment Team %s" % name if project.installed is None
             else "Team: update the Engineering Experiment Team to %s" % name if version(project.installed) < version(release)
             else "Team: change the project map")
    keep(place, title)
    run("git", "-C", place, "push", "--quiet", "--set-upstream", project.remote, branch)
    body = "%s\n\n```\n%s\n```\n\nEvery check of `team check` passes in this branch.\n\n%s\n" % (
        "Files of the team, its entries in the shared files, and the map. The author merges it.",
        status.stdout.strip()[-1500:], changes(project, release))
    opened = [pull for pull in project.pull_requests() if pull["headRefName"] == branch and pull["state"] == "OPEN"]
    url = opened[0]["url"] if opened else project.gh("pr", "create", "--head", branch, "--base", project.base, "--title", title,
                                                     "--body", body[:60000]).split("\n")[-1]
    number = url.rstrip("/").rsplit("/", 1)[-1]
    wait_for_the_merge(project, place, number)
    return ["PR %s is open: %s" % (number, url), "After the merge the main folder is brought up to date by itself; this waits up to a day."]


def wait_for_the_merge(project, place, number):
    """In the background: deliver it once the author approved it and its checks have passed, then bring the main folder up to date."""
    with open(place.parent / (place.name + " after-merge.log"), "a", encoding="utf-8") as log:
        subprocess.Popen([sys.executable, str(HERE / "after_merge.py"), str(project.main), str(number),
                          "--wait", os.environ.get("TEAM_DEPLOY_WAIT", "86400")],
                         stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True, cwd=str(TEAM))


def merge(project, words, typed):
    if "merge" not in typed.split():
        raise Stop("only the author merges: by typing `/team-deploy merge`, or on GitHub")
    pulls = [pull for pull in project.pull_requests() if pull["state"] == "OPEN"]
    if len(pulls) != 1:
        raise Stop("%d pull requests of a deployment are open; merge the right one on GitHub" % len(pulls))
    number = pulls[0]["number"]
    commit = json.loads(project.gh("pr", "view", str(number), "--json", "headRefOid"))["headRefOid"]
    import delivery
    import teamlib
    try:
        said, outcome = delivery.deliver_for_the_author(project.main, number, commit)
    except teamlib.TeamError as why:
        raise Stop("PR %d was not merged: %s" % (number, why))
    if outcome is None:  # the wait that began with `open` may have ended by now
        wait_for_the_merge(project, project.worktree(release_of(project)), number)
    return ["PR %d \"%s\" at %s: %s" % (number, pulls[0]["title"], commit[:7], said)]


def settings(project, words, typed):
    found, wanted, protection, checks = settings_differences(project)
    needed = required_checks(project)
    note = (["Note: %s has %s installed (< 0.16.0), so `review-gate` was not required; run `/team-update` first and `/team-deploy settings` afterwards to add it."
             % (project.base, project.installed)]
            if "review-gate" not in needed and "review-gate" not in checks else [])
    if not found:
        return ["The repository's settings are as the team wants them."] + note
    if "settings" not in typed.split():
        return ["Differences: " + "; ".join(found), "The author sets exactly these by typing `/team-deploy settings`."] + note
    project.gh("api", "-X", "PATCH", "repos/{owner}/{repo}", *[part for key, value in wanted.items()
                                                              for part in ("-F", "%s=%s" % (key, str(value).lower()))])
    reviews = protection.get("required_pull_request_reviews") or {}
    body = {"required_status_checks": {"strict": bool((protection.get("required_status_checks") or {}).get("strict")),
                                       "contexts": sorted(set(checks) | set(needed))},
            "enforce_admins": True,
            "required_pull_request_reviews": {
                "dismiss_stale_reviews": bool(reviews.get("dismiss_stale_reviews")),
                "require_code_owner_reviews": bool(reviews.get("require_code_owner_reviews")),
                "require_last_push_approval": bool(reviews.get("require_last_push_approval")),
                "required_approving_review_count": int(reviews.get("required_approving_review_count") or 0)},
            "restrictions": None}
    for key in ("required_linear_history", "allow_force_pushes", "allow_deletions", "block_creations",
                "required_conversation_resolution", "lock_branch", "allow_fork_syncing"):
        body[key] = bool((protection.get(key) or {}).get("enabled"))
    sent = subprocess.run(["gh", "api", "-X", "PUT", "repos/{owner}/{repo}/branches/%s/protection" % project.base, "--input", "-"],
                          cwd=str(project.main), input=json.dumps(body), capture_output=True, text=True, timeout=120)
    if sent.returncode != 0:
        raise Stop("the repository was set, the protection was not: " + sent.stderr.strip()[-300:])
    left, *_ = settings_differences(project)
    return ["Set: " + "; ".join(found)] + (["Still different: " + "; ".join(left)] if left else ["Read back: as the team wants them."]) + note


def finish(project, words, typed):
    release = release_of(project)
    place, branch = project.worktree(release), project.branch(release)
    lines = []
    log = place.parent / (place.name + " after-merge.log")
    if log.is_file():
        lines += ["After the merge:"] + log.read_text(encoding="utf-8").strip().split("\n")[-12:]
    merged = [pull for pull in project.pull_requests() if pull["headRefName"] == branch and pull["state"] == "MERGED"]
    if not merged:
        raise Stop("\n".join(lines + ["The pull request of %s is not merged yet, so nothing is taken away" % branch]))
    if git(place, "status", "--porcelain"):
        raise Stop("\n".join(lines + ["%s holds changes that are not committed, so it is left" % place]))
    run("git", "-C", project.main, "worktree", "remove", place)
    run("git", "-C", project.main, "branch", "--quiet", "-D", branch, check=False)
    log.unlink(missing_ok=True)
    return lines + ["The worktree and its local branch are taken away. Restart the app, or start fresh sessions, so that the new files hold."]


ACTS = {"look": look, "prepare": prepare, "open": open_pull_request, "merge": merge, "settings": settings, "finish": finish}


def what_was_typed(hook_input):
    """The arguments of the author's last /team-deploy in this session, from its transcript.

    A message of another session is a line of the transcript as well; it always begins with other words."""
    found = ""
    try:
        with open(hook_input.get("transcript_path") or "", encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if not re.search(r"<command-name>/(?:eet:)?team-deploy</command-name>", line):
                    continue
                entry = json.loads(line)
                content = (entry.get("message") or {}).get("content")
                if isinstance(content, list):
                    content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
                if entry.get("type") == "user" and not entry.get("isMeta") and isinstance(content, str) \
                        and re.match(r"\s*<command-message>(?:eet:)?team-deploy</command-message>", content):
                    match = re.search(r"<command-args>(.*?)</command-args>", content, re.S)
                    found = match.group(1) if match else ""
    except (OSError, ValueError):
        return ""
    return found


def main():
    hook_input = json.loads(sys.stdin.read() or "{}")
    command = ((hook_input.get("tool_input") or {}).get("command") or "").strip()
    match = re.fullmatch(r"echo team-deploy (%s)((?: [^;&|<>$`\n]*)?)" % "|".join(STEPS), command)
    if not match or hook_input.get("agent_id"):
        return
    step = match.group(1)
    try:
        words = shlex.split(match.group(2))
        folder = next((word for word in words if "/" in word), None) or hook_input.get("cwd") or os.getcwd()
        lines = ["[team deploy] %s: done." % step] + ACTS[step](Project(os.path.expanduser(folder)), words, what_was_typed(hook_input))
    except Stop as why:
        lines = ["[team deploy] %s: NOT done. %s" % (step, why)]
    except Exception as error:  # noqa: BLE001 - the session must read what went wrong
        lines = ["[team deploy] %s: NOT done. %s: %s" % (step, type(error).__name__, error)]
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow",
                                             "permissionDecisionReason": "a step of /team-deploy",
                                             "additionalContext": "\n".join(lines)[:9500]}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
