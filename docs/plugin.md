# The team as a plugin

This document says how the team is loaded into one session of a project and into no other. It is the only way in which a project has the team (D-80). Until 0.27.1 a project could hold a copy of the team in `.claude/`; Section 7 says how one that still does goes over.

It is in English only.

## 1. What a session has

The plugin is named `eet`. A session has it when it was started with it, and nothing in the project loads it. Its folder is a release of this repository:

| Part | What it is |
|---|---|
| `.claude-plugin/plugin.json` | The name and the version |
| `agents/`, `skills/` | The roles and the skills, and with them `/team-dashboard` from `author/skills/`. Claude Code writes the plugin's name in front: `eet:reviewer`, `eet:team-protocol` |
| `hooks/hooks.json` | The hooks, and what each of them is run for, from the plugin's folder |
| `bin/eet` | `eet role`, `eet bus`, `eet check` and `eet deliver` run the tool of that name in `tools/`. Claude Code puts this folder on the `PATH` of a session that has the plugin, and of its workers |
| `tools/`, `status/`, `VERSION` | The tools, the server of the status page, and the version |

The author's commands answer to both their names, `/team-mode` and `/eet:team-mode`.

The hooks and `eet` hand the plugin's folder to what they start, in the variable `EET_PLUGIN`. That is how the team's code knows that Claude Code loaded it with the plugin, and that a session without a role is an ordinary one. Run without it, as a test does, a hook holds every session.

A session that is resumed without the plugin keeps the text of its role and has none of the guards. So every role file, and the skills `eet:team-protocol` and `eet:team-coordinate`, say to stop where the shell does not find `eet`. A session loads `eet:team-protocol` itself: Claude Code puts the skills that a role file names into a worker's context, and not into that of a session started with `--agent`.

## 2. Releases

```text
~/.local/share/engineering-experiment-team/
  versions/<version>/              the plugin of one release, never changed once it is there
    .installed.json                written last: the release, and the checksum of each of its files
  projects/<id>/current            the link to the release that this project uses
  projects/<id>/project.json       which folder the project is
```

On a computer that had the team before 0.28.0, the same folder also holds a clone of the repository, from which projects with the team's files were updated. Nothing uses it any more, and nothing is written into it. The first installation or update by 0.28.0 takes the author's links `~/.claude/skills/team-deploy` and `~/.claude/skills/team-dashboard` away, where they lead into that clone.

| What | Rule |
|---|---|
| A release is installed | `tools/installed.py install <tag> --repository <owner/name>`, or `/team-update`. It gets a folder of its own, from the tag, with its Python environment and its built page. The others are not touched. Where the environment cannot be made, nothing is installed. Where the page cannot be fetched, the release is installed without it, and installing it again fetches the page alone. In the end its folders are closed for writing, so that nothing is added to them, compiled files of Python included. A folder without its last file is what an interrupted installation left, and nobody uses it. A folder that somebody changed is not used either |
| A project is put on a release | `tools/deploy.py switch --project <path> --to <tag>`, or `/team-update`. The link is replaced in one step, and `host.json` names the same release. Refused while anybody holds a role in the project: a session of the app names the link and not the folder behind it, so moving it would put another release's hooks into an open session |
| Every hook | Compares the release that is loaded with the one the session's marker names. Where they differ, the session reads and changes nothing |
| A role is set | Refused where the session has another release than the project uses, and where the project's records have a form that the release does not read |
| The status server | One release on a computer. One of another release is not started in its place while roles are held |
| A release is taken away | By hand alone: `tools/installed.py prune <version>`. Refused while a link, a slot, the marker of a session that was not released, or the running server refers to it, and while the record of a known project cannot be read |

`record_format` in `team/project.json` numbers the form of the project's records. A map without it has the form 1. An update of the team needs a change in the project only where that number changes.

`/team-update` in a session with the plugin installs the newest release and puts the project on it. Nothing in the project changes: there is no commit and no pull request.

## 3. A new project

Run `python3 <release>/tools/deploy.py setup --project <path>`, with `<release>` the folder of an installed release. It writes what is the project's own and is missing, and changes no file that is there:

- the project map, the board, the delegations, the lessons, the plan and the two logs, from `templates/`;
- in `.claude/settings.json`, a `Read(...)` deny rule for each sealed path of the map. They are the project's from then on, and hold every session of Claude Code there.

None of the team's agents, skills, hooks, texts or workflows is among them. It puts the project on the release, and prints how a session of the team is started on each host. Complete the map with the author, run `setup` once more, which adds what follows from the map, and commit.

## 4. The command line

`team-status cli-start <project>` starts the team, and `team-status resume <slot> [--project <folder>]` opens one of its sessions again in the terminal in which it is typed. Both, the panes and the server give every start and every resume the same:

| Given | Why |
|---|---|
| `--plugin-dir <versions/version>`; for the SDK `plugins` | A session that is resumed without it has none of the guards. The folder itself is named, and not the link |
| `--agent eet:<role>`, beside `--resume` as well | The role. For the SDK an agent does not make a session a new one: a session is new until its first turn |
| `--settings` with `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=0` and `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1` under `env` | The author's own settings may turn agent teams on, and win over a plain variable. They do not win over `--settings` |

`claude --resume <id>` alone gives a session none of that. The launchers and the server take `CLAUDE_CODE_PLUGIN_DIRS` out of their own environment, so that nothing they start gets the plugin by being started from there. An ordinary session that the page writes to gets no plugin, no agent and no settings. A session is ordinary only where it has no marker and never had a slot: one that lost its marker is resumed with the plugin, and its guards then hold it.

The server's release is the project's release, or `cli-start`, `resume` and a message to a session that holds a role say which program to run, before anything of it is done: also to a session that is open already, and for a command of the author's that is typed there.

No session runs what only the author runs: `team-status cli-start`, `cli-stop` or `resume`; `deploy.py setup` or `switch`, and what an older release's `deploy.py` has beside them; `installed.py install` or `prune`; and `selfupdate.py`. A change of the host releases every role, and a release is what holds the sessions. Nor does a session run a hook of the team by hand: what it hands to one is made up, the author's word among it. The command guard refuses all of this. `/team-update` does its work in its own hook.

`scripts/verify_plugin_cli.py` tries all of this with the real `claude` and a stand-in for the model, in a temporary home folder: start, resume, the settings, a session that was started as a role and has not set it, one that left its project with a `cd`, a worker in a worktree of its own, the bus, a released session, and an ordinary one beside them. The test suite never runs it.

## 5. The desktop app

The app loads the plugin for the sessions of one saved environment of the project, and for no session that is opened from the plain folder. The author makes that environment once, in the app:

| Variable | Value |
|---|---|
| `CLAUDE_CODE_PLUGIN_DIRS` | The link that `setup` printed: `~/.local/share/engineering-experiment-team/projects/<id>/current`, written out in full |
| `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS` | `0` |
| `CLAUDE_CODE_DISABLE_AUTO_MEMORY` | `1` |

Make it for the project's main folder, with a worktree for each session. Give it a name that tells it from the plain folder, such as "a study, the team", and look at that name before starting a session. The first session of the team is opened from it by hand, in a worktree of its own, and the author types `/eet:team-coordinate` there.

**The main folder is trusted in the app before the first role is started.** The app makes every worktree from the project's main folder, also for a session that stands in another worktree, and only where that folder, or one above it, is trusted. Where it is not, the app asks nothing: it starts the new session in the folder of the one that started it, and says so to that one afterwards. An environment for the main folder asks for this trust by itself. One that was made for a worktree, such as that of the branch `records`, asks for the trust of that worktree alone: there the author opens the main folder in the app once and trusts it. If it is forgotten, no harm is done: a role is not set in a worktree where another session holds one (`docs/session-bus.md`, Section 3.2).

| Matter | Rule |
|---|---|
| A role that the Coordinator starts | With `use_worktree: true` and without `cwd`: the new session then has a worktree of its own and the environment of the Coordinator's |
| A role in a worktree that is there already, such as a replacement | Also without `cwd`, and with `use_worktree: false`: it stands in the Coordinator's folder and has the environment of the Coordinator's session. That needs no `preset`, whose name the Coordinator does not know. Its first command is `cd <worktree> && eet role set <role> <task>`. The app sets its shell back to the folder it was started in after every command, so each later one begins with `cd <worktree> &&` as well. What it changes without it is refused: the role's worktree is the one it was set in |
| `cwd` | Never, for a role. The session would have no environment, so neither the plugin nor its guards, and the app refuses a call with both `cwd` and `preset`. `session_guard.py` refuses `cwd` |
| Whether it started | Once `eet role holders` lists it. The role is recorded by the plugin's hook, so a session that stands there has the hooks. Before that it gets no brief |
| Autopilot | The app starts no session in a turn that another session's message began. Spare sessions are opened in advance from the environment |
| Agent teams | The author's own settings may win over the variable. So `worker_guard.py` refuses the calls of agent teams in a role's session: `TeamCreate`, `TeamDelete`, a worker with `team_name`, and one with `name` while they are on |
| A release | The environment names the link, so it stays as it is when the project is put on another release (Section 2) |

What the app does with an environment is not documented. It was tried in the app on 25 Dec 2026 (`docs/dependencies.md`, rows 96 and 97), and may change with the app. The first run on a computer is therefore a check: a role is started both ways, the app is closed and opened, a role is replaced, and an ordinary session is open beside them.

## 6. A session without a role

| Session | What the plugin does |
|---|---|
| Has no plugin | Nothing: it is not there |
| Has the plugin, and never had a role | Says so once, as the session begins. After that no hook holds it, tells it anything or records it: what it reads, writes, pushes and merges is its own matter, and the project's own rules and GitHub's settings are all there is |
| Has a role, and holds its slot | The rules of the team |
| Was started as a role, with `--agent eet:<role>`, and has not set it yet | It may read and set its role, and starts no worker. An agent of the author's own that is called `developer` is no role |
| Had a role: it was released, its marker is missing or damaged, or another release is loaded | It may read, and changes nothing |

A session does not leave its rules behind with a `cd`. In a folder outside every project of the team, and in another project, whatever lies there, it is judged by the project that Claude Code started it in, where that one holds it: the session has or had a role there, or was started as one.

So a role is set in a worktree of the project that the session was started in, and nowhere else. A session that was started as a role sets that one and no other.

Two things hold in every session that has the plugin. No text that a tool sends elsewhere has a line that begins with a command of the author's, `/team-...` or `/eet:team-...`. And the team's own programs are judged as ever: `eet role set` makes the session one of the team's, in a call of its own with at most `cd <worktree> &&` before it, and `eet bus`, `eet deliver` and `team-status` need a role, or the author. What only the author runs is refused outside every project too.

So held-out data is closed to an ordinary session by the project's deny rules alone. They hold Claude Code's own tools and the shell commands that it recognises, and not a script that opens the file (`docs/protection.md`, Section 5).

A file of the team's own in a project is one that came back, with an old branch as a rule. Where hooks, a skill or a role of the team lie there, or settings that name its hooks, the old copy would load the team a second time. The plugin then sets no role, and a session with a role changes nothing until the files are gone: a worktree on an old branch merges the default branch. Check 8 of `eet check` and `deploy.py status` name such a file.

## 7. A project that still holds the team's files

This release does not write, renew or remove them. A project that was deployed into goes over with the release `0.27.1`, whose `docs/plugin.md`, Section 7, gives every step:

| Step | With | What |
|---|---|---|
| 1 | `deploy.py bridge` of 0.27.1 | One pull request takes the agents, skills, hooks, settings, tools and the block in `CLAUDE.md` out. Three files and the team's workflows stay for GitHub, with a lock that says `bridge` |
| 2 | `deploy.py switch` | The project is put on a release. From here on its sessions load the plugin |
| 3 | `deploy.py setup` | The project's own checks come (`docs/project-ci.md`). Once their pull request is merged, GitHub requires `project-tests` and `project-integrity`, and no check of the team's |
| 4 | `deploy.py remove` of 0.27.1 | One pull request takes the three files, the workflows and the lock out. The project map names no path of theirs any more |

| Between them | Rule |
|---|---|
| After step 2, this release works in such a project | Its sessions run as in any other. `eet check` passes, and says in a note what is left; `deploy.py status` does the same |
| Before step 1 is merged | No role is set, and `/team-update` and `team-status` refuse: they say to do step 1 |
| A record of the time before | May name a file of the team's among its `inputs`. It stays as it is: check 7 takes such a name as good where the file was there in the commit that changed the record last. A record that is written or changed later is not excused, nor is a name that was wrong when it was written |

## 8. Going back

A project that no longer wants the team closes the team's sessions. Nothing in it loads the team, so there is nothing to take out: its records are plain files, and its checks in GitHub are its own. The environment in the app and the folder `projects/<id>` can go.
