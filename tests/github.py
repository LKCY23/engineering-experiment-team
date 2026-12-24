"""A GitHub of its own for a test: `gh` for the pull requests of a project, whose remote is a folder.

`FakeGitHub(project)` puts a `gh` first in the path. A pull request is a branch of the remote; merging one makes the squash
commit on the remote's default branch, as GitHub does, and `refs/pull/<n>/head` stays. What GitHub decides differently can be
set for each pull request: its checks, a push that comes between, a merge that answers with an error, a landing that differs.
"""
from __future__ import annotations

import json
import sys

import fixtures

GREEN = [{"name": name, "conclusion": "SUCCESS"} for name in ("tests", "team-check", "review-gate")]

SCRIPT = r'''#!%(python)s
import json, os, subprocess, sys, tempfile
BASE = %(base)r
STATE = BASE + "/github.json"
REMOTE = BASE + "/remote.git"
args = sys.argv[1:]
open(BASE + "/gh.log", "a").write(" ".join(args) + "\n")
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
        self._write({"pulls": {}, "answers": {}})
        project.bin.mkdir(exist_ok=True)
        script = project.bin / "gh"
        script.write_text(SCRIPT % {"python": sys.executable, "base": str(project.base),
                                    "check": str(fixtures.ROOT / "tools" / "check.py")}, encoding="utf-8")
        script.chmod(0o755)

    def _write(self, data):
        self.state.write_text(json.dumps(data), encoding="utf-8")

    def _read(self):
        return json.loads(self.state.read_text(encoding="utf-8"))

    def answer(self, **answers):
        """Fixed answers for other commands, by the words they begin with (`_` for a blank)."""
        data = self._read()
        data["answers"].update({words.replace("_", " "): answer for words, answer in answers.items()})
        self._write(data)

    def open(self, number, branch, title, tree=None, task=None, checks=None, draft=False, **more):
        """A pull request of a branch that is on the remote. A task's body is what the check tool prints in `tree`."""
        data = self._read()
        data["pulls"][str(number)] = dict({"number": number, "title": title, "state": "OPEN", "isDraft": draft, "headRefName": branch,
                                           "baseRefName": "main", "statusCheckRollup": GREEN if checks is None else checks, "body": "",
                                           "mergeCommit": None, "url": "https://github.com/owner/project/pull/%d" % number,
                                           "body_from": str(tree) if task else None, "task": task, "comments": []}, **more)
        self._write(data)
        return self.head(number)

    def set(self, number, **fields):
        data = self._read()
        data["pulls"][str(number)].update(fields)
        self._write(data)

    def pull(self, number):
        return self._read()["pulls"][str(number)]

    def head(self, number):
        pull = self.pull(number)
        ref = "refs/heads/" + pull["headRefName"] if pull["state"] == "OPEN" else "refs/pull/%d/head" % number
        return fixtures.run(["git", "--git-dir", self.project.remote, "rev-parse", ref], self.project.base).stdout.strip()

    def merge_by_hand(self, number):
        """What the author's click on GitHub does: a squash commit whose text is the pull request's own."""
        done = fixtures.run([self.project.bin / "gh", "pr", "merge", str(number), "--squash", "--match-head-commit", self.head(number)],
                            self.project.base)
        assert done.returncode == 0
        return self.pull(number)["mergeCommit"]["oid"]

    def merges(self):
        return [call for call in self.project.gh_calls() if call.startswith("pr merge")]
