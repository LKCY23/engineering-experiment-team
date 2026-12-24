"""Rule 4 against the shell itself (docs/protection.md, Section 5, "How a command is read").

Random shell lines are run for real, with a stand-in for `git` that writes down where it ran, and the guard is asked about
each. The property: a `git` command that ran at home is not refused. Lists of shell forms are never
complete; on 2 Dec 2026 the reading before this one refused 290 of 4,000 such lines wrongly.

To run more: RANDOM_LINES=4000 RANDOM_SEED=11 uv run pytest tests/hooks/test_random_lines.py
"""
import importlib.util
import os
import random
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import spec

sys.path.insert(0, str(spec.ROOT / "tools"))
import teamlib  # noqa: E402

LINES = int(os.environ.get("RANDOM_LINES", 250))
SEED = int(os.environ.get("RANDOM_SEED", 1))
SHELLS = [shell for shell in ("bash", "zsh") if shutil.which(shell)]


@pytest.fixture
def world(tmp_path, monkeypatch):
    """Three worktrees under a main folder, a stand-in for git, and the guard with the rest of the project left out."""
    base = Path(os.path.realpath(tmp_path))
    main = base / "main"
    trees = main / ".claude/worktrees"
    for name in ("dev", "exp", "oth"):
        (trees / name / "src").mkdir(parents=True)
    (base / "bin").mkdir()
    git = base / "bin/git"
    git.write_text('#!/bin/bash\nf="$PWD"\nif [ "$1" = "-C" ]; then f="$(cd "$2" 2>/dev/null && pwd -P)" || exit 1; shift 2; fi\n'
                   'echo "$f|$*" >> "%s"\n' % (base / "log"))
    git.chmod(0o755)
    where = importlib.util.spec_from_file_location("command_guard", spec.ROOT / "hooks/command_guard.py")
    guard = importlib.util.module_from_spec(where)
    where.loader.exec_module(guard)

    def another(folder, root, hook_input):
        there = Path(os.path.realpath(teamlib.existing_folder(Path(folder))))
        if there == trees / "dev" or trees / "dev" in there.parents or not (there == main or main in there.parents):
            return None
        return next((str(tree) for tree in (trees / "exp", trees / "oth") if there == tree or tree in there.parents), str(main))

    class Map:
        data = {}
        remote = "origin"

        def commands(self, name):
            return []

    monkeypatch.setattr(teamlib, "another_s_worktree", another)
    monkeypatch.setattr(teamlib, "is_main_folder", lambda folder: str(folder) == str(main))
    monkeypatch.setattr(teamlib, "project_root", lambda folder: trees / "dev")
    monkeypatch.setattr(teamlib, "map_for", lambda root, hook_input: Map())
    monkeypatch.setattr(teamlib, "check_kind", lambda root, hook_input: None)
    monkeypatch.setattr(teamlib, "role_of", lambda root, hook_input: ("developer", "S1-T1"))
    monkeypatch.setattr(guard.slots, "standing", lambda root, session, started=None: None)
    judge, guard.refused = guard.check_another_s_part, []

    def judged(call, words):
        try:
            judge(call, words)
        except teamlib.Refusal:
            guard.refused.append(words)
            raise

    guard.check_another_s_part = judged
    guard.another = another
    guard.base, guard.main, guard.trees = base, main, trees
    return guard


def a_line(pick, number, dev, exp, oth, gone):
    def read():
        return pick("git status -sb", "git log -1 --format='%h (x) #1'", "grep -n \"(\" f.py || true", "grep -c ')' f.py || true",
                    "echo \"a; b && c\"", "echo 'x | y'", "true # a note (here)", "# a comment line\ntrue", "printf '%s\\n' \"# t\" > t.md",
                    "cat > n.md <<'EOF'\ncd {exp}\ngit commit -m x\n(\nEOF", "cat > n.md <<\\EOF\n  EOF\ngit -C {exp} reset --hard\nEOF",
                    "cat > n.md <<-EOF\n\tgit merge x\n\tEOF", "x=$(cd {exp} && git rev-parse HEAD)", "x=\"$(cd {exp} && git status)\"",
                    "x=`cd {exp}; pwd`", "case a in a) git status;; b) true;; esac", "for i in 1 2; do (cd {exp} && git status); done",
                    "{{ git status; }}", "bash -c 'cd {exp} && git status'", "[ -d src ] || true", "echo $((1+(2*3)))", "git -C {exp} status",
                    "git -C {oth} log", "ls | head -1", "echo ok 2>&1 >/dev/null", "diff <(echo a) <(echo a)", "echo \"it's\"", "echo \\(",
                    "git worktree list", "f() {{ git status; }}; f", "cat <<< 'cd {exp}'")

    def move():
        return pick("cd {exp}", "cd '{oth}'", "cd \"$OLDPWD\"", "cd - >/dev/null", "cd -P {dev}", "pushd {exp} >/dev/null", "popd >/dev/null",
                    "cd {dev}", "cd {dev}/src", "cd src", "cd ..", "H={dev}; cd \"$H\"", "cd ../exp", "cd ../dev", "[ -d nope ] && cd {exp}; true",
                    "[ -d src ] && cd {exp}", "cd nope 2>/dev/null || true", "if true; then cd {dev}; fi",
                    "if cd {exp}; then git status; cd - >/dev/null; fi", "{{ cd {dev}; }}", "for d in 1; do cd {dev}; done", "eval 'cd {dev}'",
                    "cd {exp} | cat", "false || cd {dev}", "true || cd {exp}", "cd", "cd {gone} 2>/dev/null; true", "g() {{ cd {dev}; }}; g",
                    "command cd {dev}", "builtin cd {dev}", "cd -- {dev}", "cd {exp} & wait", "test -d {exp} && cd {exp} && git status && cd {dev}")

    def change():
        return pick("git commit -qm 'a; (b)'", "git add -A", "git reset --hard", "git -C {dev} commit -m x", "V={dev}; git -C \"$V\" commit",
                    "git stash", "git checkout -- f.py", "git merge x", "git -C src commit -m x") + " --mark=%d" % number(1, 10**9)

    def joined(depth):
        parts = []
        for _ in range(number(1, 4)):
            kind = number(1, 100)
            parts.append(read() if kind <= 38 or not depth and kind > 84 else move() if kind <= 68 else change() if kind <= 84
                         else "(" + joined(depth - 1) + pick("", "\n") + ")")
        line = parts[0]
        for part in parts[1:]:
            own_line = line.rstrip().endswith("EOF") or "#" in line.rsplit("\n", 1)[-1]
            line += ("\n" if own_line else pick(" && ", "; ", "\n", " && ", " || true; ")) + part
        return line + ("\n" if line.rstrip().endswith("EOF") or "#" in line.rsplit("\n", 1)[-1] else "")

    return joined(2).format(dev=dev, exp=exp, oth=oth, gone=gone)


@pytest.mark.parametrize("seed", [SEED, SEED + 1])
def test_no_line_that_changes_nothing_of_another_role_is_refused(world, seed):
    chance = random.Random(seed)
    dev, log = world.trees / "dev", world.base / "log"
    environment = {"PATH": "%s:/usr/bin:/bin" % (world.base / "bin"), "HOME": str(world.base), "PWD": str(dev)}
    wrongly, rightly, judged = [], 0, 0
    for _ in range(LINES):
        line = a_line(lambda *choices: chance.choice(choices), chance.randint, dev, world.trees / "exp", world.trees / "oth", world.trees / "gone")
        shell = chance.choice(SHELLS)
        log.unlink(missing_ok=True)
        done = subprocess.run([shell, "-f" if shell == "zsh" else "--norc", "-c", line], cwd=dev, env=environment, capture_output=True,
                              text=True, timeout=60)
        if any(words in done.stderr for words in ("syntax error", "parse error", "unmatched")):
            continue  # no line of this shell
        judged += 1
        acts = [act.split("|") for act in log.read_text().splitlines()] if log.exists() else []
        changed = [act for act in acts if act[1].split()[0] in world.CHANGES + ("stash",)]
        elsewhere = [act for act in changed if world.another(act[0], dev, {})]
        world.refused.clear()
        try:
            world.decide({"cwd": str(dev), "session_id": "s", "tool_name": "Bash", "tool_input": {"command": line}})
        except teamlib.Refusal as refusal:
            # A command that a condition skipped ran nowhere, and is refused for what it would have changed.
            mark = next((word for word in world.refused[-1] if word.startswith("--mark=")), "none")
            at_home = [act for act in changed if act not in elsewhere]
            rightly += bool(elsewhere)
            if any(mark in act[1].split() for act in at_home):
                wrongly.append("%s: %s\n%s\n%s" % (shell, refusal, line, acts))
    assert judged > LINES * 0.9
    assert not wrongly, "\n\n".join(sorted(wrongly, key=len)[:3])
    assert rightly, "the guard does refuse where it is sure"
