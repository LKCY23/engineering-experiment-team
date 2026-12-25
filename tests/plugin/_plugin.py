"""A project that holds none of the team's files, and the team's plugin loaded beside it, as Claude Code loads it.

The hooks are the ones that `hooks/hooks.json` names, run by a shell with the command that stands there; a command of a
session runs with the plugin's `bin/` on the PATH. Nothing here starts Claude Code.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "tools"))
from fixtures import Project, run  # noqa: E402

PARTS = (".claude-plugin", "agents", "skills", "hooks", "bin", "tools", "templates")


def copy_of_the_plugin(folder, version):
    """The plugin of this repository in a folder of its own, under another version."""
    folder = Path(folder)
    for name in PARTS:
        shutil.copytree(ROOT / name, folder / name, ignore=shutil.ignore_patterns("__pycache__"), dirs_exist_ok=True)
    (folder / "VERSION").write_text(version + "\n", encoding="utf-8")
    return folder


def hooks_of(plugin):
    return json.loads((Path(plugin) / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]


def fits(matcher, name):
    """Claude Code reads a matcher of letters, `_` and `|` as exact names, and every other one as a pattern."""
    if matcher in (None, "", "*"):
        return True
    if re.fullmatch(r"[A-Za-z0-9_|]+", matcher):
        return name in matcher.split("|")
    return re.search(matcher, name) is not None


class Loaded(Project):
    """A project without a file of the team's code, for sessions that have the plugin."""

    plugin = ROOT

    def copy_deployed_files(self, cwd=None):
        """The project holds none."""

    def env(self, extra=None):
        env = super().env(extra)
        if "CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS" not in (extra or {}):  # what the session that runs the tests has is none of theirs
            env.pop("CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS", None)
        env["PATH"] = str(self.bin) + os.pathsep + str(Path(self.plugin) / "bin") + os.pathsep + env["PATH"]
        return env

    def fire(self, event, session="session-1", cwd=None, env=None, named=None, plugin=None, **fields):
        """Every hook of the plugin that this event reaches, in its order: (script, finished process)."""
        folder = Path(cwd or self.root)
        plugin = str(plugin or self.plugin)
        env = dict({"CLAUDE_PROJECT_DIR": str(folder)}, **(env or {}))  # where the session was started: another place than `cwd` after a `cd`
        data = dict({"session_id": session, "cwd": str(folder), "hook_event_name": event, "transcript_path": "",
                     "permission_mode": "default"}, **fields)
        named = named if named is not None else (data.get("tool_name") or data.get("command_name") or data.get("source") or data.get("agent_type") or "")
        found = []
        for entry in hooks_of(plugin).get(event, []):
            if fits(entry.get("matcher"), named):
                for hook in entry["hooks"]:
                    done = run(["sh", "-c", hook["command"]], folder, check=False, input=json.dumps(data),
                               env=dict(self.env(env), CLAUDE_PLUGIN_ROOT=plugin))
                    found.append((re.search(r"(\w+)\.py", hook["command"]).group(1), done))
        return found

    def call(self, tool, session="session-1", cwd=None, env=None, plugin=None, worker=None, inputs=None, **tool_input):
        """What the hooks say of a tool call: "" where all let it through, else the reasons. `inputs` adds to the call's own."""
        tool_input = dict(tool_input, **(inputs or {}))
        fields = {"agent_id": worker, "agent_type": "general-purpose"} if isinstance(worker, str) else worker or {}
        found = self.fire("PreToolUse", session, cwd, env, plugin=plugin, tool_name=tool, tool_input=tool_input, **fields)
        return "\n".join(done.stderr for _, done in found if done.returncode == 2)

    def shell(self, command, session="session-1", cwd=None, env=None, plugin=None, **fields):
        """A session's shell command: the hooks, and where they let it through the command itself. (exit code, output)."""
        said = self.call("Bash", session, cwd, env, plugin=plugin, command=command, **fields)
        if said:
            return 2, said
        there = self.env(env)
        there["PATH"] = str(Path(plugin or self.plugin) / "bin") + os.pathsep + there["PATH"]
        done = run(["bash", "-c", command], cwd or self.root, check=False, env=there)
        return done.returncode, done.stdout + done.stderr

    def told(self, event, session="session-1", cwd=None, env=None, plugin=None, **fields):
        """What the hooks of an event put into a session's context."""
        texts = []
        for _, done in self.fire(event, session, cwd, env, plugin=plugin, **fields):
            text = done.stdout.strip()
            if text.startswith("{"):
                text = json.loads(text).get("hookSpecificOutput", {}).get("additionalContext", "")
            texts.append(text)
        return "\n".join(text for text in texts if text)

    def typed(self, command, words="", session="session-1", cwd=None, env=None, plugin=None):
        """The author types a command: (whether a hook refused, what the session is told)."""
        found = self.fire("UserPromptExpansion", session, cwd, env, named=command, plugin=plugin, command_name=command,
                          command_args=words, expansion_type="slash_command", command_source="plugin")
        refused = [done.stderr for _, done in found if done.returncode == 2]
        said = [json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"] for _, done in found if done.stdout.strip()]
        return bool(refused), "\n".join(refused + said)
