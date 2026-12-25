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

import contextlib  # noqa: E402
import fnmatch  # noqa: E402
import json  # noqa: E402
import re  # noqa: E402
import shlex  # noqa: E402
import subprocess  # noqa: E402
import types  # noqa: E402
from pathlib import Path  # noqa: E402

import authorlib  # noqa: E402
import slots  # noqa: E402
import teamlib  # noqa: E402
from teamlib import Refusal  # noqa: E402

_OPERATORS = {";", "&&", "||", "|", "&", "|&", "(", ")", ";;"}
# A redirection and its target are no arguments of the command: `git push origin x 2>&1` pushes x.
_REDIRECTIONS = {">", ">>", "<", "<<", "<<<", ">&", "<&", "&>", "&>>", ">|", "<>"}
# The number of a file descriptor, written right before `<` or `>`, as in `2>&1` or `2>/dev/null`.
_DESCRIPTOR = re.compile(r"(?<![^\s;|&(])\d+(?=[<>])")
_WRAPPERS = {"sudo", "command", "env", "time", "nohup", "exec", "builtin"}
_ASSIGNMENT = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$", re.S)

# A run of shell punctuation is one token to shlex, as `)&&` is; here it becomes its operators.
_PUNCTUATION = re.compile(r"&>>|&>|>>|>\||>&|<<<|<<|<&|<>|[<>]|&&|\|\||\|&|;;|[;&|()]")
# A here-document: its end may be written `EOF`, `'EOF'`, `"EOF"` or `\EOF`, and with `<<-` its end may follow tabs.
_HEREDOC = re.compile(r"(?<!<)<<(?P<tabs>-?)[ \t]*['\"\\]?(?P<end>[A-Za-z_][\w.-]*)['\"]?(?P<rest>[^\n]*)\n"
                      r"(?P<text>.*?)^(?(tabs)\t*)(?P=end)$", re.S | re.M)
_A_SHELL_READS = re.compile(r"(^|[\s;|&(])(bash|sh|zsh)\b[^|;&\n]*$")
_INTO_A_SHELL = re.compile(r"[^\n]*\|\s*(bash|sh|zsh)\b")
_LINE_END = "\ue000"  # a line break, as a token of its own: a comment ends there
ENTER, LEAVE = object(), object()


def without_heredocs(command):
    """A shell line without the text of its here-documents, and those texts. One that a shell reads stays in the line."""
    texts = []

    def without(match):
        before = command[command.rfind("\n", 0, match.start()) + 1:match.start()]
        if _A_SHELL_READS.search(before) or _INTO_A_SHELL.match(match.group("rest")):
            return match.group("rest") + "\n" + match.group("text")
        texts.append(match.group("text"))
        return match.group("rest")

    while True:
        command, found = _HEREDOC.subn(without, command, count=1)
        if not found:
            return command, texts


def simple_commands(command):
    """The simple commands of a shell line, each as (words, assignments), in order.

    A shell line is split at `;`, `&&`, `||`, `|` and line breaks. Words that set a variable in front of a command are
    returned apart. A `bash -c "..."` is read through.
    """
    return [item for item in scoped_commands(command) if isinstance(item, tuple)]


def scoped_commands(command, raw=False):
    """The same, with ENTER and LEAVE around what a subshell or a `bash -c` runs, and the operators between.

    This is no parser of the shell: a quoted bracket counts like any other. So what is found here makes the guard less
    sure of where a command acts, and never surer (see `placed_commands`).
    """
    command = _DESCRIPTOR.sub("", command).replace("\n", " %s " % _LINE_END)
    try:
        lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        lexer.commenters = ""  # shlex would drop everything after a comment; it ends with its line
        tokens = list(lexer)
    except ValueError:
        tokens = re.sub(r"(\|\||&&|;|\||[()])", r" \1 ", command).split()
    found, current, comment = [], [], False
    for token in tokens + [_LINE_END]:
        if token == _LINE_END:
            token, comment = ";", False
        elif comment or token.startswith("#"):
            comment = True
            continue
        punctuation = token and not token.strip("();<>|&")
        for part in _PUNCTUATION.findall(token) if punctuation else [token.replace(_LINE_END, "\n")]:
            if part in _OPERATORS:
                if current:
                    found.extend([(list(current), [])] if raw else _unwrap(current))
                current = []
                found.append(ENTER if part == "(" else LEAVE if part == ")" else part)
            elif part:
                current.append(part)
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
            return [([], assignments), ENTER] + scoped_commands(inner[0]) + [LEAVE]
    return [(words, assignments)]


def as_the_file(words):
    """`eet role set ...` as the call of the file that it runs. Every rule below reads a tool of the team by its file."""
    for index, word in enumerate(words[:-1]):
        if os.path.basename(word) == "eet" and words[index + 1] in teamlib.TOOLS and os.path.basename(words[0]) not in _READERS:
            return words[:index] + ["python3", str(teamlib.OWN / (words[index + 1] + ".py"))] + words[index + 2:]
    return words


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
        self.session = hook_input.get("session_id", "")
        self.problem = slots.standing(root, self.session, slots.started_as(hook_input))  # why this session does nothing for the team now
        try:
            self.role, self.task = teamlib.role_of(root, hook_input)
        except Refusal:
            self.role = self.task = None  # a damaged marker, which is the problem: reading goes on all the same
        self.actions = []
        self.line = []
        self.sure = True        # whether `folder` is where the next command acts, as far as the text tells
        self.may_be_text = False  # whether what is read may be the text of a here-document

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


# In the plugin the command stands alone: the role holds from the next call on, so what stands behind it, or before it in the same
# line, would run in a session that is one of the team's already and was judged as none, or would keep the role from being set.
_ROLE_SET = re.compile(r"""(?:cd[ ]+(?:'[^'\n]*'|"[^"$`\\\n]*"|[^\s'"$`;&|<>(){}*?\\]+)[ ]*&&[ ]*)?(?:command[ ]+)?(?:[\w./~-]*/)?eet[ ]+role[ ]+set[ ]+[\w:-]+[ ]+[\w-]+""")


def check_role_set(call, arguments):
    if len(arguments) != 2:
        raise Refusal("`role.py set` takes a role and a task id: role.py set <role> <task id>")
    role, task = teamlib.bare(arguments[0]), arguments[1]
    if role not in teamlib.ROLES:
        raise Refusal("%r is not a role of the team. The roles are: %s" % (role, ", ".join(teamlib.ROLES)))
    if call.input.get("agent_id"):
        raise Refusal("a worker has the role of the session that started it and sets none; only a session sets a role. "
                      "Nothing is wrong: go on with your work")
    if not call.session:
        raise Refusal("the hook input names no session, so the role cannot be recorded")
    if teamlib.as_plugin() and not _ROLE_SET.fullmatch(str((call.input.get("tool_input") or {}).get("command") or "").strip()):
        raise Refusal("a role is set by a call of its own: `eet role set %s %s`, with nothing before it but `cd <your worktree> &&`, and "
                      "nothing behind it. Then go on in the next call" % (role, task))
    here = teamlib.project_root(call.folder)  # of this moment: a later `cd` in the same call does not move it
    if here is None:
        raise Refusal("no role is set: %s lies in no project of the team. A role is set in the session's own worktree of the project" % call.folder)
    if teamlib.is_main_folder(here):
        raise Refusal("this is the project's main folder, and every role's session works in a worktree of its own, "
                      "the Coordinator's included: start this session in its own worktree and set the role there")
    begun = os.environ.get("CLAUDE_PROJECT_DIR")
    if not all(teamlib.same_repository(here, place) for place in [call.root] + ([begun] if begun else [])):
        raise Refusal("no role is set: this session was started outside the project that %s belongs to, and its rules would not follow it. "
                      "Start a session in a worktree of that project, and set the role there" % here)
    started = slots.started_as(call.input)
    if started and started != role:
        raise Refusal("this session was started as the %s, and it sets no other role. The %s needs a session of its own" % (started, role))
    state, marker = teamlib.marker_state(call.root, call.session)
    if state == "damaged":
        raise Refusal(teamlib.DAMAGED)
    check_release_of(call, marker)
    unlike = teamlib.unlike_the_main_folder(here)
    if unlike:
        raise Refusal("no role is set: " + unlike)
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
    elif "-V" in task:
        raise Refusal("%s: check tasks of the Reviewer's own (S<stage>-V<number>) are not used. Give the independent "
                      "check to another role as S<stage>-T<number>, reviewed at the normal gate" % task)
    elif not teamlib.task_on_board(call.folder, call.pmap, task):
        raise Refusal("the task %s is not on the board, on the default branch or on the branch `records`. "
                      "A role is set only for a task the Coordinator has listed" % task)
    barred = authorlib.mode(call.root).bars(task)
    if barred:
        raise Refusal("the task %s is not taken up now: %s" % (task, barred))
    check_what_it_rests_on(call, role, task, here)
    known = {"set_at": marker.get("set"), "slot": marker.get("slot")} if marker else {}
    try:
        slots.check_claim(here, call.session, role, task, here, **known)
    except slots.SlotError as why:
        raise Refusal("no role is set: %s" % why)

    def take():
        try:
            slots.claim(here, call.session, role, task, here, **known)
        except slots.SlotError as why:  # another session was faster by a moment
            raise Refusal("no role is set: %s" % why)
        teamlib.write_marker(here, call.session, role, task)
        if teamlib.as_plugin():
            with contextlib.suppress(OSError, teamlib.TeamError):  # it keeps a release from being taken away, and holds up no role
                import installed
                installed.remember(teamlib.main_folder(here))
    call.actions.append(take)


def check_release_of(call, marker):
    """A role is taken up with one release: the one the session began with, that the project uses, and that reads its records."""
    if not teamlib.as_plugin():
        return
    why = teamlib.beside_the_files(call.root) or (teamlib.other_version(marker) if marker else None)
    if why:
        raise Refusal("no role is set: " + why)
    import installed
    wanted, loaded = installed.chosen(teamlib.main_folder(call.root)), teamlib.loaded_version()
    if wanted and wanted != loaded:
        raise Refusal("no role is set: this project uses the release %s of the team, and this session has %s. The author starts the "
                      "session again: with `team-status` in a terminal, or from the project's team environment in the app" % (wanted, loaded))
    if call.pmap.record_format != teamlib.RECORD_FORMAT:
        raise Refusal("no role is set: the project's records have the form %s, and the release %s of the team reads the form %d"
                      % (call.pmap.record_format, loaded, teamlib.RECORD_FORMAT))


def check_what_it_rests_on(call, role, task, tree):
    """Nobody takes up a task whose brief names work that is not certified. Before there is a brief, nothing names it: then
    the brief is asked as it is committed or pushed (`check_a_new_brief`)."""
    if role in ("coordinator", "reviewer"):
        return
    refuse_what_is_held(call, teamlib.task_with_its_brief(call.root, tree, call.pmap, task), "the task %s is not taken up now" % task)


def refuse_what_is_held(call, task, what):
    needed = task.follow_inputs(call.pmap)[1]
    if needed:
        import delivery  # here and not above: it reads the whole check tool, and few commands need it
        held = delivery.what_holds(call.root, needed)
        if held:
            raise Refusal("%s: it rests on work that is not certified: %s. Tell the Coordinator, and go on with other work"
                          % (what, "; ".join(held)))


def check_a_new_brief(call, subcommand, folder):
    """A task begins with its brief: one that is new or changed is neither committed nor pushed while it names work that is
    not certified. What was begun before goes on, and its delivery waits."""
    if not call.role or call.role in ("coordinator", "reviewer") or not teamlib.TASK_ID.fullmatch(call.task or "") or call.may_be_text:
        return
    tree = teamlib.worktree_root(folder)
    if tree is None:
        return
    if subcommand == "commit":
        now, before = teamlib.Task.in_worktree(tree, call.pmap, call.task), "HEAD"
    else:
        branch = teamlib.git(tree, "symbolic-ref", "--quiet", "--short", "HEAD", check=False)
        now, before = teamlib.Task.at(tree, call.pmap, call.task, "HEAD"), "refs/remotes/%s/%s" % (call.pmap.remote, branch)
    place = call.pmap.path("tasks") + "/" + call.task + "/"
    if any(now.text(name).strip() != (teamlib.show(tree, before, place + name) or "").strip() for name in now.briefs()):
        refuse_what_is_held(call, now, "the brief of %s is not %s now" % (call.task, "committed" if subcommand == "commit" else "pushed"))


def check_release(call, arguments):
    """The Coordinator frees a role whose session is gone or stopped, so that another session can take the work over."""
    if call.role != "coordinator" or call.input.get("agent_id"):
        raise Refusal("only the Coordinator's session frees a role" + missing_role_note(call))
    if len(arguments) != 3 or len(arguments[2].split()) < 2:
        raise Refusal("`role.py release` takes the role, the task and in quotes why: role.py release developer S1-T3 \"its session "
                      "was closed\"")
    role, task, why = teamlib.bare(arguments[0]), arguments[1], arguments[2]
    if role == "coordinator":
        raise Refusal("only the author frees the Coordinator's role, by typing `/team-mode release coordinator`")
    try:
        held = slots.holder(slots.load(call.root), role, task)
    except slots.SlotError as problem:
        raise Refusal(str(problem))
    if held is None:
        raise Refusal("nobody holds the %s on %s now" % (role, task))
    call.actions.append(lambda: authorlib.stage_pending(
        call.root, "release", call.session, {"role": role, "task": task, "why": why, "holder": held.get("session_id")}))


# ---------------------------------------------------------------------------
# role.py decided, mode-reading and approval-reading: recorded here, because the guard knows which session calls


def role_arguments(words, subcommand):
    """The words after `role.py <subcommand>`, or None if the command is not that."""
    for index, word in enumerate(words[:-1]):
        if os.path.basename(word) == "role.py" and words[index + 1] == subcommand:
            return words[index + 2:]
    return None


def missing_role_note(call):
    """Explicit hint appended when a non-worker session with no role hits a role-gated refusal (issue 152)."""
    if call.role is not None or call.input.get("agent_id"):
        return ""
    if teamlib.is_main_folder(call.folder):
        return (" (this session has no role recorded, and its working directory is the project's main folder; "
                "switch to your role's worktree and run `%s set <role> <task>`)" % teamlib.call_of("role", call.root))
    prev = teamlib.latest_marker_for_folder(call.root, call.project)
    if prev:
        return (" (this session has no role recorded — if the app moved or restarted the session, restore it with "
                "`%s set %s %s`)" % (teamlib.call_of("role", call.root), prev.get("role"), prev.get("task")))
    return " (this session has no role recorded; set it in your worktree with `%s set <role> <task>`)" % teamlib.call_of("role", call.root)


def check_decided(call, arguments):
    if call.role != "coordinator" or call.input.get("agent_id"):
        raise Refusal("the Coordinator's session decides in the author's place, and no other and no worker"
                      + missing_role_note(call))
    if len(arguments) != 3:
        raise Refusal("`role.py decided` takes the rule, the log entry, and one sentence in quotes that says what was "
                      "chosen and why: role.py decided A4 D-325 \"...\"")
    rule, entry, sentence = arguments
    if rule not in authorlib.RULES:
        raise Refusal("%r is none of the rules of autopilot: %s" % (rule, ", ".join(authorlib.RULES)))
    # Four words, or in a language written without spaces, as Chinese, twelve characters.
    if not re.fullmatch(r"D-\d+", entry) or (len(sentence.split()) < 4 and len("".join(sentence.split())) < 12):
        raise Refusal("the entry is a number such as D-325, and the sentence says what was chosen and why")
    reserved = teamlib.ProjectMap.at(call.root, call.pmap.default_ref())
    why = authorlib.mode(call.root).rule(rule, reserved)
    if why:
        raise Refusal("nothing is decided in the author's place by %s: %s. The matter goes to the author" % (rule, why))
    call.actions.append(lambda: authorlib.stage_pending(
        call.root, "decided", call.session, {"rule": rule, "entry": entry, "sentence": sentence}))


def check_mode_reading(call, arguments):
    if call.role != "coordinator" or call.input.get("agent_id"):
        raise Refusal("the Coordinator's session reads the author's words on autopilot" + missing_role_note(call))
    mode = authorlib.mode(call.root)
    if not mode.autopilot or not mode.unread:
        raise Refusal("there are no words of the author to read: %s. An end that stands is changed by the author, who types "
                      "the command again" % mode.line())
    try:
        found = authorlib.reading(arguments)
    except ValueError as error:
        raise Refusal(str(error))
    if not found:
        raise Refusal("a reading holds at least one part. Words that no part fits are kept with --watch")

    call.actions.append(lambda: authorlib.stage_pending(
        call.root, "mode-reading", call.session, {"arguments": list(arguments), "found": found}))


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
        raw_files = data.get("files") or []
        if not raw_files or len(raw_files) >= 100:
            names = pr_changed_files(call, [str(what)])
        else:
            names = [item.get("path", "") for item in raw_files if item.get("path")]
        classes = sorted({group for name in names for group in reserved.reserved_classes(name)})
        if "R1" in classes:
            raise Refusal("PR %d changes the team's own rules (R1). It is approved by its number, and never by words" % what)
        items.append({"kind": kind, "what": what, "at": data.get("headRefOid", "")})
        shown.append("PR %d \"%s\" at commit %s (%s)" % (what, data.get("title"), data.get("headRefOid", "")[:7],
                                                          ", ".join(classes) or "no reserved path"))
    call.actions.append(lambda: authorlib.stage_pending(
        call.root, "approval-reading", call.session, {"arguments": list(arguments), "items": items, "shown": shown}))


# ---------------------------------------------------------------------------
# bus.py: caller identity and role permissions verified here before loopback dispatch


def bus_arguments(words):
    """The words after `bus.py`, or None if the command does not invoke `bus.py`."""
    for index, word in enumerate(words):
        if os.path.basename(word) == "bus.py":
            return words[index + 1:]
    return None


def check_bus(call, arguments):
    if call.input.get("agent_id"):
        raise Refusal("a worker uses no cross-session bus command; report back to your parent session instead")
    if not call.role:
        raise Refusal("set a role before using `bus.py`: %s set <role> <task>" % teamlib.call_of("role", call.root)
                      + missing_role_note(call))
    if teamlib.is_main_folder(call.folder):
        raise Refusal("this is the project's main folder, and role sessions run `bus.py` only from linked worktrees")
    if teamlib.bus_host_mode(call.root) != "cli":
        raise Refusal("this project is not in `cli` host mode; cross-session `bus.py` commands run only when `cli` mode is active")
    if any(teamlib.begins_with_a_command(arg) for arg in arguments):
        raise Refusal("a bus message holds a line beginning with `/team-`, and only a person types team commands")
    sub = arguments[0] if arguments else ""
    if sub in ("-h", "--help") or (
        sub in ("send", "status", "spawn", "rotate", "retire")
        and any(arg in ("-h", "--help") for arg in arguments[1:])
    ):
        return
    if sub not in ("send", "status", "spawn", "rotate", "retire"):
        raise Refusal("`bus.py` expects one of: send, status, spawn, rotate, retire")
    if sub in ("spawn", "rotate", "retire"):
        if call.role != "coordinator":
            raise Refusal("only the Coordinator session may run `bus.py %s`" % sub)
        if sub == "spawn":
            role = teamlib.bare(option_value(arguments[1:], "--role"))
            task = option_value(arguments[1:], "--task")
            if role not in teamlib.ROLES:
                raise Refusal("%r is not a role of the team. The roles are: %s" % (role, ", ".join(teamlib.ROLES)))
            if role == "coordinator":
                if task and task != "records":
                    raise Refusal("the Coordinator has no task: omit `--task` or pass `--task records`")
            else:
                if not task or not teamlib.TASK_ID.fullmatch(task):
                    raise Refusal("`bus.py spawn` for %s requires `--task S<stage>-T<number>`" % role)
                if "-V" in task:
                    raise Refusal("%s: check tasks of the Reviewer's own are not used" % task)
                if not teamlib.task_on_board(call.folder, call.pmap, task):
                    raise Refusal("the task %s is not on the board; list it before spawning a session for it" % task)
                barred = authorlib.mode(call.root).bars(task)
                if barred:
                    raise Refusal("the task %s is not taken up now: %s" % (task, barred))
                check_what_it_rests_on(call, role, task, call.project)
        elif sub == "rotate":
            slot = option_value(arguments[1:], "--slot")
            reason = option_value(arguments[1:], "--reason")
            task = option_value(arguments[1:], "--task")
            if not slot or not reason:
                raise Refusal("`bus.py rotate` requires `--slot <name>` and `--reason <compaction|failed|stale>`")
            held = slots.load(call.root)["slots"].get(slot.strip().lower()) or {}
            if "coordinator" in (slot.strip().lower(), held.get("role")):
                raise Refusal("the Coordinator slot cannot be rotated by an agent call: only the author frees it, by typing "
                              "`/team-mode release coordinator`, and starts a fresh session")
            if task:
                if not teamlib.TASK_ID.fullmatch(task):
                    raise Refusal("%r is not a valid task id (expected S<stage>-T<number>)" % task)
                if not teamlib.task_on_board(call.folder, call.pmap, task):
                    raise Refusal("the task %s is not on the board" % task)
                barred = authorlib.mode(call.root).bars(task)
                if barred:
                    raise Refusal("the task %s is not taken up now: %s" % (task, barred))
                if held.get("task") != task:  # the fresh session gets another task, and does not go on with this one
                    check_what_it_rests_on(call, held.get("role"), task, call.project)
        elif sub == "retire":
            slot = option_value(arguments[1:], "--slot")
            reason = option_value(arguments[1:], "--reason")
            if not slot or not reason:
                raise Refusal("`bus.py retire` requires `--slot <name>` and `--reason <reason>`")
            if slot.strip().lower() == "coordinator":
                raise Refusal("the Coordinator slot cannot be retired by an agent call")
    here = call.folder
    args_copy = list(arguments)
    call.actions.append(lambda: teamlib.stage_bus_ticket(call.root, call.session, call.role, call.task, args_copy, here))


# ---------------------------------------------------------------------------
# rules for every session


# Programs that read, list or keep a file and run nothing that is named behind them. Behind any other word an entry of the
# map counts wherever it stands, as `timeout 60 bash <entry>` runs it.
_READERS = ("cat", "grep", "rg", "head", "tail", "less", "more", "sed", "awk", "wc", "ls", "echo", "printf", "diff", "cmp",
            "file", "stat", "shasum", "md5", "git", "gh", "cp", "mv", "rm", "touch", "chmod", "test", "[", "ruff", "shellcheck")


def runs(words, entry):
    """Whether a command runs an entry of the project map, and does not only read or name it."""
    wanted = shlex.split(entry)
    if not wanted or not words or os.path.basename(words[0]) in _READERS and words[0] != wanted[0]:
        return False

    def same(word, want, first):
        return os.path.normpath(word) == os.path.normpath(want) or first and "/" not in want and os.path.basename(word) == want

    return any(all(same(words[start + offset], want, start + offset == 0) for offset, want in enumerate(wanted))
               for start in range(len(words) - len(wanted) + 1))


_MODEL_VARIABLE = re.compile(r"CLAUDE_CODE_(EFFORT_LEVEL|SUBAGENT_EFFORT|SUBAGENT_MODEL)|ANTHROPIC_(DEFAULT_)?[A-Z_]*MODEL")


def check_names(words, root):
    """No command names what the hooks keep in the git folder, in a here-document either."""
    for word in words:
        if teamlib.MARKER_FOLDER in word:
            raise Refusal("the command names the folder of the role markers, which no command reads or writes. A role is "
                          "set with `role.py set`. The report that the team kept of a worker is printed by "
                          "`%s --workers <worker id>`" % teamlib.call_of("check", root))
        if teamlib.AUTHOR_FOLDER in word:
            raise Refusal("the command names the folder that holds what the author typed, which no command reads or "
                          "writes")
        if teamlib.STATUS_FOLDER in word:
            raise Refusal("the command names the folder that holds the status tool's records and secrets, which no "
                          "command reads or writes")
        if teamlib.BUS_FOLDER in word:
            raise Refusal("the command names the folder that holds the signaling bus records and tickets, which no "
                          "command reads or writes directly. Use `%s`" % teamlib.call_of("bus", root))


# What only the author runs, of the team's own programs: a host that is started or stopped releases every role, the Coordinator's
# with them; a release that is put in, switched or taken away changes what holds the sessions; and an update merges by the author's
# word (`selfupdate.py`, `after_merge.py`: with any words). The commands /team-update and /team-deploy run them from their hooks.
_ALWAYS = None
_AUTHORS_PROGRAMS = {"team-status": ("cli-start", "cli-stop", "resume"), "status.server": ("cli-start", "cli-stop", "resume"),
                     "deploy.py": ("setup", "bridge", "switch", "install", "update", "remove"), "installed.py": ("install", "prune"),
                     "selfupdate.py": _ALWAYS, "after_merge.py": _ALWAYS}
# The file that lies beside each, by which a script of the project's own with the same name is told from the team's.
_BESIDE = {"deploy.py": "teamlib.py", "installed.py": "teamlib.py", "selfupdate.py": "teamlib.py", "after_merge.py": "act.py"}


_MODULE = re.compile(r"-[bBdEiIOPqsSuvx]*m(\w+(?:\.\w+)*)?")  # `-m`, also behind other options and joined to its module, as in `-Bmtools.deploy`


def files_named(words, folder):
    """(where it stands, the file or folder it names, whether that is surely the one) of each word of a command.

    `python3 -m tools.deploy` names one as well. It is not sure where the shell puts something in place of a variable, nor of a
    module that does not lie in this folder: Python then finds it by its own path.
    """
    expected = False  # whether the word is the module of the `-m` before it
    for index, word in enumerate(words):
        option = _MODULE.fullmatch(word) if index and not expected else None
        module = option.group(1) if option else word if expected and re.fullmatch(r"\w+(\.\w+)*", word) else None
        expected = bool(option) and not option.group(1)
        path = os.path.normpath(os.path.join(os.path.abspath(str(folder)), os.path.expanduser(module.replace(".", "/") if module else word)))
        sure = "$" not in path and "`" not in path and (not module or os.path.isfile(path + ".py") or os.path.isdir(path))
        yield index, path + ".py" if module and not os.path.isdir(path) else path, sure


def runs_a_hook(words, folder):
    """The hook of the team that a command runs, or None. Claude Code runs them, with what happened; what a command hands to one is
    made up, and to some of them that is the author's word."""
    if not words or os.path.basename(words[0]) in _READERS:
        return None
    for _, path, sure in files_named(words, folder):
        place, name = os.path.split(os.path.realpath(path))
        if name.endswith(".py") and os.path.isfile(path) and (
                os.path.isfile(os.path.join(place, "command_guard.py")) and os.path.isfile(os.path.join(place, "author_command.py"))
                or name == "act.py" and os.path.isfile(os.path.join(place, "after_merge.py"))):
            return name
        if not sure and ("hooks/" in path or name == "author_command.py") and os.path.isfile(os.path.join(_HERE, name)):
            return name
        if not sure and path.endswith("team-deploy/act.py"):
            return name
    return None


def author_s_program(words, folder):
    """The program and the word of a command that only the author runs, or None."""
    if not words or os.path.basename(words[0]) in _READERS:
        return None
    for index, path, sure in files_named(words, folder):
        name = os.path.basename(path)
        if re.search(r"/status/server(\.py|/__main__\.py)?$", path):
            name = "status.server"  # as a module, as a folder that Python runs, or as the file in it
        if name in _BESIDE and sure and not os.path.isfile(os.path.join(os.path.dirname(os.path.realpath(path)), _BESIDE[name])):
            continue  # a script of the project's own by that name
        if name in _AUTHORS_PROGRAMS and _AUTHORS_PROGRAMS[name] is _ALWAYS:
            return name
        found = next((following for following in words[index + 1:] if following in _AUTHORS_PROGRAMS.get(name, ())), None)
        if found:
            return "%s %s" % (name, found)
    return None


def types_a_command(words):
    """Whether a command starts Claude Code with a command of the author's in its words."""
    return bool(words) and os.path.basename(words[0]) == "claude" and any(teamlib.bare(word.strip()).startswith("/team-") for word in words[1:])


def check_the_author_s(words, folder):
    """What no session runs, wherever it stands, also where no project of the team is."""
    hook = runs_a_hook(words, folder)
    if hook:
        raise Refusal("`%s` is a hook of the team, which Claude Code runs and no session does. What a command hands to it is made up, and "
                      "the author's word is not made up. The author types a command of theirs in a session" % hook)
    named = author_s_program(words, folder)
    if named:
        raise Refusal("`%s` is the author's to run, in a terminal of their own: it takes roles from the sessions that hold them, changes the "
                      "release that holds them, or merges by the author's word. Say what you need, and go on without it" % named)
    if types_a_command(words):
        raise Refusal("a command of the team is typed by a person, in a session, and by no program")


def check_for_everyone(call, words, assignments):
    check_the_author_s(words, call.folder)
    for name, _ in assignments:
        if _MODEL_VARIABLE.fullmatch(name):
            raise Refusal("the command sets %s. Model and effort are set through the team's model policy and "
                          "Claude Code's own settings, which only the author changes" % name)
    check_names(words, call.root)
    for entry in call.pmap.commands("never"):
        if runs(words, entry):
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


def gh_group(words):
    """The group and the action of a `gh` command, `("pr", "merge")`, however it is written: `gh` takes `-R <repository>` and
    `--repo` in front of either, and any option with its value after `=`. Whatever is not there is ""."""
    found, following = [], iter(words[1:])
    for word in following:
        if word in ("-R", "--repo"):
            next(following, None)
        elif not word.startswith("-"):
            found.append(word)
            if len(found) == 2:
                break
    return tuple(found + ["", ""])[:2]


# The options of `gh api` that take a value; those of one letter may stand in one word with it, and behind others: `-iXPUT`.
_API_LETTERS = "HqtpXfF"
_API_NAMES = ("--header", "--jq", "--template", "--preview", "--method", "--field", "--raw-field", "--input", "--hostname", "--cache")


def api_changes(words):
    """Whether a `gh api` command may change something on GitHub: by its method, or by the fields it sends without one."""
    method, sends, following = "", False, iter(words[1:])
    for word in following:
        name, value = "", None
        if word.startswith("--"):
            name, equals, value = word.partition("=")
            value = value if equals else next(following, "") if name in _API_NAMES else ""
        elif word.startswith("-"):
            place = next((place for place, letter in enumerate(word) if place and letter in _API_LETTERS), None)
            if place:
                name, value = "-" + word[place], word[place + 1:].removeprefix("=") or next(following, "")
        if name in ("-X", "--method"):
            method = value.upper()
        elif name in ("-f", "-F", "--field", "--raw-field", "--input"):
            sends = True
    return method not in ("", "GET") or sends and method != "GET"


def on_team_repository(call, words):
    team = call.pmap.data.get("team_repository") or ""
    return bool(team) and team != "TODO" and any(team in word for word in words)


def requests_in_line(call):
    """The requests whose issue part this command line prints with `check.py --request ... --issue-body`."""
    found = []
    for raw_words, _ in call.line:
        words = without_redirections(raw_words)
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
    of_gh = gh_group(words) if os.path.basename(words[0]) == "gh" else ()
    if of_gh in READS_OF_THE_TEAM:
        if call.role != "coordinator":
            raise Refusal("only the Coordinator reads the team repository; " + refusal + missing_role_note(call))
        return
    if of_gh != ("issue", "create"):
        raise Refusal("this command acts on the team repository; " + refusal)
    if call.role != "coordinator":
        raise Refusal("only the Coordinator files a request; " + refusal + missing_role_note(call))
    requests = requests_in_line(call)
    if len(requests) != 1:
        raise Refusal("the issue must be the issue part of exactly one request; " + refusal)
    request = requests[0]
    body_flag = option_value(words, "--body", "-b")
    if body_flag is not None and not body_flag.strip():
        raise Refusal("refusing to open an issue with an empty `--body`")
    body_file = option_value(words, "--body-file", "-F")
    if body_file and body_file != "-":
        candidate = os.path.normpath(os.path.join(call.folder, os.path.expanduser(body_file)))
        generated_in_line = any(
            any(os.path.basename(w) == "check.py" for w in without_redirections(rw)) and "--issue-body" in rw
            and (">" in rw or ">>" in rw)
            for rw, _ in call.line
        )
        if not generated_in_line and os.path.isfile(candidate) and os.path.getsize(candidate) == 0:
            raise Refusal("refusing to open an issue from an empty `--body-file` (%s)" % body_file)
    try:
        screened_body = teamlib.extract_screened_issue_body(call.project, call.pmap, request)
    except teamlib.TeamError as error:
        raise Refusal(str(error))
    if not screened_body.strip():
        raise Refusal("the request %s produced an empty issue body; refusing to open an issue" % request)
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


_FULL_SHA = re.compile(r"[0-9a-f]{40}")


def pr_changed_files(call, pr_args):
    """List every path changed by a PR, falling back to local `git diff --no-renames --name-only -z`
    when GitHub's `files` list is unavailable, empty, or truncated at 100 entries (issue 134).

    Fail closed on any ambiguity: unreachable commits, failed merge-base, head movement mid-check,
    or empty diff all raise Refusal.
    """
    files_cmd = ["pr", "view"] + list(pr_args) + ["--json", "files", "--jq", ".files[].path"]
    try:
        done = subprocess.run(["gh"] + files_cmd, cwd=call.folder, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Refusal("the guard could not ask GitHub (%s), so it refuses" % error)
    if done.returncode == 0:
        files = [name for name in done.stdout.split("\n") if name]
        if 0 < len(files) < 100:
            return files
    meta_cmd = ["pr", "view"] + list(pr_args) + ["--json", "number,baseRefOid,headRefOid,baseRefName"]
    try:
        meta_done = subprocess.run(["gh"] + meta_cmd, cwd=call.folder, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Refusal("the guard could not ask GitHub (%s), so it refuses" % error)
    if meta_done.returncode != 0:
        if done.returncode != 0:
            raise Refusal("the guard could not ask GitHub (gh %s: %s), so it refuses"
                          % (" ".join(files_cmd), done.stderr.strip() or "exit code %d" % done.returncode))
        raise Refusal("the guard could not confirm the pull request's commits on GitHub (gh %s: %s), so it refuses"
                      % (" ".join(meta_cmd), meta_done.stderr.strip() or "exit code %d" % meta_done.returncode))
    try:
        meta = json.loads(meta_done.stdout or "{}")
    except ValueError:
        raise Refusal("the guard could not parse the pull request's commit metadata from GitHub, so it refuses")
    pr_num = meta.get("number")
    base_oid = str(meta.get("baseRefOid") or "").strip()
    head_oid = str(meta.get("headRefOid") or "").strip()
    base_ref = str(meta.get("baseRefName") or "").strip()
    if not (_FULL_SHA.fullmatch(base_oid) and _FULL_SHA.fullmatch(head_oid)):
        raise Refusal("the guard could not confirm the pull request's base and head commits, so it refuses")
    have_base = teamlib.git_ok(call.root, "cat-file", "-e", base_oid + "^{commit}")
    have_head = teamlib.git_ok(call.root, "cat-file", "-e", head_oid + "^{commit}")
    if not (have_base and have_head):
        refs = []
        if pr_num:
            refs.append("refs/pull/%s/head" % pr_num)
        if base_ref:
            refs.append("refs/heads/%s" % base_ref)
        if refs:
            subprocess.run(["git", "-C", str(call.root), "fetch", "--quiet", "--no-tags", call.pmap.remote] + refs,
                           capture_output=True, text=True, timeout=60)
        have_base = teamlib.git_ok(call.root, "cat-file", "-e", base_oid + "^{commit}")
        have_head = teamlib.git_ok(call.root, "cat-file", "-e", head_oid + "^{commit}")
        if not (have_base and have_head):
            missing = [oid for oid, ok in ((base_oid, have_base), (head_oid, have_head)) if not ok]
            subprocess.run(["git", "-C", str(call.root), "fetch", "--quiet", "--no-tags", call.pmap.remote] + missing,
                           capture_output=True, text=True, timeout=60)
            have_base = teamlib.git_ok(call.root, "cat-file", "-e", base_oid + "^{commit}")
            have_head = teamlib.git_ok(call.root, "cat-file", "-e", head_oid + "^{commit}")
    if not (have_base and have_head):
        raise Refusal("the guard could not load the pull request's commits (%s, %s) locally to inspect its full file "
                      "list, so it refuses" % (base_oid[:12], head_oid[:12]))
    now_head = ask_gh(call, "pr", "view", *(list(pr_args) + ["--json", "headRefOid", "--jq", ".headRefOid"])).strip()
    if now_head != head_oid:
        raise Refusal("the pull request's head commit changed during verification (%s -> %s), so the guard refuses"
                      % (head_oid[:12], (now_head or "unknown")[:12]))
    mb = subprocess.run(["git", "-C", str(call.root), "merge-base", base_oid, head_oid],
                        capture_output=True, text=True, timeout=60)
    merge_base = (mb.stdout or "").strip()
    if mb.returncode != 0 or not _FULL_SHA.fullmatch(merge_base):
        raise Refusal("the guard could not compute the merge-base of the pull request (%s, %s), so it refuses"
                      % (base_oid[:12], head_oid[:12]))
    diff = subprocess.run(
        ["git", "-C", str(call.root), "-c", "core.quotePath=false", "diff", "--no-renames", "--name-only", "-z",
         merge_base, head_oid],
        capture_output=True, encoding="utf-8", errors="surrogateescape", timeout=60,
    )
    if diff.returncode != 0:
        raise Refusal("the guard could not compute the pull request's changed files locally, so it refuses")
    local_files = [path for path in diff.stdout.split("\0") if path]
    if not local_files:
        raise Refusal("the pull request shows no changed files between %s and %s, so the guard refuses"
                      % (merge_base[:12], head_oid[:12]))
    return local_files


def check_merge(call):
    """Nobody merges with `gh` in a session of the project: what a merge rests on is checked by the delivery alone."""
    raise Refusal("No role merges a pull request with `gh`, and no session does. The Coordinator delivers one of the team's, as a call "
                  "of its own: `" + teamlib.call_of("deliver", call.root) + " <number> --head <commit>`. It checks the review, GitHub's checks and "
                  "what is reserved, merges at exactly that commit, and compares what landed. The author approves with "
                  "`/team-approve PR <number>`, or merges on GitHub" + (missing_role_note(call) if call.role != "coordinator" else ""))


# ---------------------------------------------------------------------------
# deliver.py: the session that calls is known here, and gets one ticket for one pull request at one commit

_DELIVER = re.compile(r"(?:python3 \.claude/team/deliver\.py|eet deliver) (?:(?P<audit>--audit)|(?P<number>[1-9]\d*) --head (?P<head>[0-9a-f]{40}))")


def names_deliver(call, words):
    """Whether a command runs the team's `deliver.py`, by any path to it. A script of the project's own by that name is not it."""
    def is_it(word):
        path = os.path.normpath(os.path.join(str(call.folder), word))
        return path.endswith("/.claude/team/deliver.py") or os.path.basename(path) == "deliver.py" and os.path.isfile(
            os.path.join(os.path.dirname(path), "delivery.py")) and os.path.isfile(os.path.join(os.path.dirname(path), "teamlib.py"))
    return os.path.basename(words[0]) not in _READERS and any(is_it(word) for word in words)


def check_deliver(call):
    """The command stands alone and as it is written: what a shell puts in place of a variable is not what was read here."""
    command = ((call.input.get("tool_input") or {}).get("command") or "").strip()
    match = _DELIVER.fullmatch(command)
    if not match:
        raise Refusal("a delivery is a call of its own, with nothing before or behind it, no variable, and the whole commit of 40 "
                      "characters: %s <number> --head <commit>, from the top folder of your worktree" % teamlib.call_of("deliver", call.root))
    if call.role != "coordinator" or call.input.get("agent_id"):
        raise Refusal("only the Coordinator's session delivers a pull request, and no worker of it" + missing_role_note(call))
    if match.group("audit"):
        return
    import delivery  # here and not above: it reads the whole check tool, and few commands need it

    def stage():
        try:
            delivery.stage_ticket(call.root, call.session, int(match.group("number")), match.group("head"))
        except teamlib.TeamError as why:
            raise Refusal(str(why))
    call.actions.append(stage)


def check_accept_note(call):
    if call.role != "coordinator":
        raise Refusal("only the Coordinator sets a stage note to accepted: at the close of a stage, on the branch "
                      "`records`, once the log holds the author's acceptance" + missing_role_note(call))
    if authorlib.mode(call.root).autopilot:
        raise Refusal("in autopilot the stage note stays submitted: accepting it is the author's, and its records pull "
                      "request would wait for the author's merge, with every record after it. Put the acceptance on the "
                      "author's list, and close the stage without it")


def check_gh(call, words):
    if len(words) < 2:
        return
    if on_team_repository(call, words):
        check_team_repository(call, words)
        return
    group, action = gh_group(words)
    if group == "auth" and (action != "status" or any(word in ("-t", "--show-token") for word in words)):
        raise Refusal("`gh auth` changes how this machine signs in to GitHub. Only the author does that")
    if group == "pr" and action == "merge":
        check_merge(call)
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
        if api_changes(words):
            raise Refusal("this `gh api` call changes something on GitHub. Settings, protection, rulesets, labels "
                          "and collaborators are the author's; use the `gh pr` and `gh issue` commands for the rest")


# ---------------------------------------------------------------------------
# git push


def literal(path):
    """Whether a path in a command is what it says: no variable, no substitution, no wildcard, no option or `-`."""
    return bool(path) and not path.startswith("-") and not re.search(r"[$`*?\[]", path)


def git_subcommand(call, words):
    """The git command and its arguments, with `-C <folder>` followed."""
    subcommand, rest, folder, _ = git_acts(call, words)
    return subcommand, rest, folder


def git_acts(call, words):
    """The git command, its arguments, the folder after `-C`, and every place it surely acts in: that folder, and what
    `--work-tree` and `--git-dir` name."""
    folder, sure, named = call.folder, call.sure, []
    index = 1
    while index < len(words):
        word = words[index]
        option = word.split("=", 1)[0]
        if option in ("-C", "--git-dir", "--work-tree") and (index + 1 < len(words) or "=" in word):
            value = word.split("=", 1)[1] if "=" in word else words[index + 1]
            place = os.path.normpath(os.path.join(folder, os.path.expanduser(value)))
            certain = literal(value) and (sure or os.path.isabs(os.path.expanduser(value))) and os.path.exists(place)
            if option == "-C":
                folder, sure = place, certain
            elif certain:
                named.append(os.path.dirname(place) if os.path.basename(place) == ".git" else place)
            index += 1 if "=" in word else 2
        elif word == "-c" and index + 1 < len(words):
            index += 2
        elif word.startswith("-"):
            index += 1
        else:
            return word, words[index + 1:], folder, ([folder] if sure and not named else []) + named
    return None, [], folder, []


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


def is_draft_pr(root, branch):
    """Whether GitHub currently reports the pull request for `branch` as a draft."""
    try:
        done = subprocess.run(["gh", "pr", "view", branch, "--json", "isDraft"],
                              cwd=str(root), capture_output=True, text=True, timeout=10)
        return done.returncode == 0 and json.loads(done.stdout).get("isDraft") is True
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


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
        if holder == "reviewer" and call.role == owner and not remote.rounds("review") and is_draft_pr(call.root, branch):
            return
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


def _command_touches_held_out(call, worktree, words):
    """Whether the launch command names any path matching `sealed` or `reserved.R4`."""
    patterns = list(call.pmap.sealed) + list(call.pmap.reserved.get("R4", []))
    if not patterns:
        return False
    tokens = []
    for word in words or []:
        tokens.append(word)
        if "=" in word and not word.startswith("="):
            tokens.append(word.split("=", 1)[1])
    outside = []
    for pattern in patterns:
        if pattern.startswith(("~", "/")):
            start = os.path.normpath(os.path.expanduser(teamlib.literal_prefix(pattern)))
            outside.append(start)
            outside.append(os.path.realpath(start))
    wt = os.path.realpath(str(worktree))
    for token in tokens:
        cleaned = token.strip("'\"")
        if not cleaned or cleaned.startswith("-"):
            continue
        expanded = os.path.normpath(os.path.expanduser(cleaned))
        for place in outside:
            if expanded == place or expanded.startswith(place + os.sep):
                return True
        rel_candidates = [cleaned.lstrip("./")]
        abs_path = os.path.normpath(cleaned if os.path.isabs(expanded) else os.path.join(str(call.folder), expanded))
        real_path = os.path.realpath(abs_path)
        for candidate in (abs_path, real_path):
            if candidate == wt or candidate.startswith(wt + os.sep):
                rel_candidates.append(os.path.relpath(candidate, wt).replace(os.sep, "/"))
        for rel in rel_candidates:
            if teamlib.matches_any(rel, patterns):
                return True
            for pattern in patterns:
                prefix = teamlib.literal_prefix(pattern).rstrip("/")
                if prefix and not pattern.startswith(("~", "/")) and (rel == prefix or rel.startswith(prefix + "/")):
                    return True
    return False


def check_launch(call, entry, words=None):
    refusal = ("`%s` is a launch command. Runs are launched only by the Experimenter, from the task's worktree "
               "at a clean committed HEAD containing the default branch (Never from the main folder)" % entry)
    if call.role != "experimenter" or not call.task or call.task == "records":
        raise Refusal(refusal + ". This session is %s" % ("the " + call.role if call.role else "outside the team"))
    worktree = teamlib.worktree_root(call.folder)
    if worktree is None:
        raise Refusal(refusal)
    touches_held_out = _command_touches_held_out(call, worktree, words)
    try:
        teamlib.launch_commit(worktree, call.pmap, call.task, touches_held_out=touches_held_out)
    except teamlib.TeamError as error:
        raise Refusal(refusal + ". " + str(error))


# ---------------------------------------------------------------------------
# another role's worktree, and the main folder (docs/protection.md, Section 5, rule 4)

# The `git` commands that change files, the index or the checkout of the worktree they act in.
CHANGES = ("add", "am", "apply", "checkout", "cherry-pick", "clean", "commit", "merge", "mv", "pull", "rebase", "reset",
           "restore", "revert", "rm", "switch")
STASH_READS = ("list", "show")


def named_worktree(folder, name):
    """The worktree that a command names: by its path, or as git allows by the end of its path."""
    path = os.path.normpath(os.path.join(folder, os.path.expanduser(name)))
    if os.path.exists(path):
        return path
    listed = teamlib.git(folder, "worktree", "list", "--porcelain", check=False) or ""
    ends = [line[9:] for line in listed.split("\n") if line.startswith("worktree ") and line.endswith("/" + name.strip("/"))]
    return ends[0] if len(ends) == 1 else path


def check_another_s_part(call, words):
    """No `git` command of a role changes another role's worktree or the main folder. Reading there is open, and where
    the text does not tell in which worktree a command acts, nothing is refused."""
    subcommand, rest, folder, places = git_acts(call, words)
    if call.may_be_text:
        return
    if subcommand == "worktree" and rest[:1] in (["remove"], ["move"]):
        if rest[0] == "remove" and any(word in ("-f", "-ff", "--force") for word in rest):
            raise Refusal("`git worktree remove --force` throws unsaved work away, and no role runs it. Without --force git "
                          "removes a worktree that holds nothing unsaved; one that it does not remove goes to the Coordinator")
        named = next((word for word in rest[1:] if not word.startswith("-")), "")
        certain = literal(named) and (call.sure or os.path.isabs(os.path.expanduser(named)))
        there = certain and teamlib.another_s_worktree(named_worktree(folder, named), call.root, call.input)
        if there:
            raise Refusal("`git worktree %s` would take away %s, which is not your worktree. A role removes only the worktrees "
                          "of its own workers; another one goes to the Coordinator" % (rest[0], there))
    if not (subcommand in CHANGES or subcommand == "stash" and rest[:1] not in [[word] for word in STASH_READS]):
        return
    for place in places:
        there = teamlib.another_s_worktree(place, call.root, call.input)
        if there:
            raise Refusal("`git %s` would change %s, which is %s. A role changes files only in its own worktree; reading there "
                          "is open. What has to change there goes to the Coordinator. Where it is your worktree, set your role "
                          "in it first: %s set <role> <task>"
                          % (subcommand, there, "the main folder" if teamlib.is_main_folder(there) else "not your worktree",
                             teamlib.call_of("role", call.root)))


BRANCH_FILTERS = ("--list", "-l", "--contains", "--no-contains", "--merged", "--no-merged", "--points-at")
BRANCH_SHOWS = BRANCH_FILTERS + ("--show-current", "-a", "--all", "-r", "--remotes", "-v", "-vv", "--verbose", "--format",
                                 "--sort", "--column", "--no-column", "--color", "--no-color")


def only_lists(arguments):
    """Whether these arguments of `git branch` only list branches."""
    options = [word.split("=", 1)[0] for word in arguments if word.startswith("-")]
    names = [word for word in arguments if not word.startswith("-")]
    return all(option in BRANCH_SHOWS for option in options) and \
        (not names or any(option in BRANCH_FILTERS for option in options))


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

    Branches are shared by all the worktrees of a repository, and the worker's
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
                         "That branch is `%s`, and it exists: `git switch %s` puts you on it" % (own, own)
                         if there else "That branch is `%s`" % own if own else "You work on the branch you were given"))
    if subcommand == "worktree" and rest[:1] != ["list"]:
        raise Refusal("`git worktree %s`: a worker adds, moves and removes no worktree. Its session closes the "
                      "worker's own, with the commands that `check.py --workers` prints"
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


# ---------------------------------------------------------------------------
# compute host guard: heavy work runs on `compute.host`, never on the local machine

_SSH_VALUE_OPTS = set("BbcDEeFIiJLlmOopQRSWw")
_PYTHON_BIN = re.compile(r"^python(\d+(\.\d+)?)?$")
_PYTEST_BIN = re.compile(r"^py\.?test(-\d+(\.\d+)?)?$")
_PYTEST_INFO_FLAGS = {"-h", "--help", "-V", "--version", "--fixtures", "--markers"}
_PYTEST_VALUE_OPTS = {
    "-c", "-k", "-m", "-o", "-p", "-r", "-W",
    "--basetemp", "--capture", "--color", "--confcutdir", "--cov", "--cov-config", "--cov-report",
    "--deselect", "--durations", "--durations-min", "--ignore", "--ignore-glob", "--import-mode",
    "--junitxml", "--log-cli-level", "--log-file", "--log-format", "--log-level", "--maxfail",
    "--override-ini", "--rootdir", "--tb", "--timeout",
}
_PYTHON_VALUE_OPTS = {"-W", "-X", "--check-hash-based-pycs"}


def unwrap_execution_prefix(words):
    """Strip shell/process wrappers (`env`, `time`, `timeout`, `nice`, `caffeinate`, `uv run`, assignments) with flags."""
    idx = 0
    n = len(words)
    while idx < n:
        word = words[idx]
        if (word in _KEYWORDS and word != "time") or _ASSIGNMENT.match(word):
            idx += 1
            continue
        base = os.path.basename(word)
        if base in ("command", "builtin", "nohup", "exec"):
            idx += 1
            while idx < n and words[idx].startswith("-") and words[idx] != "--":
                idx += 1
            if idx < n and words[idx] == "--":
                idx += 1
            continue
        if base == "env":
            idx += 1
            while idx < n:
                tok = words[idx]
                if tok == "--":
                    idx += 1
                    break
                if _ASSIGNMENT.match(tok) or tok in ("-i", "-0", "--ignore-environment", "--null"):
                    idx += 1
                elif tok in ("-u", "--unset", "-C", "--chdir", "-S", "--split-string") and idx + 1 < n:
                    idx += 2
                elif tok.startswith(("-u", "--unset=", "-C", "--chdir=", "-S", "--split-string=")):
                    idx += 1
                else:
                    break
            continue
        if base == "time":
            idx += 1
            while idx < n and words[idx].startswith("-"):
                tok = words[idx]
                if tok == "--":
                    idx += 1
                    break
                if tok in ("-f", "-o", "--format", "--output") and idx + 1 < n:
                    idx += 2
                else:
                    idx += 1
            continue
        if base in ("nice", "caffeinate", "stdbuf"):
            idx += 1
            while idx < n and words[idx].startswith("-"):
                tok = words[idx]
                if tok == "--":
                    idx += 1
                    break
                if tok in ("-n", "-t", "-w", "-i", "-o", "-e") and base != "caffeinate" and idx + 1 < n:
                    idx += 2
                elif base == "caffeinate" and tok in ("-t", "-w") and idx + 1 < n:
                    idx += 2
                else:
                    idx += 1
            continue
        if base == "timeout":
            idx += 1
            while idx < n and words[idx].startswith("-"):
                tok = words[idx]
                if tok == "--":
                    idx += 1
                    break
                if tok in ("-k", "-s", "--kill-after", "--signal") and idx + 1 < n:
                    idx += 2
                else:
                    idx += 1
            if idx < n:  # the duration argument
                idx += 1
            continue
        if base == "uv" and idx + 1 < n and words[idx + 1] == "run":
            idx += 2
            while idx < n and words[idx].startswith("-"):
                tok = words[idx]
                if tok == "--":
                    idx += 1
                    break
                if tok in ("--python", "-p", "--directory", "--project", "--with", "--with-requirements",
                           "--env-file", "--group", "--extra") and idx + 1 < n:
                    idx += 2
                else:
                    idx += 1
            continue
        break
    return words[idx:]


def ssh_invocation(words):
    """If `words` runs `ssh`, return `(hostname, remote_command_tokens)`; else `(None, [])`."""
    cmd = unwrap_execution_prefix(without_redirections(words))
    if not cmd or os.path.basename(cmd[0]) != "ssh":
        return None, []
    idx = 1
    n = len(cmd)
    dest = None
    remote_start = n
    while idx < n:
        tok = cmd[idx]
        if tok == "--":
            idx += 1
            if idx < n:
                dest = cmd[idx]
                remote_start = idx + 1
            break
        if tok.startswith("-") and len(tok) > 1:
            short = tok[1:]
            if short[0] in _SSH_VALUE_OPTS:
                idx += 2 if len(short) == 1 else 1
            else:
                idx += 1
            continue
        dest = tok
        remote_start = idx + 1
        break
    if not dest:
        return None, []
    if dest.startswith("ssh://"):
        dest = dest[len("ssh://"):].split("/", 1)[0]
        dest = dest.split("@")[-1].split(":", 1)[0]
    else:
        dest = dest.split("@")[-1]
    return dest, cmd[remote_start:]


def ssh_destination_host(words):
    """The target hostname of an `ssh` simple command, or None when the command is not `ssh`."""
    return ssh_invocation(words)[0]


def strip_remote_ssh_heredocs(command, host):
    """Remove heredoc bodies fed directly to `ssh ... <host>` so their remote lines are not judged as local commands."""
    if not host:
        return command

    def replace(match):
        if _INTO_A_SHELL.match(match.group("rest")):
            return match.group(0)
        before = command[command.rfind("\n", 0, match.start()) + 1:match.start()]
        owners = simple_commands(before)
        if owners and ssh_destination_host(owners[-1][0]) == host:
            return match.group("rest")
        return match.group(0)

    return _HEREDOC.sub(replace, command)


def shell_c_script(cmd):
    """The command string passed to `(ba|z)?sh ... -c <script>` (including combined short flags like `-lc`), or None."""
    if not cmd or os.path.basename(cmd[0]) not in ("bash", "sh", "zsh"):
        return None
    idx = 1
    n = len(cmd)
    while idx < n:
        tok = cmd[idx]
        if tok == "--":
            return None
        if tok in ("-o", "+o") and idx + 1 < n:
            idx += 2
            continue
        if tok.startswith("-") and not tok.startswith("--") and "c" in tok[1:]:
            return cmd[idx + 1] if idx + 1 < n else ""
        if tok.startswith(("+", "-")):
            idx += 1
            continue
        return None
    return None


def python_invocation(cmd):
    """If `cmd` runs Python, return `(mode, target, rest_args)` where mode is `'m'`, `'c'`, `'script'` or `'repl'`; else None."""
    if not cmd or not _PYTHON_BIN.match(os.path.basename(cmd[0])):
        return None
    idx = 1
    n = len(cmd)
    while idx < n:
        tok = cmd[idx]
        if tok == "-m" and idx + 1 < n:
            return ("m", cmd[idx + 1], cmd[idx + 2:])
        if tok.startswith("-m") and len(tok) > 2:
            return ("m", tok[2:], cmd[idx + 1:])
        if tok == "-c" and idx + 1 < n:
            return ("c", cmd[idx + 1], cmd[idx + 2:])
        if tok == "--":
            idx += 1
            break
        if tok in _PYTHON_VALUE_OPTS and idx + 1 < n:
            idx += 2
            continue
        if tok.startswith("-"):
            idx += 1
            continue
        return ("script", tok, cmd[idx + 1:])
    if idx < n:
        return ("script", cmd[idx], cmd[idx + 1:])
    return ("repl", "", [])


def pytest_arguments(cmd):
    """The arguments passed to `pytest`, or None when `cmd` is not a pytest run."""
    if not cmd:
        return None
    if _PYTEST_BIN.match(os.path.basename(cmd[0])):
        return cmd[1:]
    py = python_invocation(cmd)
    if py and py[0] == "m" and py[1] in ("pytest", "py.test"):
        return py[2]
    return None


def heavy_pytest_reason(args, folder):
    """Why a local `pytest` invocation counts as a heavy suite run, or None for a single-file non-parallel test."""
    if any(arg in _PYTEST_INFO_FLAGS for arg in args):
        return None
    targets = []
    idx = 0
    n = len(args)
    while idx < n:
        tok = args[idx]
        if tok == "--":
            targets.extend(args[idx + 1:])
            break
        if tok in ("-n", "--numprocesses", "-d", "--dist") or tok.startswith(("-n", "--numprocesses=", "--dist=")):
            if tok == "-n" or tok.startswith("--numprocesses") or tok in ("-d", "--dist") or tok.startswith("--dist="):
                return "parallel `pytest` (`%s`)" % tok
            if re.fullmatch(r"-n(auto|\d+)", tok):
                return "parallel `pytest` (`%s`)" % tok
        if tok in _PYTEST_VALUE_OPTS:
            idx += 2
            continue
        if any(tok.startswith(opt + "=") for opt in _PYTEST_VALUE_OPTS if opt.startswith("--")):
            idx += 1
            continue
        if tok.startswith("-") and len(tok) > 1:
            if tok[:2] in ("-k", "-m", "-c", "-o", "-p", "-r", "-W") and len(tok) > 2:
                idx += 1
                continue
            idx += 1
            continue
        targets.append(tok)
        idx += 1
    if not targets:
        return "`pytest` without a single test file (runs the test suite)"
    files = []
    for target in targets:
        file_part = target.split("::", 1)[0].strip()
        if not file_part or any(ch in file_part for ch in "*?[") or file_part.endswith("/"):
            return "`pytest %s` (targets more than one test file)" % target
        candidate = os.path.normpath(os.path.join(str(folder), os.path.expanduser(file_part)))
        if os.path.isdir(candidate) or not file_part.endswith(".py"):
            return "`pytest %s` (targets a folder or non-file target)" % target
        if file_part not in files:
            files.append(file_part)
    if len(files) > 1:
        return "`pytest` across %d test files (%s)" % (len(files), ", ".join(files[:3]))
    return None


def matches_heavy_pattern(cmd, raw_words, pattern):
    """Whether a local command invokes a declared `compute.heavy` module, script, or command pattern."""
    pattern = pattern.strip()
    if not pattern:
        return False
    if runs(raw_words, pattern) or runs(cmd, pattern):
        return True
    py = python_invocation(cmd)
    if py is None:
        if cmd and ("*" in pattern or "?" in pattern):
            return fnmatch.fnmatch(cmd[0], pattern) or fnmatch.fnmatch(os.path.basename(cmd[0]), pattern)
        return False
    mode, target, _ = py
    dotted = " " not in pattern and "/" not in pattern and not pattern.endswith(".py")
    if mode == "m" and dotted:
        return target == pattern or target.startswith(pattern + ".")
    if mode == "script":
        norm_target = target.replace("\\", "/").lstrip("./")
        if dotted:
            as_path = pattern.replace(".", "/")
            return (norm_target == as_path + ".py" or norm_target.endswith("/" + as_path + ".py")
                    or norm_target.startswith(as_path + "/"))
        norm_pat = pattern.strip("/")
        return (fnmatch.fnmatch(norm_target, norm_pat)
                or fnmatch.fnmatch(os.path.basename(norm_target), norm_pat)
                or norm_target.endswith("/" + norm_pat))
    if mode == "c" and dotted:
        if re.search(r"\b%s\b" % re.escape(pattern), target):
            return True
        if "." in pattern:
            parent, leaf = pattern.rsplit(".", 1)
            if re.search(r"\bfrom\s+%s\s+import\b.*\b%s\b" % (re.escape(parent), re.escape(leaf)), target):
                return True
    return False


def compute_refusal(pmap, what):
    compute = pmap.compute
    host = compute["host"]
    scratch = compute["scratch"]
    launches = pmap.commands("launch")
    via_launch = ("by `%s` for the runs of a `runs` task (the Experimenter), or " % launches[0]) if launches else ""
    where = ("in `%s/<session>/` on `%s`" % (scratch.rstrip("/"), host)) if scratch else ("on `%s`" % host)
    return ("%s may not run on the local machine: this project computes on `%s`. Run heavy work and suites %s"
            "by `ssh %s` %s (with `HOME` and `TMPDIR` inside your scratch folder there); keep local runs to "
            "single-file unit tests and fast read-only checks" % (what, host, via_launch, host, where))


def check_compute_command(call, words, background=False, heredocs=()):
    """Refuse heavy or background local compute commands when `compute.host` is configured."""
    host = getattr(call.pmap, "compute_host", "")
    if not host:
        return
    clean = without_redirections(words)
    if not clean:
        return
    if any(runs(clean, entry) for entry in call.pmap.commands("launch")):
        return
    ssh_host, ssh_remote = ssh_invocation(clean)
    if ssh_host == host:
        return
    if ssh_host is not None:
        if ssh_remote:
            check_compute_line(call, " ".join(ssh_remote))
        return
    cmd = unwrap_execution_prefix(clean)
    if not cmd:
        return
    script = shell_c_script(cmd)
    if script is not None:
        if script:
            check_compute_line(call, script)
        if background:
            raise Refusal(compute_refusal(call.pmap, "a background local shell command"))
        return
    p_args = pytest_arguments(cmd)
    if p_args is not None:
        why = heavy_pytest_reason(p_args, call.folder)
        if why:
            raise Refusal(compute_refusal(call.pmap, why))
        if background:
            raise Refusal(compute_refusal(call.pmap, "a background local `pytest` command"))
        return
    py = python_invocation(cmd)
    for pattern in call.pmap.compute["heavy"]:
        if matches_heavy_pattern(cmd, clean, pattern):
            raise Refusal(compute_refusal(call.pmap, "`%s`" % pattern))
        if py is not None and (py[0] == "repl" or (py[0] == "script" and py[1] == "-")):
            for body in heredocs:
                synthetic = [cmd[0], "-c", body]
                if matches_heavy_pattern(synthetic, synthetic, pattern):
                    raise Refusal(compute_refusal(call.pmap, "`%s`" % pattern))
    if background and py is not None:
        raise Refusal(compute_refusal(call.pmap, "a background local Python command"))


def check_compute_line(call, raw_command):
    """Check every local simple command of `raw_command` against `compute`, tracking `&` backgrounding."""
    host = getattr(call.pmap, "compute_host", "")
    if not host:
        return
    tool_bg = bool((call.input.get("tool_input") or {}).get("run_in_background"))
    stripped = strip_remote_ssh_heredocs(raw_command, host)
    line, heredocs = without_heredocs(stripped)
    parts = scoped_commands(line, raw=True)
    saved_folder, saved_sure = call.folder, call.sure
    try:
        outer, outer_bg, changed, before, joined = [], [], False, ";", False
        for index, part in enumerate(parts):
            if part is ENTER:
                outer.append(call.folder)
                depth, sub_bg = 1, False
                for later_idx in range(index + 1, len(parts)):
                    if parts[later_idx] is ENTER:
                        depth += 1
                    elif parts[later_idx] is LEAVE:
                        depth -= 1
                        if depth == 0:
                            after_leave = next((other for other in parts[later_idx + 1:] if isinstance(other, str)), ";")
                            sub_bg = after_leave == "&"
                            break
                outer_bg.append(sub_bg)
                before = ";"
            elif part is LEAVE:
                call.folder = outer.pop() if outer else call.folder
                if outer_bg:
                    outer_bg.pop()
                call.sure = call.sure and not changed
            elif isinstance(part, str):
                call.sure = call.sure and (part == "&&" or not joined)
                joined = joined and part == "&&"
                before = part
            elif change_of_folder(part[0]) is None:
                next_op = next((other for other in parts[index + 1:] if isinstance(other, str)), ";")
                is_bg = tool_bg or next_op == "&" or any(outer_bg)
                check_compute_command(call, part[0], background=is_bg, heredocs=heredocs)
            else:
                changed = True
                named = change_of_folder(part[0])
                after = next((other for other in parts[index + 1:] if not isinstance(other, tuple)), ";")
                there = os.path.normpath(os.path.join(call.folder, os.path.expanduser(named))) if literal(named) else ""
                if there and os.path.isdir(there) and before not in _ASIDE + ("||",) and after not in _ASIDE:
                    call.folder, call.sure = there, call.sure or os.path.isabs(os.path.expanduser(named))
                    joined = joined or before == "&&"
                else:
                    call.sure = False
    finally:
        call.folder, call.sure = saved_folder, saved_sure


# ---------------------------------------------------------------------------


_GH_READS = ("view", "list", "status", "diff", "checks", "download", "watch", "get", "check")


def only_reads_github(words):
    """Whether a `gh` command changes nothing on GitHub, as far as its words tell."""
    group, action = gh_group(words)
    if group == "api":
        return not api_changes(words)
    return not action or group in ("auth", "search", "help") or action in _GH_READS


# The `git` commands that only read, for a session that may do no more. What is not here is refused to it: a list of what
# changes something would have to name every one.
_GIT_READS = ("annotate", "blame", "cat-file", "check-attr", "check-ignore", "cherry", "count-objects", "describe", "diff", "diff-files",
              "diff-index", "diff-tree", "for-each-ref", "grep", "help", "log", "ls-files", "ls-remote", "ls-tree", "merge-base", "name-rev",
              "range-diff", "rev-list", "rev-parse", "shortlog", "show", "show-branch", "show-ref", "status", "var", "version", "whatchanged")


def only_reads_git(subcommand, rest):
    """Whether a `git` command changes no file, no branch and no worktree, as far as its words tell."""
    names = [word for word in rest if not word.startswith("-")]
    if any(word.startswith("--output") for word in rest):
        return False
    if subcommand == "fetch":  # `main:other` moves a branch of this repository; without a colon only the remote's copies move
        return not any(":" in word or word.startswith("+") for word in names) and not any(word.startswith("--refmap") for word in rest)
    if subcommand == "branch":
        return only_lists(rest)
    if subcommand == "tag":
        return not rest or rest[0] in ("-l", "--list")
    if subcommand == "stash":
        return rest[:1] in [[word] for word in STASH_READS]
    if subcommand == "worktree":
        return rest[:1] == ["list"]
    if subcommand == "remote":
        return not names or names[0] in ("show", "get-url")
    if subcommand == "config":
        return rest[:1] and rest[0] in ("--get", "--get-all", "--list", "-l", "get", "list")
    if subcommand == "reflog":
        return not names or names[0] == "show"
    return subcommand is None or subcommand in _GIT_READS


def check_standing(call):
    """A session whose own state does not carry it changes nothing for the team: it may read, and no more."""
    if call.problem:
        raise Refusal(call.problem)


def check(call, words, assignments):
    check_for_everyone(call, words, assignments)  # every word, a redirection's target included
    words = without_redirections(words)
    if not words:
        return
    arguments = role_set_arguments(words)
    if arguments is not None:
        check_role_set(call, arguments)
        return
    for subcommand, judge in (("release", check_release), ("decided", check_decided), ("mode-reading", check_mode_reading),
                              ("approval-reading", check_approval_reading)):
        arguments = role_arguments(words, subcommand)
        if arguments is not None:
            check_standing(call)
            judge(call, arguments)
            return
    arguments = bus_arguments(words)
    if arguments is not None:
        check_standing(call)
        check_bus(call, arguments)
        return
    if names_deliver(call, words):
        check_standing(call)
        check_deliver(call)
        return
    if any(os.path.basename(word) == "check.py" for word in words) and \
            any(word == "--accept-note" or word.startswith("--accept-note=") for word in words):
        check_standing(call)
        check_accept_note(call)
    if call.role and call.input.get("agent_id") and any(os.path.basename(word) == "check.py" for word in words):
        check_a_kept_report(call, words)
    program = os.path.basename(words[0])
    if program == "gh":
        if not only_reads_github(words):
            check_standing(call)
        check_gh(call, words)
    elif program == "git":
        subcommand, rest, folder = git_subcommand(call, words)
        if call.problem and not only_reads_git(subcommand, rest):
            check_standing(call)
        worker = bool(call.role) and bool(call.input.get("agent_id"))
        if worker:
            check_a_worker_s_branches(call, subcommand, rest)
        if call.role:
            check_another_s_part(call, words)
        if on_team_repository(call, words):
            check_team_repository(call, words)
        elif subcommand == "push":
            check_push(call, rest, folder)
        if subcommand in ("commit", "push"):
            check_a_new_brief(call, subcommand, folder)
    for entry in call.pmap.commands("launch"):
        if runs(words, entry):
            check_standing(call)
            check_launch(call, entry, words)


# The words of the shell that stand in front of a command, and the operators beside which a `cd` moves no one else.
_KEYWORDS = ("if", "then", "elif", "else", "while", "until", "do", "{", "!", "time")
_ASIDE = ("|", "|&", "&")


def change_of_folder(words):
    """What a command that changes the folder names: its one plain word, or "" where that does not tell the folder.
    None for a command that changes none."""
    words = [word for word in without_redirections(words) if word != "--"]
    plain = list(words)
    while plain and plain[0] in _KEYWORDS:
        plain = plain[1:]
    if not plain or plain[0] not in ("cd", "pushd", "popd", "eval", "source", "."):
        return None
    if plain[0] in ("eval", "source", "."):
        return "" if plain[1:] else None
    return plain[1] if plain == words and plain[0] == "cd" and len(plain) == 2 else ""


def placed_commands(call, parts):
    """The simple commands of a line, each with `call.folder` and `call.sure` as they are where it stands.

    The guard is sure of a folder where it begins, and after a `cd` to a plain path that exists. It is unsure after every
    other change of the folder, after the end of a subshell behind any change, and after a `cd` behind `&&` in what is not
    joined to it by `&&`. A `cd` with a full path makes it sure again. `call.folder` is then its best guess.
    """
    call.line = [part for part in parts if isinstance(part, tuple)]
    outer, changed, before, joined = [], False, ";", False
    for index, part in enumerate(parts):
        if part is ENTER:
            outer.append(call.folder)
            before = ";"
        elif part is LEAVE:
            call.folder = outer.pop() if outer else call.folder
            call.sure = call.sure and not changed
        elif isinstance(part, str):
            call.sure = call.sure and (part == "&&" or not joined)
            joined = joined and part == "&&"
            before = part
        elif change_of_folder(part[0]) is None:
            yield part
        else:
            changed = True
            named = change_of_folder(part[0])
            after = next((other for other in parts[index + 1:] if not isinstance(other, tuple)), ";")
            there = os.path.normpath(os.path.join(call.folder, os.path.expanduser(named))) if literal(named) else ""
            if there and os.path.isdir(there) and before not in _ASIDE + ("||",) and after not in _ASIDE:
                call.folder, call.sure = there, call.sure or os.path.isabs(os.path.expanduser(named))
                joined = joined or before == "&&"
            else:
                call.sure = False


def of_the_team(words, folder):
    """Whether a command runs a program of the team, or a command of the author's: all that is judged of an ordinary session."""
    if not words or os.path.basename(words[0]) in _READERS:
        return False
    if author_s_program(words, folder) or runs_a_hook(words, folder) or types_a_command(words):
        return True
    return any(os.path.basename(word) in [tool + ".py" for tool in teamlib.TOOLS] and os.path.isfile(
        os.path.join(os.path.dirname(os.path.join(str(folder), word)), "teamlib.py")) for word in words)


def decide(hook_input):
    command = (hook_input.get("tool_input") or {}).get("command") or ""
    folder = hook_input.get("cwd") or os.getcwd()
    root = slots.project_of(hook_input)
    if root is None:  # neither this folder nor the one that the session was started in is a project of the team
        if teamlib.as_plugin():
            place = types.SimpleNamespace(folder=folder, sure=True, line=[])
            for words, _ in placed_commands(place, scoped_commands(without_heredocs(command)[0])):
                check_the_author_s(words, place.folder)
        return
    pmap = teamlib.map_for(root, hook_input)
    if not slots.ordinary(root, hook_input):
        teamlib.check_kind(root, hook_input)
    call = Call(hook_input, root, pmap, folder)
    line, texts = without_heredocs(command)
    parts = [(as_the_file(part[0]), part[1]) if isinstance(part, tuple) else part for part in scoped_commands(line)]
    if slots.ordinary(root, hook_input):  # its commands are its own: what is left is what makes it one of the team's
        for words, assignments in placed_commands(call, parts):
            if of_the_team(words, call.folder):
                check(call, words, assignments)
        for action in call.actions:
            action()
        return
    for text in texts:
        check_names(text.split(), root)
    call.may_be_text = bool(re.search(r"(?<!<)<<(?!<)", line))  # one whose end was not found
    for words, assignments in placed_commands(call, parts):
        check(call, words, assignments)
    check_compute_line(call, command)
    for action in call.actions:
        action()


if __name__ == "__main__":
    sys.exit(teamlib.run_guard(decide, "command guard"))
