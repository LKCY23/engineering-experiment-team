---
name: team-dashboard
description: Starts the status control plane for the team's roles, connects a project to it, and gives its addresses; or stops it. Only the author starts it, by typing /team-dashboard.
argument-hint: "[project folder] [local | lan | public | stop | forget] [--public-origin https://...] [--allow-lan-writes]"
disable-model-invocation: true
---

# The dashboard

The author typed this command to open the status control plane, or to stop it. One server in the team repository serves every project on its list: live native sessions, approvals and questions, GitHub pull requests, mode switching and worker limits. Writes are allowed on `local` and `public` (Tailscale or `--public-origin`), and read-only by default on unencrypted `lan` unless `--allow-lan-writes` is passed. It is not the team: the roles are started in a project with `/team-coordinate` or from the dashboard's new-session button.

Arguments: `$ARGUMENTS`. A folder is a project to connect. `local`, `lan` or `public` is how far the page is reached; without one, what it was, or `lan`. Optional `--public-origin https://...` admits an explicit HTTPS reverse proxy origin; `--allow-lan-writes` enables mutations over LAN. `stop` ends the page. `forget` takes the folder off the list.

`TEAM` is the team repository: the top folder of the repository that holds the real path of this skill's folder (`readlink -f`, then `git rev-parse --show-toplevel`). Run every command as `(cd "<TEAM>" && uv run python -m status.server …)`; this session stays in its folder.

## Where this session is

Inside a project of the team, with or without a role, the team's hook has carried the command out before you read this. Its lines stand beside this text and begin with "[Engineering Experiment Team] The author typed". Show the author those lines, the addresses exactly as they are, each on a line of its own; add nothing, run nothing, and go on with what this session was doing. The rest of this text is not for you.

Where no such lines stand here and this session's folder lies in a project of the team, the project holds a release before 0.10.0, or its main folder is behind. Say so, and that until then the author types the command in another folder, such as `TEAM`, with the project's folder after it. Do not try to get round a refusal.

Anywhere else, follow the steps below.

## What to do

| Order | Step |
|---|---|
| `stop` | `stop`, and say whether one ran. Nothing else |
| `forget` with a folder | `forget "<folder>"`. Say that the recording goes on until the folder `team-status` in the project's git folder is removed, and that the author removes it |
| Otherwise | The steps below |

1. Where `<TEAM>/status/ui/dist/index.html` is missing, build the page: `pnpm --dir status/ui install --frozen-lockfile`, then `pnpm --dir status/ui build`. Where Node or pnpm is missing, say so and stop.
2. A folder was given: `add "<folder>"`. It turns the recording on for that project, which is what the author asked for by naming it. Where it is refused because the project does not hold the team, say so, name `/team-deploy`, and go on without it. No folder was given: `list`; where the list is empty, say that the page will be empty and how a project is connected, and go on.
3. `start`, with `--reach` where the author named one, plus `--public-origin` or `--allow-lan-writes` if given. It starts the page in the background, where it goes on after this session ends and until the computer restarts, or finds the one that runs. Where another program has the port, say which port, and ask before you use another.
4. Give the author the addresses exactly as printed, each on a line of its own: the one for this computer, and the one for the phone. The part after `k=` is a secret: who has it and reaches this computer reads the page, and on the local network nothing is encrypted (so `lan` stays read-only by default). After the first opening the browser needs the short address only.
5. Say which projects are on the list, and that a session is recorded from its start: one that was running before its project was connected appears after it is started again.
