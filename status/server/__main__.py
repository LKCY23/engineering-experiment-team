"""The commands of the status tool. Run in the team's repository: `python -m status.server <command>`."""
from __future__ import annotations

import argparse
import json
import os
import shlex
import sys
import time
import urllib.error
import urllib.request

from . import background, build, team_plugin, terminal_ui
from .bus_store import BusStore
from .pairing import PairingStore
from .web import DEFAULT_REACH, REACH, Projects, Status, addresses, bridge_secret, pair_routes, serve, the_token
from .workspace import PeerStore, WorkspaceStore

import installed  # noqa: E402 - `build` puts the tools on the path

COLUMNS = ("Not started", "In work", "In review", "Done")
REACH_WORDS = {"local": "this computer only", "lan": "this computer and the local network",
               "public": "this computer, the local network, and your own devices over the private network"}
STATE_WORD = {"working": "working", "waiting": "NEEDS YOU", "idle": "idle", "ended": "ended", "stale": "no sign", "failed": "failed"}


def since(text, now):
    stamp = build.stamp_of(text)
    if stamp is None:
        return ""
    minutes = max(0, int((now - stamp) // 60))
    return "now" if minutes < 1 else "%dm" % minutes if minutes < 60 else "%dh" % (minutes // 60) if minutes < 1440 else "%dd" % (minutes // 1440)


def as_text(record, now=None):
    """One project's record as text for a terminal."""
    now = now or time.time()
    if record.get("error"):
        return "%s\n  could not be read: %s\n" % (record["label"], record["error"])
    stages = record["stages"]
    closed = sum(1 for stage in stages if stage["state"] == "closed")
    lines = ["%s   stage %s, %d of %d stages closed, team %s" % (record["label"], record["stage"], closed, len(stages), record["team"])]
    if not record["turned_on"]:
        lines.append("  The tool is not turned on here, so nothing is known of the sessions.")
    for problem in record["problems"]:
        lines.append("  ! " + problem["text"])
    mode = record.get("mode") or {}
    if mode.get("autopilot"):
        lines.append("  Autopilot, for %s%s%s." % (since(mode["since"], now) or "?",
                                                        ", until " + mode["end"] if mode.get("end") else "",
                                                        ", to the close of stage %d" % mode["stage"] if mode.get("stage") is not None else ""))
    lines.append("")
    lines.append("  Needs you: %d" % len(record["waiting"]))
    for item in record["waiting"]:
        where = "pull request %s" % item["pr"] if item["pr"] else item["where"]
        lines.append("    %-8s %s   (%s, %s)" % (item["kind"], item["title"], where, since(item["at"], now)))
    lines.append("")
    lines.append("  Roles: %d with a session" % len(record["roles"]))
    for role in record["roles"]:
        workers = ", %d worker%s" % (len(role["workers"]), "" if len(role["workers"]) == 1 else "s") if role["workers"] else ""
        lines.append("    %-14s %-10s %-5s %s%s" % (role["role"], STATE_WORD.get(role["state"], role["state"]), since(role["since"], now), role["task"] or "records", workers))
        said = (role["last"] or "").strip().split("\n")[-1].strip()
        if said:
            lines.append("      %s" % (said if len(said) <= 110 else said[:107] + "..."))
    lines.append("")
    shown = [task for task in record["tasks"] if task["stage"] == record["stage"]]
    lines.append("  Stage %s: %d tasks" % (record["stage"], len(shown)))
    for index, name in enumerate(COLUMNS):
        column = [task for task in shown if (0 if task["step"] <= 1 else task["step"] - 1) == index]
        if not column:
            continue
        lines.append("    %s" % name)
        for task in column:
            extra = [task["state"]]
            if task["holder"]:
                extra.append("the %s holds, round %s" % (task["holder"], task["round"]))
            if task["pr"]:
                extra.append("#%s" % task["pr"] + (" checks " + task["checks"] if task["checks"] else ""))
            lines.append("      %-7s %-44s %s" % (task["id"], task["title"][:44], ", ".join(extra)))
    return "\n".join(lines) + "\n"


def as_start(reach, port, token, count, found=None, end="Stop it with Ctrl-C.", public_origin=None):
    """What `serve` and `start` print: whom the server answers, and the page's address for each way in."""
    lines = ["Team status, for %d project%s. It answers %s." % (count, "" if count == 1 else "s", REACH_WORDS[reach])]
    for where, address, note in found if found is not None else addresses(reach, port, token, public_origin=public_origin):
        lines.append("  %-26s %s" % (where + ":", address or "none: " + note) + ("   (%s)" % note if address and note else ""))
    lines.append(end)
    return "\n".join(lines)


def main(argv=None):
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    if raw_argv and raw_argv[0] == "tui-pane":
        if len(raw_argv) != 2:
            raise SystemExit("usage: python -m status.server tui-pane <launch_file>")
        return terminal_ui.run_tui_pane(raw_argv[1])
    if raw_argv and raw_argv[0] == "tui-relay":
        relay_parser = argparse.ArgumentParser(prog="python -m status.server tui-relay")
        relay_parser.add_argument("--parent-pid", type=int, required=True)
        relay_parser.add_argument("--ready-file", default=None)
        ns = relay_parser.parse_args(raw_argv[1:])
        return terminal_ui.serve_tui_relay(ns.parent_pid, ready_file=ns.ready_file)

    team_plugin.keep_to_itself()  # nothing that is started from here gets the plugin by being started from here
    parse = argparse.ArgumentParser(prog="python -m status.server", description="The status tool of the Engineering Experiment Team.")
    commands = parse.add_subparsers(dest="command", required=True)
    for name, text in (("add", "turn the tool on for a project, and put it on the list"), ("forget", "take a project off the list")):
        command = commands.add_parser(name, help=text)
        command.add_argument("folder", help="a folder of the project")
    commands.add_parser("list", help="the projects on the list")
    for name, text in (("text", "the status as text"), ("build", "the status record, as JSON")):
        command = commands.add_parser(name, help=text)
        command.add_argument("folder", nargs="?", help="one project's folder; every listed project otherwise")
        command.add_argument("--no-github", action="store_true", help="do not ask GitHub")
    command = commands.add_parser("serve", help="the page")
    command.add_argument("--port", type=int, default=8765)
    command.add_argument("--reach", choices=tuple(REACH), default=DEFAULT_REACH,
                         help="whom the server answers: this computer only (local); the local network too (lan, the default); "
                              "your own devices over the private network too (public). No level answers the open internet")
    command.add_argument("--public-origin", default=None, help="explicit HTTPS origin (e.g. https://desk.example.ts.net) for loopback proxy")
    command.add_argument("--allow-lan-writes", action="store_true", help="allow POST/PATCH writes over unencrypted LAN")
    command.add_argument("--no-token", action="store_true", help="answer without the secret in the address")
    command.add_argument("--no-github", action="store_true", help="do not ask GitHub")
    command = commands.add_parser("start", help="the page, in the background: it goes on when the terminal is closed")
    command.add_argument("--port", type=int, default=None, help="8765 where none runs yet")
    command.add_argument("--reach", choices=tuple(REACH), default=None, help="as with serve; the one that runs already, or %s" % DEFAULT_REACH)
    command.add_argument("--public-origin", default=None, help="explicit HTTPS origin for loopback proxy")
    command.add_argument("--allow-lan-writes", action="store_true", help="allow POST/PATCH writes over unencrypted LAN")
    command.add_argument("--no-github", action="store_true", help="do not ask GitHub")
    commands.add_parser("stop", help="end the page that runs in the background")
    commands.add_parser("pair", help="mint a one-time 90s code and pairing link for a mobile device")
    commands.add_parser("peer-info", help="print this node's machine id, name, port and peer token as JSON")
    command = commands.add_parser("peer-add", help="register a remote peer status server on this hub")
    command.add_argument("--name", required=True, help="display name of the remote machine (e.g. MacBook)")
    command.add_argument("--url", required=True, help="loopback or Tailscale URL of the remote status server")
    command.add_argument("--token", required=True, help="secret token from the remote machine's peer-info")
    command.add_argument("--id", dest="peer_id", default=None, help="optional stable slug id")
    command.add_argument("--tunnel-port", type=int, default=None, help="optional tunnel port number")
    command = commands.add_parser("node-name", help="set this machine's display name on the dashboard")
    command.add_argument("name", help="display name (e.g. 'MacBook' or 'Mac mini')")
    command = commands.add_parser("cli-start", help="start a project in CLI bus host mode with an active Coordinator")
    command.add_argument("folder", help="a folder of the project")
    command.add_argument("--prompt", default="", help="optional initial prompt to send to the Coordinator")
    command.add_argument("--headless", action="store_true",
                         help="run windowlessly in the background without opening a terminal TUI (managed via /team-dashboard)")
    command.add_argument("--detach", action="store_true",
                         help="detach immediately after starting background headless mode")
    command.add_argument("--split", nargs="?", const="auto", default=None, choices=terminal_ui.SPLIT_CHOICES,
                         help="terminal pane splitter for TUI mode: auto, ghostty, iterm, tmux, or none (default: auto)")
    command.add_argument("--no-split", action="store_true",
                         help="run Coordinator TUI in the current pane without auto-splitting worker panes")
    command.add_argument("--driver", choices=("auto", "tui", "headless", "sdk"), default="auto",
                         help=argparse.SUPPRESS)
    command.add_argument("--max-sessions", type=int, default=6, help="maximum concurrent active bus sessions")
    command.add_argument("--max-per-role", type=int, default=2, help="maximum concurrent active sessions per non-coordinator role")
    command.add_argument("--switch-host", action="store_true", help="override active Desktop session check when switching hosts")
    command.add_argument("--port", type=int, default=None, help="8765 where none runs yet")
    command.add_argument("--reach", choices=tuple(REACH), default=None, help="as with start; the one that runs already, or %s" % DEFAULT_REACH)
    command.add_argument("--no-github", action="store_true", help="do not ask GitHub")
    command = commands.add_parser("resume", help="open a role's session again in this terminal, with the team's plugin and guards")
    command.add_argument("slot", help="the slot, as `cli-start` and the page name it, such as coordinator or developer-2")
    command.add_argument("--project", default=".", help="a folder of the project; this one otherwise")
    command = commands.add_parser("cli-stop", help="release CLI bus host mode for a project")
    command.add_argument("folder", help="a folder of the project")
    args = parse.parse_args(raw_argv)
    projects = Projects()
    try:
        if args.command == "add":
            print("The status tool is on for %s." % projects.add(args.folder))
            print("Its sessions are recorded from their next start. Sessions that run already send nothing.")
        elif args.command == "forget":
            print("%s is off the list. Its recorded events stay in its git folder until you remove them." % projects.forget(args.folder))
        elif args.command == "list":
            print("\n".join(projects.folders()) or "No project is on the list. Add one: python -m status.server add <project folder>")
        elif args.command in ("text", "build"):
            if args.folder:
                root = build.teamlib.main_folder(build.teamlib.project_root(args.folder) or args.folder)
                records = [build.project_record(root, ask_github=not args.no_github)]
            else:
                records = Status(projects, ask_github=not args.no_github).record()["projects"]
            if args.command == "build":
                print(json.dumps(records[0] if args.folder else records, indent=2, ensure_ascii=False))
            else:
                print("\n".join(as_text(record) for record in records) if records else "No project is on the list.")
        elif args.command == "start":
            found = background.running()
            replaced = background.give_way(found)
            wanted = {
                "port": args.port or (found or {}).get("port") or 8765,
                "reach": args.reach or (found or {}).get("reach") or DEFAULT_REACH,
                "public_origin": args.public_origin if args.public_origin is not None else (found or {}).get("public_origin"),
                "allow_lan_writes": True if args.allow_lan_writes else bool((found or {}).get("allow_lan_writes", False)),
            }
            current = (
                (found or {}).get("port"), (found or {}).get("reach"), (found or {}).get("version"),
                (found or {}).get("public_origin"), bool((found or {}).get("allow_lan_writes", False)),
            )
            desired = (wanted["port"], wanted["reach"], background.version(), wanted["public_origin"], wanted["allow_lan_writes"])
            if found and current != desired:
                if not replaced:
                    background.stop()
                found = None
            if not found:
                background.start(
                    wanted["port"], wanted["reach"], ask_github=not args.no_github,
                    public_origin=wanted["public_origin"], allow_lan_writes=wanted["allow_lan_writes"],
                )
            print(as_start(wanted["reach"], wanted["port"], the_token(), len(projects.folders()),
                           end="It runs in the background. Stop it with: python -m status.server stop",
                           public_origin=wanted["public_origin"]))
        elif args.command == "stop":
            print("The page is stopped." if background.stop() else "No page runs in the background.")
        elif args.command == "pair":
            found = background.running()
            port = (found or {}).get("port") or 8765
            reach = (found or {}).get("reach") or DEFAULT_REACH
            public_origin = (found or {}).get("public_origin")
            allow_lan_writes = bool((found or {}).get("allow_lan_writes", False))
            ticket = PairingStore().mint_ticket()
            code = ticket["code"]
            print("One-time pairing code (valid for %ds): %s %s" % (ticket["ttl_seconds"], code[:3], code[3:]))
            for route in pair_routes(reach, port, public_origin=public_origin, allow_lan_writes=allow_lan_writes):
                print("  %-12s %s/pair?c=%s" % (route["id"] + ":", route["origin"], ticket["ticket"]))
            if found is None:
                print("Note: no background server was detected; start it first with: python -m status.server start")
        elif args.command == "peer-info":
            ws = WorkspaceStore()
            mid, mname = ws.machine_identity()
            found = background.running()
            print(json.dumps({
                "machine_id": mid,
                "machine_name": mname,
                "port": (found or {}).get("port") or 8765,
                "token": the_token(),
            }, indent=2, ensure_ascii=False))
        elif args.command == "peer-add":
            peers = PeerStore()
            try:
                node = peers.add_or_update(
                    args.name, args.url, args.token,
                    peer_id=args.peer_id, tunnel_port=args.tunnel_port,
                )
            except ValueError as error:
                raise build.teamlib.TeamError(str(error)) from error
            probe = peers.probe(node["id"])
            status_word = "online (%dms)" % probe["rtt_ms"] if probe["ok"] else "offline (%s)" % (probe["error"] or "unreachable")
            print("Registered peer %s (%s) at %s: %s" % (node["name"], node["id"], node["url"], status_word))
        elif args.command == "node-name":
            ws = WorkspaceStore()
            try:
                updated = ws.set_machine_name(args.name)
            except ValueError as error:
                raise build.teamlib.TeamError(str(error)) from error
            print("Machine display name set to %s (%s)." % (updated["name"], updated["id"]))
        elif args.command == "cli-start":
            root = build.teamlib.main_folder(build.teamlib.project_root(args.folder) or args.folder).resolve()
            team_plugin.check_release(root)
            if not build.teamlib.tracked_installation(root):
                installed.remember(root)
            projects.add(root)
            found = background.running()
            replaced = background.give_way(found)
            wanted_port = args.port or (found or {}).get("port") or 8765
            wanted_reach = args.reach or (found or {}).get("reach") or DEFAULT_REACH
            if not found or replaced:
                background.start(wanted_port, wanted_reach, ask_github=not args.no_github,
                                 public_origin=(found or {}).get("public_origin"), allow_lan_writes=bool((found or {}).get("allow_lan_writes")))
            interactive = bool(sys.stdin.isatty() and sys.stdout.isatty())
            if args.headless:
                eff_driver = "headless"
            elif args.driver == "auto":
                eff_driver = "tui" if (interactive and not args.detach) else "headless"
            else:
                eff_driver = "headless" if args.driver == "sdk" else args.driver
            split_backend = None
            coord_pane_id = None
            tmux_socket = None
            tui_relay_port = None
            if eff_driver == "tui":
                split_backend = None if args.no_split else terminal_ui.detect_split_backend(args.split or "auto")
                splitter = terminal_ui.make_splitter(split_backend) if split_backend else None
                coord_pane_id = splitter.current_pane_id() if splitter is not None else None
                if split_backend == "tmux":
                    raw_tmux = str(os.environ.get("TMUX") or "").strip()
                    tmux_socket = raw_tmux.split(",", 1)[0].strip() if raw_tmux and "," in raw_tmux else None
                elif not args.detach and split_backend in ("iterm", "ghostty"):
                    tui_relay_port = terminal_ui.start_tui_relay(parent_pid=os.getpid())
            body = {
                "action": "start",
                "root": str(root),
                "driver": eff_driver,
                "max_active_sessions": args.max_sessions,
                "max_per_role": args.max_per_role,
                "switch_host": bool(args.switch_host),
                "prompt": args.prompt or "",
            }
            if eff_driver == "tui":
                body.update({
                    "split_backend": split_backend,
                    "coord_pane_id": coord_pane_id,
                    "tmux_socket": tmux_socket,
                    "client_path": os.environ.get("PATH") or "",
                    "anthropic_base_url": os.environ.get("ANTHROPIC_BASE_URL") or "",
                    "tui_relay_port": tui_relay_port,
                })
            payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
            req = urllib.request.Request(
                "http://127.0.0.1:%d/api/internal/cli-host" % wanted_port,
                data=payload,
                headers={"Content-Type": "application/json", "X-Team-Bridge": bridge_secret()},
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:
                    res = json.loads(resp.read().decode("utf-8") or "{}")
            except urllib.error.HTTPError as err:
                raw = err.read().decode("utf-8", "replace").strip()
                try:
                    msg = json.loads(raw).get("error") or raw
                except ValueError:
                    msg = raw or str(err)
                raise build.teamlib.TeamError(msg) from err
            except (urllib.error.URLError, OSError) as error:
                raise build.teamlib.TeamError("could not reach background status.server: %s" % error) from error
            coord = res.get("coordinator") or {}
            sid = coord.get("session_id") or "?"
            print("CLI host mode active for %s (mode: %s%s)." % (
                root, eff_driver, (", split: " + split_backend) if split_backend else "",
            ))
            print("  Coordinator session: %s" % sid)
            print("  Worktree:            %s" % (coord.get("worktree") or "?"))
            print("  Open it again:       team-status resume %s --project %s" % (coord.get("slot") or "coordinator", shlex.quote(str(root))))
            print("  Dashboard:           http://127.0.0.1:%d/?k=%s" % (wanted_port, the_token()), flush=True)
            if eff_driver == "tui" and not args.detach and not args.headless:
                return terminal_ui.exec_claude_tui({
                    "root": str(root),
                    "slot": coord.get("slot") or "coordinator",
                    "session_id": sid,
                    "role": coord.get("role") or "coordinator",
                    "task": coord.get("task") or "records",
                    "title": coord.get("title") or "coordinator · records",
                    "worktree": coord.get("worktree") or str(root),
                    "prompt": res.get("launch_prompt") if "launch_prompt" in res else (args.prompt or ""),
                    "permission_mode": res.get("permission_mode"),
                    "client_path": os.environ.get("PATH") or "",
                    "split_backend": split_backend,
                    "anthropic_base_url": os.environ.get("ANTHROPIC_BASE_URL") or "",
                })
        elif args.command == "resume":
            root = build.teamlib.main_folder(build.teamlib.project_root(args.project) or args.project).resolve()
            team_plugin.check_release(root)
            slot = team_plugin.slot_to_resume(root, args.slot)
            return terminal_ui.exec_claude_tui({
                "root": str(root), "slot": slot["slot"], "session_id": slot["session_id"], "role": slot["role"], "task": slot["task"],
                "title": slot.get("title") or "%s · %s" % (slot["slot"], slot["task"]), "worktree": slot["worktree"],
                "client_path": os.environ.get("PATH") or "", "anthropic_base_url": os.environ.get("ANTHROPIC_BASE_URL") or "",
            })
        elif args.command == "cli-stop":
            root = build.teamlib.main_folder(build.teamlib.project_root(args.folder) or args.folder).resolve()
            found = background.running()
            if found and found.get("port"):
                payload = json.dumps({"action": "stop", "root": str(root)}, ensure_ascii=False).encode("utf-8")
                req = urllib.request.Request(
                    "http://127.0.0.1:%d/api/internal/cli-host" % int(found["port"]),
                    data=payload,
                    headers={"Content-Type": "application/json", "X-Team-Bridge": bridge_secret()},
                    method="POST",
                )
                try:
                    with urllib.request.urlopen(req, timeout=15):
                        pass
                except (urllib.error.URLError, OSError):
                    BusStore().release_cli_host(root)
            else:
                BusStore().release_cli_host(root)
            print("CLI host mode released for %s (host mode is now desktop)." % root)
        elif args.command == "serve":
            token = None if args.no_token else the_token()
            server = serve(args.port, token, ask_github=not args.no_github, reach=args.reach,
                           public_origin=args.public_origin, allow_lan_writes=args.allow_lan_writes)
            print(as_start(args.reach, server.server_address[1], token, len(projects.folders()),
                           public_origin=args.public_origin), flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                print()
    except build.teamlib.TeamError as error:
        sys.stderr.write("%s\n" % error)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
