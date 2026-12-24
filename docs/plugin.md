# The team as a plugin

This document says how the team is loaded into one session of a project and into no other. It replaces the copy of the team that a project holds in `.claude/` (`docs/deployment.md`). Until a project is moved, that copy works there as before, and the plugin does nothing beside it.

It is in English only.

## 1. What a session has

The plugin is named `eet`. A session has it when it was started with it, and nothing in the project loads it. Its folder is a release of this repository:

| Part | What it is |
|---|---|
| `.claude-plugin/plugin.json` | The name and the version |
| `agents/`, `skills/` | The roles and the skills. Claude Code writes the plugin's name in front: `eet:reviewer`, `eet:team-protocol` |
| `hooks/hooks.json` | The same hooks that `hooks/settings-fragment.json` registers in a project, run from the plugin's folder |
| `bin/eet` | `eet role`, `eet bus`, `eet check` and `eet deliver` run the tool of that name in `tools/`. Claude Code puts this folder on the `PATH` of a session that has the plugin, and of its workers |
| `tools/`, `status/`, `VERSION` | The tools, the server of the status page, and the version |

The author's commands answer to both their names, `/team-mode` and `/eet:team-mode`.

The hooks and `eet` hand the plugin's folder to what they start, in the variable `EET_PLUGIN`. That is how the team's code knows that it belongs to the plugin, and not to a copy in the project.

A session that is resumed without the plugin keeps the text of its role and has none of the guards. So every role file, and the skills `eet:team-protocol` and `eet:team-coordinate`, say to stop where the shell does not find `eet`. A session loads `eet:team-protocol` itself: Claude Code puts the skills that a role file names into a worker's context, and not into that of a session started with `--agent`.

### One text for both

The texts of `agents/` and `skills/` are written for the plugin. `tools/deploy.py` turns `eet check` into `python3 .claude/team/check.py`, and `eet:team-protocol` into `team-protocol`, when it writes them into a project that holds the team's files. What a hook or a tool says names the command that works where it runs.
