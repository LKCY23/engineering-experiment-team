"""A GitHub of its own for a test: `gh` for the pull requests of a project, whose remote is a folder.

`FakeGitHub(project)` puts a `gh` first in the path. A pull request is a branch of the remote; merging one makes the squash
commit on the remote's default branch, as GitHub does, and `refs/pull/<n>/head` stays. What GitHub decides differently can be
set for each pull request: its checks, a push that comes between, a merge that answers with an error, a landing that differs.
"""
from __future__ import annotations

import contextlib
import fcntl
import json
import sys

import fixtures

GREEN = [{"name": name, "conclusion": "SUCCESS"} for name in ("project-tests", "project-integrity")]

SCRIPT = r'''#!%(python)s
import fcntl, json, os, subprocess, sys, tempfile
BASE = %(base)r
STATE = BASE + "/github.json"
REMOTE = BASE + "/remote.git"
args = sys.argv[1:]
open(BASE + "/gh.log", "a").write(" ".join(args) + "\n")
held = open(STATE + ".lock", "a")
fcntl.flock(held, fcntl.LOCK_EX)  # until this process ends: what a test sets meanwhile waits, and is not written over
data = json.load(open(STATE))
env = dict(os.environ, GIT_AUTHOR_NAME="GitHub", GIT_AUTHOR_EMAIL="g@example.invalid", GIT_COMMITTER_NAME="GitHub",
           GIT_COMMITTER_EMAIL="g@example.invalid")

def git(*words, **more):
    done = subprocess.run(["git", "--git-dir", REMOTE] + list(words), capture_output=True, text=True, env=env, **more)
    if done.returncode:
        sys.stderr.write(done.stderr); sys.exit(1)
    return done.stdout.strip()

def value(name):
    return args[args.index(name) + 1] if name in args else None

def head_of(pull):
    if pull["state"] == "OPEN":
        git("update-ref", "refs/pull/%%d/head" %% pull["number"], git("rev-parse", "refs/heads/" + pull["headRefName"]))
    return git("rev-parse", "refs/pull/%%d/head" %% pull["number"])

def find(word):
    for pull in data["pulls"].values():
        if word in (str(pull["number"]), pull["headRefName"]):
            return pull
    sys.stderr.write("no pull request found for " + word + "\n"); sys.exit(1)

for words, answer in data["answers"].items():
    if " ".join(args).startswith(words):
        code, text = answer if isinstance(answer, list) else (0, answer)
        sys.stdout.write(text); sys.exit(code)

if args[:2] == ["pr", "view"]:
    pull = find(args[2])
    shown = dict(pull, headRefOid=head_of(pull))
    if pull.get("body_from"):
        tree = pull["body_from"]
        shown["body"] = subprocess.run([sys.executable, %(check)r, "--task", pull["task"], "--pr-body"], cwd=tree,
                                       capture_output=True, text=True).stdout
    changed = git("diff", "--no-renames", "--name-only", git("merge-base", "refs/heads/main", shown["headRefOid"]), shown["headRefOid"])
    shown["files"] = [{"path": name} for name in changed.split("\n") if name]
    fields = value("--json").split(",")
    pull["looks"] = pull.get("looks", 0) + 1
    if pull.get("push_at_look") == pull["looks"]:
        git("update-ref", "refs/heads/" + pull["headRefName"], pull["push_to"])
        shown["headRefOid"] = head_of(pull)
    json.dump(data, open(STATE, "w"))
    jq = value("--jq")
    if jq == ".files[].path":
        print("\n".join(item["path"] for item in shown["files"]))
    elif jq:
        print(shown.get(jq.lstrip(".")) or "")
    else:
        print(json.dumps({name: shown.get(name) for name in fields}))
elif args[:2] == ["pr", "create"]:
    number = max([int(n) for n in data["pulls"]] + [6]) + 1
    data["pulls"][str(number)] = dict(data["new"], number=number, title=value("--title"), headRefName=value("--head"),
                                      baseRefName=value("--base") or "main", body=value("--body") or "",
                                      url="https://example.invalid/pull/%%d" %% number)
    json.dump(data, open(STATE, "w"))
    print("https://example.invalid/pull/%%d" %% number)
elif args[:2] == ["pr", "list"]:
    found = [dict(pull, headRefOid=head_of(pull)) for pull in data["pulls"].values()
             if value("--head") in (None, pull["headRefName"]) and (value("--state") or "open").upper() in ("ALL", pull["state"])]
    print(json.dumps([{name: pull.get(name) for name in value("--json").split(",")} for pull in found]))
elif args[:2] == ["pr", "merge"]:
    pull = find(args[2])
    head = head_of(pull)
    if pull["state"] != "OPEN" or value("--match-head-commit") != head:
        sys.stderr.write("GraphQL: Head branch was modified. Review and try the merge again.\n"); sys.exit(1)
    if pull.get("merge") == "refused":
        sys.stderr.write("the base branch policy prohibits the merge\n"); sys.exit(1)
    main = git("rev-parse", "refs/heads/main")
    tree = pull.get("lands_as") or git("merge-tree", "--write-tree", main, head).split("\n")[0]
    text = "%%s\n\n%%s" %% (value("--subject") or "%%s (#%%d)" %% (pull["title"], pull["number"]), value("--body") or "")
    commit = git("commit-tree", tree, "-p", main, "-m", text)
    git("update-ref", "refs/heads/main", commit)
    git("update-ref", "-d", "refs/heads/" + pull["headRefName"])
    pull.update(state="MERGED", mergeCommit={"oid": commit})
    json.dump(data, open(STATE, "w"))
    if pull.get("merge") == "answers with an error":
        sys.stderr.write("Post https://api.github.com/graphql: connection reset by peer\n"); sys.exit(1)
else:
    sys.stderr.write("gh: no answer for: " + " ".join(args) + "\n"); sys.exit(1)
'''


class FakeGitHub:
    def __init__(self, project):
        self.project = project
        self.state = project.base / "github.json"
        self._write({"pulls": {}, "answers": {}, "new": self._new()})
        project.bin.mkdir(exist_ok=True)
        script = project.bin / "gh"
        script.write_text(SCRIPT % {"python": sys.executable, "base": str(project.base),
                                    "check": str(fixtures.ROOT / "tools" / "check.py")}, encoding="utf-8")
        script.chmod(0o755)

    @staticmethod
    def _new(**fields):
        return dict({"state": "OPEN", "isDraft": False, "baseRefName": "main", "statusCheckRollup": GREEN, "body": "", "mergeCommit": None,
                     "body_from": None, "task": None, "comments": []}, **fields)

    def opens(self, **fields):
        """What GitHub shows of a pull request that a tool opens with `gh pr create`."""
        with self._changing() as data:
            data["new"].update(fields)

    @contextlib.contextmanager
    def _changing(self):
        """The state, changed and written back while no `gh` runs: one that waits in the background looks at any moment."""
        with open(str(self.state) + ".lock", "a") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            data = self._read()
            yield data
            self._write(data)

    def _write(self, data):
        self.state.write_text(json.dumps(data), encoding="utf-8")

    def _read(self):
        return json.loads(self.state.read_text(encoding="utf-8"))

    def answer(self, **answers):
        """Fixed answers for other commands, by the words they begin with; [exit code, text] for one that fails."""
        with self._changing() as data:
            data["answers"].update(answers)

    def open(self, number, branch, title, tree=None, task=None, checks=None, draft=False, **more):
        """A pull request of a branch that is on the remote. A task's body is what the check tool prints in `tree`."""
        with self._changing() as data:
            data["pulls"][str(number)] = self._new(**dict({
                "number": number, "title": title, "isDraft": draft, "headRefName": branch, "statusCheckRollup": GREEN if checks is None else checks,
                "url": "https://github.com/owner/project/pull/%d" % number, "body_from": str(tree) if task else None, "task": task}, **more))
        return self.head(number)

    def set(self, number, **fields):
        with self._changing() as data:
            data["pulls"][str(number)].update(fields)

    def pull(self, number):
        with open(str(self.state) + ".lock", "a") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            return self._read()["pulls"][str(number)]

    def head(self, number):
        pull = self.pull(number)
        ref = "refs/heads/" + pull["headRefName"] if pull["state"] == "OPEN" else "refs/pull/%d/head" % number
        return fixtures.run(["git", "--git-dir", self.project.remote, "rev-parse", ref], self.project.base).stdout.strip()

    def merge_by_hand(self, number, body=""):
        """What the author's click on GitHub does: a squash commit whose text is the pull request's own, or its commits'."""
        done = fixtures.run([self.project.bin / "gh", "pr", "merge", str(number), "--squash", "--match-head-commit", self.head(number), "--body", body],
                            self.project.base)
        assert done.returncode == 0
        return self.pull(number)["mergeCommit"]["oid"]

    def merges(self):
        return [call for call in self.project.gh_calls() if call.startswith("pr merge")]


def rules_on(project, files, branch="s1/t4-work", title="A package", number=14):
    """What the rules on reserved paths say to the Coordinator of a pull request with these files: the sentence of rule A3 or
    None; raises `delivery.Refused` where the author is asked. A file is a text, or None for one that is taken away."""
    sys.path.insert(0, str(fixtures.ROOT / "tools"))
    import delivery
    import teamlib
    tree = project.base / ("proposal-%d" % len(list(project.base.glob("proposal-*"))))
    project.git("fetch", "-q", "origin")
    project.git("worktree", "add", "-q", "--detach", tree, "origin/main")
    for path, text in files.items():
        if text is None:
            project.git("rm", "-q", path, cwd=tree)
        else:
            project.write(path, text, tree)
    head = project.commit(title, tree)
    project.git("push", "-q", "-f", "origin", "HEAD:refs/pull/%d/head" % number, cwd=tree)
    project.git("worktree", "remove", "--force", tree)
    pull = delivery.Pull({"number": number, "title": title, "state": "OPEN", "headRefOid": head, "headRefName": branch, "baseRefName": "main"})
    with delivery.scratch(project.root, teamlib.ProjectMap.load(project.root)) as place:
        tip = place.default_tip()
        place.check_out(pull)
        return delivery.judge_rules(project.root, place, pull, place.changed(place.fork(tip, head), head))
