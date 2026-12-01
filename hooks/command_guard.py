#!/usr/bin/env python3
"""Command guard of the Engineering Experiment Team: a hook that runs before every shell command.

It records a session's role when the session runs `role.py set`, and refuses the
commands that the task workflow reserves (docs/task-workflow.md, Sections 3, 10
and 13.4; docs/maintenance.md, Section 3.5).

It reads Claude Code's hook input on standard input. To refuse, it writes the
reason to standard error and exits with code 2; to allow, it exits with 0.
"""
from __future__ import annotations

import os
import sys

if sys.version_info < (3, 12):
    sys.stderr.write("[team command guard] this needs Python 3.12 or later, and was started with %d.%d (%s)\n"
                     % (sys.version_info[0], sys.version_info[1], sys.executable))
    sys.exit(2)

# A deployed file compiles nothing into the project: Python would leave `__pycache__/` beside
# `teamlib.py`, an untracked file inside the team's own folder.
sys.dont_write_bytecode = True

_HERE = os.path.dirname(os.path.abspath(__file__))
for _folder in (os.path.join(_HERE, os.pardir, os.pardir, "team"), os.path.join(_HERE, os.pardir, "tools")):
    if os.path.isfile(os.path.join(_folder, "teamlib.py")):
        sys.path.insert(0, os.path.abspath(_folder))
        break

import json  # noqa: E402
import re  # noqa: E402
import shlex  # noqa: E402
import subprocess  # noqa: E402
from pathlib import Path  # noqa: E402

import authorlib  # noqa: E402
import teamlib  # noqa: E402
from teamlib import Refusal  # noqa: E402

_OPERATORS = {";", "&&", "||", "|", "&", "|&", "(", ")", ";;"}
# A redirection and its target are no arguments of the command: `git push origin x 2>&1` pushes x.
_REDIRECTIONS = {">", ">>", "<", "<<", "<<<", ">&", "<&", "&>", "&>>", ">|", "<>"}
# The number of a file descriptor, written right before `<` or `>`, as in `2>&1` or `2>/dev/null`.
_DESCRIPTOR = re.compile(r"(?<![^\s;|&(])\d+(?=[<>])")
_WRAPPERS = {"sudo", "command", "env", "time", "nohup", "exec", "builtin"}
_ASSIGNMENT = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$", re.S)


def simple_commands(command):
    """The simple commands of a shell line, each as (words, assignments), in order.

    A shell line is split at `;`, `&&`, `||`, `|` and line breaks. Words that set a
    variable in front of a command are returned apart. A `bash -c "..."` is read through.
    """
    command = _DESCRIPTOR.sub("", command)
    try:
        lexer = shlex.shlex(command.replace("\n", " ; "), posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        tokens = list(lexer)
    except ValueError:
        tokens = re.split(r"\s+", re.sub(r"(\|\||&&|;|\|)", r" \1 ", command))
    found = []
    current = []
    for token in tokens + [";"]:
        if token in _OPERATORS:
            if current:
                found.extend(_unwrap(current))
            current = []
        elif token:
            current.append(token)
    return found


def _unwrap(words):
    assignments = []
    while words:
        match = _ASSIGNMENT.match(words[0])
        if match:
            assignments.append((match.group(1), match.group(2)))
            words = words[1:]
        elif words[0] in _WRAPPERS:
            words = words[1:]
        else:
            break
    if not words:
        return [([], assignments)]
    if words[0] == "export":
        for word in words[1:]:
            match = _ASSIGNMENT.match(word)
            if match:
                assignments.append((match.group(1), match.group(2)))
        return [(words, assignments)]
    if os.path.basename(words[0]) in ("bash", "sh", "zsh") and "-c" in words[1:]:
        inner = words[words.index("-c") + 1:]
        if inner:
            return [([], assignments)] + simple_commands(inner[0])
    return [(words, assignments)]


def without_redirections(words):
    """The words of a simple command without its redirections and their targets."""
    kept, skip = [], False
    for word in words:
        if skip:
            skip = False
        elif word in _REDIRECTIONS:
            skip = True
        else:
            kept.append(word)
    return kept


class Call:
    """One shell command that the guard judges: who runs it, where, and what it knows of the project."""

    def __init__(self, hook_input, root, pmap, folder):
        self.input = hook_input
        self.root = root
        self.pmap = pmap
        self.folder = folder
        self.role, self.task = teamlib.role_of(root, hook_input)
        self.session = hook_input.get("session_id", "")
        self.actions = []
        self.line = []

    @property
    def project(self):
        """The top folder of the worktree the command runs in."""
        return Path(teamlib.project_root(self.folder) or self.root)


# ---------------------------------------------------------------------------
# role.py set: the session's role is recorded here, under the session's id


def role_set_arguments(words):
    """The words after `role.py set`, or None if the command is not that."""
    for index, word in enumerate(words[:-1]):
        if os.path.basename(word) == "role.py" and words[index + 1] == "set":
            return words[index + 2:]
    return None


def check_role_set(call, arguments):
    if len(arguments) != 2:
        raise Refusal("`role.py set` takes a role and a task id: role.py set <role> <task id>")
    role, task = arguments
    if role not in teamlib.ROLES:
        raise Refusal("%r is not a role of the team. The roles are: %s" % (role, ", ".join(teamlib.ROLES)))
    if call.input.get("agent_id"):
        raise Refusal("a worker has the role of the session that started it and sets none; only a session sets a role. "
                      "Nothing is wrong: go on with your work")
    if not call.session:
        raise Refusal("the hook input names no session, so the role cannot be recorded")
    if teamlib.is_main_folder(call.folder):
        raise Refusal("this is the project's main folder, and every role's session works in a worktree of its own, "
                      "the Coordinator's included: start this session in its own worktree and set the role there")
    unlike = teamlib.unlike_the_main_folder(call.root)
    if unlike:
        raise Refusal("no role is set: " + unlike)
    marker = teamlib.read_marker(call.root, call.session)
    if marker and marker.get("role") != role:
        raise Refusal("this session is the %s. One session holds one role; a second role needs its own session"
                      % marker.get("role"))
    if role == "coordinator":
        if task != "records":
            raise Refusal("the Coordinator has no task: run `role.py set coordinator records`")
    elif task == "records":
        raise Refusal("only the Coordinator sets `records` in a task's place")
    elif not teamlib.TASK_ID.fullmatch(task):
        raise Refusal("%r is not a task id. A task id has the form S<stage>-T<number>, such as S1-T3" % task)
    elif not teamlib.task_on_board(call.folder, call.pmap, task):
        raise Refusal("the task %s is not on the board, on the default branch or on the branch `records`. "
                      "A role is set only for a task the Coordinator has listed" % task)
    barred = authorlib.mode(call.root).bars(task)
    if barred:
        raise Refusal("the task %s is not taken up now: %s" % (task, barred))
    call.actions.append(lambda: teamlib.write_marker(call.root, call.session, role, task))


# ---------------------------------------------------------------------------
# role.py decided, mode-reading and approval-reading: recorded here, because the guard knows which session calls


def role_arguments(words, subcommand):
    """The words after `role.py <subcommand>`, or None if the command is not that."""
    for index, word in enumerate(words[:-1]):
        if os.path.basename(word) == "role.py" and words[index + 1] == subcommand:
            return words[index + 2:]
    return None


def check_decided(call, arguments):
    if call.role != "coordinator" or call.input.get("agent_id"):
        raise Refusal("the Coordinator's session decides in the author's place, and no other and no worker")
    if len(arguments) != 3:
        raise Refusal("`role.py decided` takes the rule, the log entry, and one sentence in quotes that says what was "
                      "chosen and why: role.py decided A4 D-325 \"...\"")
    rule, entry, sentence = arguments
    if rule not in authorlib.RULES:
        raise Refusal("%r is none of the rules of the away mode: %s" % (rule, ", ".join(authorlib.RULES)))
    if not re.fullmatch(r"D-\d+", entry) or len(sentence.split()) < 4:
        raise Refusal("the entry is a number such as D-325, and the sentence says what was chosen and why")
    reserved = teamlib.ProjectMap.at(call.root, call.pmap.default_ref())
    why = authorlib.mode(call.root).rule(rule, reserved)
    if why:
        raise Refusal("nothing is decided in the author's place by %s: %s. The matter goes to the author" % (rule, why))
    call.actions.append(lambda: authorlib.decided(call.root, rule, entry, sentence, call.session))


def check_mode_reading(call, arguments):
    if call.role != "coordinator" or call.input.get("agent_id"):
        raise Refusal("the Coordinator's session reads the author's words on the away mode")
    mode = authorlib.mode(call.root)
    if not mode.away or not mode.unread:
        raise Refusal("there are no words of the author to read: %s. An end that stands is changed by the author, who types "
                      "the command again" % mode.line())
    try:
        found = authorlib.reading(arguments)
    except ValueError as error:
        raise Refusal(str(error))
    if not found:
        raise Refusal("a reading holds at least one part. Words that no part fits are kept with --watch")

    def record():
        data = dict(authorlib.raw_mode(call.root), **found)
        data.pop("unread", None)
        authorlib.set_mode(call.root, data)
    call.actions.append(record)


def check_approval_reading(call, arguments):
    if call.input.get("agent_id") or not authorlib.words_waiting(call.root, call.session):
        raise Refusal("there are no words of the author to read in this session: the author types /team-approve with words "
                      "first, and they wait for an hour")
    kinds = []
    numbers = iter(arguments)
    for word in numbers:
        if word.upper() == "PR":
            word = "PR" + next(numbers, "")
        match = re.fullmatch(r"(?:PR|#)(\d+)|(G-\d+)", word, re.I)
        if not match:
            raise Refusal("%r is no item. Items are PR 14 and G-1" % word)
        kinds.append(("PR", int(match.group(1))) if match.group(1) else ("G", match.group(2).upper()))
    if not kinds:
        raise Refusal("a reading names at least one item")
    board = ""
    for ref in (call.pmap.remote + "/records", "records", call.pmap.default_ref()):
        board = teamlib.show(call.root, ref, call.pmap.path("board")) or ""
        if board:
            break
    listed = " ".join(" ".join(row.values()) for row in teamlib.author_list(board) or [])
    reserved = teamlib.ProjectMap.at(call.root, call.pmap.default_ref())
    items, shown = [], []
    for kind, what in kinds:
        if kind == "G":
            if not re.search(r"\b%s\b" % what, listed):
                raise Refusal("%s is not on the author's list, and words select from it alone" % what)
            items.append({"kind": kind, "what": what})
            shown.append(what)
            continue
        if not re.search(r"(?:\bPR\s*#?|pull request )%d\b" % what, listed, re.I):
            raise Refusal("PR %d is not on the author's list, and words select from it alone" % what)
        data = json.loads(ask_gh(call, "pr", "view", str(what), "--json", "title,headRefOid,files"))
        names = [item.get("path", "") for item in data.get("files") or []]
        classes = sorted({group for name in names for group in reserved.reserved_classes(name)})
        if "R1" in classes:
            raise Refusal("PR %d changes the team's own rules (R1). It is approved by its number, and never by words" % what)
        items.append({"kind": kind, "what": what, "at": data.get("headRefOid", "")})
        shown.append("PR %d \"%s\" at commit %s (%s)" % (what, data.get("title"), data.get("headRefOid", "")[:7],
                                                          ", ".join(classes) or "no reserved path"))
    call.actions.append(lambda: authorlib.keep_reading(call.root, call.session, items, shown))


# ---------------------------------------------------------------------------
# rules for every session


def words_in(words, entry):
    """Whether a command holds the words of an entry of the project map, one after another."""
    wanted = shlex.split(entry)
    if not wanted:
        return False

    def same(word, want):
        return word == want or os.path.normpath(word) == os.path.normpath(want)

    for start in range(len(words) - len(wanted) + 1):
        if all(same(words[start + offset], want) for offset, want in enumerate(wanted)):
            return True
    return False


_MODEL_VARIABLE = re.compile(r"CLAUDE_CODE_(EFFORT_LEVEL|SUBAGENT_EFFORT|SUBAGENT_MODEL)|ANTHROPIC_(DEFAULT_)?[A-Z_]*MODEL")


def check_for_everyone(call, words, assignments):
    if words and os.path.basename(words[0]) == "claude" and any(re.match(r"\s*/team-", word) for word in words[1:]):
        raise Refusal("a command of the team is typed by a person, in a session, and by no program")
    for name, _ in assignments:
        if _MODEL_VARIABLE.fullmatch(name):
            raise Refusal("the command sets %s. Model and effort are set through the team's model policy and "
                          "Claude Code's own settings, which only the author changes" % name)
    for word in words:
        if teamlib.MARKER_FOLDER in word:
            raise Refusal("the command names the folder of the role markers, which no command reads or writes. A role is "
                          "set with `role.py set`. The report that the team kept of a worker is printed by "
                          "`python3 .claude/team/check.py --workers <worker id>`")
        if teamlib.AUTHOR_FOLDER in word:
            raise Refusal("the command names the folder that holds what the author typed, which no command reads or "
                          "writes")
    for entry in call.pmap.commands("never"):
        if words_in(words, entry):
            raise Refusal("`%s` is on the project's list of commands that are never run" % entry)


# ---------------------------------------------------------------------------
# gh


def option_value(words, *names):
    """The value of an option, given as `--name value` or `--name=value`."""
    for index, word in enumerate(words):
        if word in names and index + 1 < len(words):
            return words[index + 1]
        for name in names:
            if word.startswith(name + "="):
                return word[len(name) + 1:]
    return None


def on_team_repository(call, words):
    team = call.pmap.data.get("team_repository") or ""
    return bool(team) and team != "TODO" and any(team in word for word in words)


def requests_in_line(call):
    """The requests whose issue part this command line prints with `check.py --request ... --issue-body`."""
    found = []
    for words, _ in call.line:
        if any(os.path.basename(word) == "check.py" for word in words) and "--issue-body" in words:
            request = option_value(words, "--request")
            if request:
                found.append(request)
    return found


# What the Coordinator reads in the team repository, to close a request from the release that holds its change or
# from the issue that was closed without one (docs/maintenance.md, Section 3.7). These commands change nothing.
READS_OF_THE_TEAM = (("release", "view"), ("release", "list"), ("issue", "view"))


def check_team_repository(call, words):
    refusal = ("the only thing done in the team repository is one issue for one approved request, opened by the "
               "Coordinator with `check.py --request <id> --issue-body | gh issue create --repo <team repository> ...`; "
               "the Coordinator also reads there, with `gh release view`, `gh release list` and `gh issue view`")
    if os.path.basename(words[0]) == "gh" and tuple(words[1:3]) in READS_OF_THE_TEAM:
        if call.role != "coordinator":
            raise Refusal("only the Coordinator reads the team repository; " + refusal)
        return
    if os.path.basename(words[0]) != "gh" or words[1:3] != ["issue", "create"]:
        raise Refusal("this command acts on the team repository; " + refusal)
    if call.role != "coordinator":
        raise Refusal("only the Coordinator files a request; " + refusal)
    requests = requests_in_line(call)
    if len(requests) != 1:
        raise Refusal("the issue must be the issue part of exactly one request; " + refusal)
    request = requests[0]
    path = call.project / call.pmap.path("requests") / (request + ".md")
    if not path.is_file():
        raise Refusal("there is no request %s in %s" % (request, call.pmap.path("requests")))
    header, _ = teamlib.split_record(path.read_text(encoding="utf-8"))
    if header.get("status") != "approved":
        raise Refusal("the request %s has the status %r. Only a request the author has approved is filed"
                      % (request, header.get("status")))
    if header.get("issue"):
        raise Refusal("the request %s has already been filed, as issue %s. A request is filed once"
                      % (request, header.get("issue")))
    # The filing is judged by what GitHub holds, not by a note of this guard: a `gh issue create` that
    # fails after the guard allowed it (a missing label, the network) leaves nothing filed, and may be
    # run again. The issues are listed, not searched: the search index lags behind a new issue.
    own = "%s/%s.md" % (call.pmap.path("requests"), request)
    label = "project %s," % call.pmap.data.get("project_label")
    listed = ask_gh(call, "issue", "list", "--repo", call.pmap.data.get("team_repository"), "--state", "all",
                    "--limit", "500", "--json", "number,body")
    try:
        issues = json.loads(listed or "[]")
    except ValueError:
        raise Refusal("the guard could not read GitHub's list of issues, so it refuses")
    for issue in issues:
        body = issue.get("body") or ""
        if own in body and label in body:
            raise Refusal("the request %s has already been filed, as issue %s. Record its number and the status "
                          "`filed` in the request. A request is filed once" % (request, issue.get("number")))


def ask_gh(call, *arguments):
    try:
        done = subprocess.run(["gh"] + list(arguments), cwd=call.folder, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Refusal("the guard could not ask GitHub (%s), so it refuses" % error)
    if done.returncode != 0:
        raise Refusal("the guard could not ask GitHub (gh %s: %s), so it refuses"
                      % (" ".join(arguments), done.stderr.strip() or "exit code %d" % done.returncode))
    return done.stdout


def check_delegations(call, number, reserved):
    """A pull request that changes the delegations file: the author's, where it does more than propose, withdraw, or
    put in force what the author approved."""
    path = reserved.path("delegations")
    head = ask_gh(call, "pr", "view", *(number + ["--json", "headRefOid", "--jq", ".headRefOid"])).strip()
    after = ask_gh(call, "api", "repos/{owner}/{repo}/contents/%s?ref=%s" % (path, head),
                   "-H", "Accept: application/vnd.github.raw+json")
    before = teamlib.show(call.root, call.pmap.default_ref(), path) or ""
    found = teamlib.delegation_edits(before, after, lambda text: authorlib.approved(call.root, text))
    if found:
        raise Refusal("this pull request is reserved: in the delegations file, %s. The author merges it. Put it on the "
                      "author's list: /team-approve G-<number> approves an entry" % "; ".join(found[:6]))


def check_open_for_away(call, words, number, files, reserved, touched):
    """Rule A3: while the author is away, the Coordinator merges a reserved pull request. What waits is what touches a
    hard limit, the team's own rules and held-out data, and what the project map keeps waiting. The commit is named, so
    that nothing is merged that was pushed after the review, and the merge is recorded for the author's review."""
    kept = authorlib.away_of(reserved).get("wait", [])
    closed = [name for name in files if teamlib.matches_any(name, reserved.sealed) or reserved.reserved_classes(name)
              and (set(authorlib.NEVER_AWAY) & set(reserved.reserved_classes(name)) or teamlib.matches_any(name, kept))]
    why = "it changes %s" % "; ".join(touched[:8])
    here = authorlib.mode(call.root).rule("A3", reserved)
    if closed or here:
        raise Refusal("this pull request is reserved: %s. The author merges it%s. Put it on the author's "
                      "list with its classes and the log entries it rests on"
                      % (why, " in every mode, because of %s" % ", ".join(sorted(closed)[:4]) if closed else ": " + here))
    commit = option_value(words, "--match-head-commit")
    pull = json.loads(ask_gh(call, "pr", "view", *(number + ["--json", "number,title,headRefOid"])))
    head = pull.get("headRefOid", "")
    if not commit or commit != head:
        raise Refusal("this pull request is reserved: %s. While the author is away you merge it at exactly the commit that "
                      "the review passed: add --match-head-commit %s" % (why, head))
    call.actions.append(lambda: authorlib.decided(
        call.root, "A3", "PR %s" % pull.get("number"),
        "\"%s\" at %s; it changes %s" % (pull.get("title"), head[:7], "; ".join(touched[:4])), call.session))


def check_merge(call, words):
    refusal = ("No role merges a pull request. The one exception: the Coordinator switches on auto-merge with "
               "`gh pr merge <number> --auto --squash`, for a pull request that touches no reserved path, and while the "
               "author is away for a reserved one as well")
    if call.role != "coordinator":
        raise Refusal(refusal)
    if "--auto" not in words or "--squash" not in words:
        raise Refusal(refusal)
    if any(word in words for word in ("--admin", "--merge", "--rebase", "--disable-auto")):
        raise Refusal(refusal)
    commit = option_value(words, "--match-head-commit")
    named = [word for word in words[3:] if not word.startswith("-") and word != commit]
    arguments = ["pr", "view"] + named[:1] + ["--json", "files", "--jq", ".files[].path"]
    files = [name for name in ask_gh(call, *arguments).split("\n") if name]
    reserved = teamlib.ProjectMap.at(call.root, call.pmap.default_ref())
    touched = sorted({name + " (" + ", ".join(classes) + ")" for name in files
                      for classes in [reserved.reserved_classes(name)] if classes})
    if touched:
        check_open_for_away(call, words, named[:1], files, reserved, touched)
    if reserved.data.get("paths", {}).get("delegations") in files:
        check_delegations(call, named[:1], reserved)
    notes = [name for name in files if teamlib.is_stage_note(reserved, name)]
    if notes:
        head = ask_gh(call, "pr", "view", *(named[:1] + ["--json", "headRefName", "--jq", ".headRefName"])).strip()
        if head == "records":
            raise Refusal("this pull request is reserved: it sets a stage note to accepted (%s), and the author's "
                          "merge is the acceptance. Put it on the author's list" % ", ".join(notes[:3]))


def check_accept_note(call):
    if call.role != "coordinator":
        raise Refusal("only the Coordinator sets a stage note to accepted: at the close of a stage, on the branch "
                      "`records`, once the log holds the author's acceptance")


def check_gh(call, words):
    if len(words) < 2:
        return
    if on_team_repository(call, words):
        check_team_repository(call, words)
        return
    group = words[1]
    action = words[2] if len(words) > 2 else ""
    if group == "auth":
        raise Refusal("`gh auth` changes how this machine signs in to GitHub. Only the author does that")
    if group == "pr" and action == "merge":
        check_merge(call, words)
    if group in ("pr", "issue") and action == "edit":
        removed = option_value(words, "--remove-label") or ""
        if "needs-author" in removed.split(","):
            raise Refusal("the label `needs-author` marks a reserved pull request. Nobody removes it")
    if group == "label" and action == "delete" and "needs-author" in words:
        raise Refusal("the label `needs-author` marks a reserved pull request. Nobody deletes it")
    if group == "repo" and action in ("edit", "delete", "rename", "archive", "unarchive", "deploy-key"):
        raise Refusal("`gh repo %s` changes the repository itself. Only the author changes its settings" % action)
    if group in ("ruleset", "secret", "variable") and action not in ("list", "view", "check", "get", ""):
        raise Refusal("`gh %s %s` changes a setting of the repository. Only the author does that" % (group, action))
    if group == "api":
        method = (option_value(words, "-X", "--method") or "").upper()
        writes = any(word in ("-f", "-F", "--field", "--raw-field", "--input") or
                     word.startswith(("--field=", "--raw-field=", "--input=")) for word in words)
        if method not in ("", "GET") or (writes and method != "GET"):
            raise Refusal("this `gh api` call changes something on GitHub. Settings, protection, rulesets, labels "
                          "and collaborators are the author's; use the `gh pr` and `gh issue` commands for the rest")


# ---------------------------------------------------------------------------
# git push


def git_subcommand(call, words):
    """The git command and its arguments, with `-C <folder>` followed."""
    folder = call.folder
    index = 1
    while index < len(words):
        word = words[index]
        if word == "-C" and index + 1 < len(words):
            folder = os.path.normpath(os.path.join(folder, os.path.expanduser(words[index + 1])))
            index += 2
        elif word in ("-c", "--git-dir", "--work-tree") and index + 1 < len(words):
            index += 2
        elif word.startswith("-"):
            index += 1
        else:
            return word, words[index + 1:], folder
    return None, [], folder


def check_push(call, arguments, folder):
    if call.role and teamlib.session_of(call.root, call.input)[1]:
        raise Refusal("a worker in a worktree of its own pushes nothing. Its session merges the worker's branch into "
                      "the task's branch and pushes that. Say in your report what you committed")
    begun = teamlib.unfinished(folder) if call.role else None
    if begun:
        raise Refusal("a %s is unfinished in this worktree: finish it, or go back with `git %s --abort`, and run the "
                      "check tool, before anything is pushed" % (begun, begun))
    options = [word for word in arguments if word.startswith("-")]
    names = [word for word in arguments if not word.startswith("-")]
    for option in options:
        if option in ("-f", "--force", "--force-if-includes", "--mirror", "--all") or option.startswith("--force-with-lease"):
            raise Refusal("`git push %s` is never run: nothing is force-pushed, and a push names its one branch" % option)
        if not option.startswith("--") and "f" in option[1:]:
            raise Refusal("`git push %s` is a forced push. Nothing is force-pushed" % option)
    remote = names[0] if names else call.pmap.remote
    refspecs = names[1:]
    if call.role and remote != call.pmap.remote:
        raise Refusal("a push to %s leaves the machine's boundary: a role pushes only to the project's own remote, %s"
                      % (remote, call.pmap.remote))
    current = teamlib.git(folder, "symbolic-ref", "--quiet", "--short", "HEAD", check=False)
    if not refspecs:
        if not current:
            raise Refusal("a push from a detached checkout must name its branch: git push %s HEAD:<branch>" % remote)
        refspecs = [current]
    for refspec in refspecs:
        if refspec.startswith("+"):
            raise Refusal("`+%s` is a forced push. Nothing is force-pushed" % refspec[1:])
        source, _, target = refspec.partition(":")
        target = target or source
        if target in ("HEAD", "@"):
            target = current
        target = target.replace("refs/heads/", "")
        if target == call.pmap.default_branch:
            raise Refusal("nothing is pushed to the default branch, %s. Work reaches it by a pull request"
                          % call.pmap.default_branch)
        if target == "records" and call.role and call.role != "coordinator":
            raise Refusal("only the Coordinator pushes the branch `records`, which holds the team's own records. "
                          "You are the %s: what you have for the records goes to the Coordinator in a message" % call.role)
        if call.role:
            check_holder(call, target, folder)


def check_holder(call, branch, folder):
    task_id = teamlib.task_of_branch(branch)
    if task_id is None or re.search(r"-w\d+$", branch):
        return
    remote = teamlib.Task.at(call.root, call.pmap, task_id, call.pmap.remote + "/" + branch)
    if remote.exists():
        holder = remote.holder()
        owner = remote.brief().get("owner")
        if holder is None:
            raise Refusal("the task %s has passed. After a pass nobody pushes, so that exactly the reviewed "
                          "state is merged" % task_id)
    else:
        project = teamlib.project_root(folder) or call.root
        owner = teamlib.Task.in_worktree(project, call.pmap, task_id).brief().get("owner")
        holder = owner or "the owner"
        if owner is None and call.role not in ("reviewer", "coordinator"):
            return
    if call.role != holder:
        raise Refusal(
            "only the holder pushes to a task's branch. The holder of %s is the %s, by the newest record on %s/%s; "
            "you are the %s. If the remote has moved, fetch first"
            % (task_id, holder, call.pmap.remote, branch, call.role))


# ---------------------------------------------------------------------------
# launching runs


def check_launch(call, entry):
    refusal = ("`%s` is a launch command. Runs are launched only by the Experimenter, from a launch worktree "
               "checked out at the pinned commit (the Experimenter's role file: the pin and the snapshot)" % entry)
    if call.role != "experimenter" or not call.task or call.task == "records":
        raise Refusal(refusal + ". This session is %s" % ("the " + call.role if call.role else "outside the team"))
    worktree = teamlib.worktree_root(call.folder)
    if worktree is None:
        raise Refusal(refusal)
    try:
        pinned = teamlib.pin(worktree, call.pmap, call.task)
    except teamlib.TeamError as error:
        raise Refusal(refusal + ". " + str(error))
    if teamlib.git(worktree, "symbolic-ref", "--quiet", "HEAD", check=False):
        raise Refusal(refusal + ". This worktree is on a branch; a launch worktree is detached: "
                      "git switch --detach " + pinned[:12])
    head = teamlib.git(worktree, "rev-parse", "HEAD")
    if head != pinned:
        raise Refusal(refusal + ". This worktree is at %s, and the pinned commit of %s is %s"
                      % (head[:12], call.task, pinned[:12]))
    dirty = [line[3:] for line in teamlib.git(worktree, "status", "--porcelain").split("\n")
             if line and teamlib.changes_a_run(line[3:].split(" -> ")[-1].strip('"'), call.pmap)]
    if dirty:
        raise Refusal(refusal + ". This worktree holds changes to code or configurations that are not in the "
                      "pinned commit: " + ", ".join(dirty[:8]))


# ---------------------------------------------------------------------------
# the `git` commands that run outside the sandbox (docs/protection.md, Sections 4 and 7)

# Options with which `git pull` and `git push` start a program of the caller's choice.
STARTS_A_PROGRAM = ("--upload-pack", "--receive-pack", "--exec")


def check_outside(call, subcommand, rest, assignments):
    """Where the sandbox is on, one of the nine `git` commands runs outside it, so it may not start another program."""
    if assignments:
        raise Refusal("`git %s` runs outside Claude Code's sandbox here, so no variable is set in front of it: "
                      "a variable such as GIT_SSH_COMMAND would start a program outside the sandbox. Run it without %s"
                      % (subcommand, ", ".join(name for name, _ in assignments)))
    for word in rest:
        if word.split("=", 1)[0] in STARTS_A_PROGRAM:
            raise Refusal("`git %s %s` would start a program outside Claude Code's sandbox. The protocol never needs it"
                          % (subcommand, word.split("=", 1)[0]))


BRANCH_FILTERS = ("--list", "-l", "--contains", "--no-contains", "--merged", "--no-merged", "--points-at")
BRANCH_SHOWS = BRANCH_FILTERS + ("--show-current", "-a", "--all", "-r", "--remotes", "-v", "-vv", "--verbose", "--format",
                                 "--sort", "--column", "--no-column", "--color", "--no-color")


def only_lists(arguments):
    """Whether these arguments of `git branch` only list branches."""
    options = [word.split("=", 1)[0] for word in arguments if word.startswith("-")]
    names = [word for word in arguments if not word.startswith("-")]
    return all(option in BRANCH_SHOWS for option in options) and \
        (not names or any(option in BRANCH_FILTERS for option in options))


def check_a_worker_s_place(call, subcommand, rest, folder, words):
    """A worker's `git` command that runs outside the sandbox acts in the worker's own folder and nowhere else.

    Inside the sandbox a shell command writes only in the folder it runs in. These commands run outside it, and
    `git -C <another worktree> restore <file>` would change a file of another session.
    """
    home = teamlib.worker_home(call.root, call.input)
    here = teamlib.project_root(folder)
    named = [word for word in words[1:len(words) - len(rest) - 1] if word.split("=", 1)[0] in ("--work-tree", "--git-dir")]
    if here is None or home is None or os.path.realpath(str(here)) != os.path.realpath(str(home)) or named:
        raise Refusal("`git %s` runs outside Claude Code's sandbox, and a worker runs it only in the folder it works in, "
                      "%s, not %s. Say in your report what is to be done elsewhere"
                      % (subcommand, home, "with `%s`" % named[0].split("=", 1)[0] if named else "in " + str(here or folder)))


# The options with which `git switch` and `git checkout` make a branch, and those among them that move one that exists.
MAKES_A_BRANCH = {"switch": ("c", "C", "--create", "--force-create", "--orphan"), "checkout": ("b", "B", "--orphan")}
MOVES_A_BRANCH = ("C", "B", "--force-create", "--orphan")


def branch_made(subcommand, rest):
    """The branch that `git switch` or `git checkout` would make, and the option that makes it; (None, None) if none."""
    makes = MAKES_A_BRANCH.get(subcommand, ())
    for index, word in enumerate(rest):
        if word == "--":
            break
        following = rest[index + 1] if index + 1 < len(rest) else ""
        if word.startswith("--"):
            option, _, value = word.partition("=")
            if option in makes:
                return value or following, option
        elif word.startswith("-"):
            for place, letter in enumerate(word[1:], start=1):
                if letter in makes:
                    return word[place + 1:] or following, letter
    return None, None


def check_a_worker_s_branches(call, subcommand, rest):
    """A worker works on the one branch it was given: it makes, moves and deletes no branch, and no worktree.

    Branches are shared by all the worktrees of a repository, with the sandbox on or off, and the worker's
    session looks for its work on the branch that the team's record names.
    """
    record = teamlib.read_worker(call.root, call.input.get("agent_id") or "") or {}
    own = record.get("branch")
    if subcommand == "branch" and not only_lists(rest):
        raise Refusal("`git branch %s`: a worker makes, moves and deletes no branch. Branches are shared by all the "
                      "worktrees, and another worker's work may lie on one. You work on the branch you were given; "
                      "your session deletes a worker's branch after it merged it" % " ".join(rest[:2]))
    made, option = branch_made(subcommand, rest)
    if option:
        there = bool(own) and teamlib.git_ok(call.root, "rev-parse", "--verify", "--quiet", "refs/heads/" + own)
        if own and made == own and not there and option not in MOVES_A_BRANCH:
            return  # the one branch the worker was given, where the team could not make it at the worker's start
        raise Refusal("`git %s %s %s`: a worker makes, moves and deletes no branch. Branches are shared by all the "
                      "worktrees, and your session looks for your work on one branch only. %s"
                      % (subcommand, ("-" if len(option) == 1 else "") + option, made,
                         "That branch is `%s`, and it exists: `git switch %s`, as a call of its own, puts you on it" % (own, own)
                         if there else "That branch is `%s`" % own if own else "You work on the branch you were given"))
    if subcommand == "worktree" and rest[:1] != ["list"]:
        raise Refusal("`git worktree %s`: a worker adds, moves and removes no worktree. Its session closes the "
                      "worker's own, with the commands that `python3 .claude/team/check.py --workers` prints"
                      % " ".join(rest[:1]))


def check_a_kept_report(call, words):
    """A worker reads no kept report: that of another worker is no part of what its session gave it."""
    for index, word in enumerate(words):
        named = word.startswith("--workers=") or (word == "--workers" and index + 1 < len(words)
                                                  and not words[index + 1].startswith("-"))
        if named:
            raise Refusal("`check.py --workers <worker id>` prints the report that the team kept of a worker, for the "
                          "session that started it. A worker reads none: work from what your session gave you, and say "
                          "in your report what you lack")


def check_retry(call):
    """Where the sandbox is on and the map allows no retry, no command is run again outside it."""
    if (call.input.get("tool_input") or {}).get("dangerouslyDisableSandbox") and call.pmap.sandbox_on \
            and not call.pmap.sandbox.get("retry"):
        raise Refusal("a command that the sandbox refused is not run again outside it: the project map's "
                      "`sandbox.retry` is false. Report what was refused, with its message, to the Coordinator")


# ---------------------------------------------------------------------------


def check(call, words, assignments):
    check_for_everyone(call, words, assignments)  # every word, a redirection's target included
    words = without_redirections(words)
    if not words:
        return
    arguments = role_set_arguments(words)
    if arguments is not None:
        check_role_set(call, arguments)
        return
    for subcommand, judge in (("decided", check_decided), ("mode-reading", check_mode_reading),
                              ("approval-reading", check_approval_reading)):
        arguments = role_arguments(words, subcommand)
        if arguments is not None:
            judge(call, arguments)
            return
    if any(os.path.basename(word) == "check.py" for word in words) and \
            any(word == "--accept-note" or word.startswith("--accept-note=") for word in words):
        check_accept_note(call)
    if call.role and call.input.get("agent_id") and any(os.path.basename(word) == "check.py" for word in words):
        check_a_kept_report(call, words)
    program = os.path.basename(words[0])
    if program == "gh":
        check_gh(call, words)
    elif program == "git":
        subcommand, rest, folder = git_subcommand(call, words)
        worker = bool(call.role) and bool(call.input.get("agent_id"))
        if call.pmap.sandbox_on and subcommand in teamlib.GIT_OUTSIDE:
            check_outside(call, subcommand, rest, assignments)
            if worker:
                check_a_worker_s_place(call, subcommand, rest, folder, words)
        if worker:
            check_a_worker_s_branches(call, subcommand, rest)
        if on_team_repository(call, words):
            check_team_repository(call, words)
        elif subcommand == "push":
            check_push(call, rest, folder)
    for entry in call.pmap.commands("launch"):
        if words_in(words, entry):
            check_launch(call, entry)


def decide(hook_input):
    command = (hook_input.get("tool_input") or {}).get("command") or ""
    folder = hook_input.get("cwd") or os.getcwd()
    root = teamlib.project_root(folder)
    if root is None:
        return  # not a project of the team
    pmap = teamlib.map_for(root, hook_input)
    teamlib.check_kind(root, hook_input)
    call = Call(hook_input, root, pmap, folder)
    check_retry(call)
    call.line = simple_commands(command)
    for words, assignments in call.line:
        plain = without_redirections(words)
        if plain and plain[0] == "cd" and len(plain) == 2:
            call.folder = os.path.normpath(os.path.join(call.folder, os.path.expanduser(plain[1])))
            continue
        check(call, words, assignments)
    for action in call.actions:
        action()


if __name__ == "__main__":
    sys.exit(teamlib.run_guard(decide, "command guard"))
