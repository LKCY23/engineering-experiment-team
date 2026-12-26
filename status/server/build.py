"""The status record of one project: its work state and what its sessions do, joined (docs/status.md, Sections 5 and 6).

Everything here reads. The records stay the truth: the board, the task folders, the role markers and the worker
records are read with the team's own library, GitHub is asked through `gh`, and the live state comes from the lines
the status recorder wrote. Nothing reads this record to decide anything.
"""
from __future__ import annotations

import calendar
import contextlib
import json
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import authorlib  # noqa: E402
import installed  # noqa: E402
import teamlib  # noqa: E402

from . import events as live  # noqa: E402
from . import native_sessions  # noqa: E402

VERSION = 1                       # the form of the record; the page refuses a form it does not know
FOLDER = "team-status"
ENDED_SHOWN_FOR = 24 * 3600       # an ended session is shown for a day
HAPPENINGS = 60                   # lines of the activity list
STEP = {"proposed": 0, "approved": 1, "in progress": 2, "changes requested": 2, "blocked": 2,
        "handed over": 3, "in review": 3, "passed": 3, "merged": 4, "closed": 4, "dropped": 4}
NO_GITHUB = {"code": "github", "text": "GitHub did not answer; pull requests and checks are missing"}
# An open pull request may wait for the author, so every one is asked for, with its checks and its text. Of the others
# only the number and the link are shown, for the tasks of the board.
PR_OPEN = ("open", "number,title,headRefName,headRefOid,state,statusCheckRollup,updatedAt,url,body,files")
PR_ALL = ("all", "number,title,headRefName,state,updatedAt,url")
PR_LIMIT = "10000"                # `gh` needs a number: it stops at the last pull request, page by page
_STAGE_HEADING = re.compile(r"^#{2,4}\s*Stage\s+(\d+)\s*[:.·—-]?\s*(.*?)\s*$", re.M)


def status_folder(root):
    return teamlib.common_dir(root) / FOLDER


def iso(seconds):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(seconds)) if seconds else None


def newest(root, refs, path):
    """The text of a file as the ref that changed it last has it, and that ref."""
    best = (None, None, -1)
    for ref in refs:
        if not teamlib.git_ok(root, "rev-parse", "--verify", "--quiet", ref + "^{commit}"):
            continue
        stamp = int(teamlib.git(root, "log", "-1", "--format=%ct", ref, "--", path, check=False) or 0)
        text = teamlib.show(root, ref, path)
        if text is None:
            continue
        if stamp > best[2] or (
            stamp == best[2]
            and best[1] is not None
            and teamlib.git_ok(root, "merge-base", "--is-ancestor", best[1], ref)
            and not teamlib.git_ok(root, "merge-base", "--is-ancestor", ref, best[1])
        ):
            best = (text, ref, stamp)
    return best[0], best[1]


class PullMap(dict):
    """Dict keyed by branch name, also retaining all fetched PRs keyed by PR number."""

    def __init__(self, *args, by_number=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.by_number = dict(by_number or {})


def pull_requests(root, run=subprocess.run):
    """Every pull request of the project as GitHub has it, by branch; None where GitHub did not answer."""
    by_number = {}
    for state, fields in (PR_ALL, PR_OPEN):  # the open ones last: they are the fuller answer
        try:
            done = run(["gh", "pr", "list", "--state", state, "--limit", PR_LIMIT, "--json", fields],
                       cwd=str(root), capture_output=True, text=True, timeout=60)
            found = json.loads(done.stdout) if done.returncode == 0 else None
        except (OSError, ValueError, subprocess.SubprocessError):
            found = None
        if not isinstance(found, list):
            return None
        by_number.update({pull.get("number") or 0: pull for pull in found})
    waiting = {number: pull for number, pull in by_number.items() if pull.get("state") == "OPEN"}
    base = None
    with contextlib.suppress(teamlib.TeamError):
        base = authorlib.bring(root, teamlib.ProjectMap.load(root), {number: pull.get("headRefOid") for number, pull in waiting.items()}) if waiting else None
    for pull in waiting.values():
        pull["base"] = base  # the default branch as GitHub has it, which this computer's own copy may be behind
    by_branch = PullMap(by_number=by_number)
    for _, pull in sorted(by_number.items()):
        by_branch[pull.get("headRefName")] = pull  # the newest pull request of a branch
    return by_branch


def checks_of(pull):
    states = [(check.get("conclusion") or check.get("state") or check.get("status") or "").upper()
              for check in pull.get("statusCheckRollup") or []]
    if not states:
        return None
    if any(state in ("FAILURE", "ERROR", "CANCELLED", "TIMED_OUT", "ACTION_REQUIRED") for state in states):
        return "failing"
    if any(state not in ("SUCCESS", "NEUTRAL", "SKIPPED") for state in states):
        return "running"
    return "passing"


def stamp_of(text):
    try:
        return calendar.timegm(time.strptime(text, "%Y-%m-%dT%H:%M:%SZ"))
    except (TypeError, ValueError):
        return None


def tasks_of(root, pmap, board, pulls):
    found = []
    for task_id, row in teamlib.board_tasks(board or "").items():
        title = re.sub(r"^\W+", "", row.get("Task", "").replace(task_id, "", 1)).strip()
        branch = row.get("Branch", "").strip("` —-") or None
        state = row.get("State", "").strip().lower()
        holder, round_number = None, None
        if branch and STEP.get(state, 0) in (2, 3):
            # The folder is what counts; the board repeats it. A session's own branch is ahead of the remote's.
            for ref in (branch, pmap.remote + "/" + branch):
                folder = teamlib.Task.at(root, pmap, task_id, ref)
                if folder.exists():
                    shown = folder.state()
                    if state != "blocked":  # blocked is the Coordinator's word on the board, which no folder shows
                        state = {"handed over": state if state == "in review" else "handed over"}.get(shown, shown)
                    holder = "reviewer" if folder.holder() == "reviewer" else ("owner" if folder.holder() else None)
                    round_number = max(folder.last_round(), 1)
                    break
        pull = (pulls or {}).get(branch) if branch else None
        number = pull.get("number") if pull else (int(re.search(r"\d+", row.get("Pull request", "")).group())
                                                  if re.search(r"\d+", row.get("Pull request", "")) else None)
        pushed = stamp_of(pull.get("updatedAt")) if pull else None
        if pushed is None and branch and STEP.get(state, 0) in (2, 3):
            stamp = teamlib.git(root, "log", "-1", "--format=%ct", branch, check=False)
            pushed = int(stamp) if stamp.isdigit() else None
        found.append({
            "id": task_id, "stage": int(row.get("Stage") or teamlib.task_stage(task_id) or 0), "title": title,
            "kind": row.get("Kind", ""), "owner": row.get("Owner", ""), "state": state, "step": STEP.get(state, 0),
            "holder": holder, "round": round_number, "branch": branch, "pr": number,
            "pr_url": pull.get("url") if pull else None, "checks": checks_of(pull) if pull and STEP.get(state, 0) < 4 else None,
            "pushed_at": iso(pushed), "blocked": state == "blocked", "dropped": state == "dropped",
        })
    return found


def stages_of(plan, tasks):
    """The stages of the plan, with whether each is closed, open or still ahead, read off the board."""
    titles = {int(number): title for number, title in _STAGE_HEADING.findall(plan or "")}
    numbers = sorted(set(titles) | {task["stage"] for task in tasks if task["stage"]})
    found = []
    for number in numbers:
        own = [task for task in tasks if task["stage"] == number]
        state = "ahead" if not own else "closed" if all(task["step"] == 4 for task in own) else "open"
        found.append({"n": number, "title": titles.get(number, ""), "state": state})
    return found


def names_of_checks(pmap):
    """The checks that a delivery waits for, as an argument of `check_triad`; none where no map was read."""
    return [pmap.delivery_checks] if pmap is not None else []


def base_of(pmap, pull):
    """What a pull request is judged against. None where GitHub was asked and the tip of the default branch did not come."""
    return pull["base"] if "base" in pull else pmap.default_ref()


def files_of(root, pmap, pull):
    """The files that a pull request changes, by both names of a renamed one, and whether that is all of them. Where its commits are
    not on this computer, only GitHub's list is known: it names a renamed file by its new name alone, and at most 100 files."""
    changed = authorlib.changed_files(root, base_of(pmap, pull), pull.get("headRefOid"))
    if changed is None:
        return [item.get("path", "") for item in pull.get("files") or []], False
    return [path for path, _, _ in changed], True


# Why a pull request waits for the author, by what `authorlib.only_the_author_merges` finds in it. The delivery judges by the same.
HELD = {"sealed": "Sealed path", "delegations": "The delegations file", "lesson": "A standing lesson", "note": "The acceptance of a stage note"}
NOT_READ = "Not read: its commits are not on this computer"


def why_it_waits(root, pmap, pull, names, whole):
    """Why nobody but the author may merge an open pull request that changes no reserved path, or None. One that could not be read
    waits as well: what it changes is not known."""
    head = pull.get("headRefOid")
    held = authorlib.only_the_author_merges(root, pmap, pull.get("headRefName") or "", names, lambda name: teamlib.show(root, base_of(pmap, pull) or pmap.default_ref(), name),
                                            lambda name: teamlib.show(root, head, name) if whole else None)
    found = {what for what, _ in held}
    return next((words for what, words in HELD.items() if what in found and (whole or what in ("sealed", "note"))), None if whole else NOT_READ)


def waiting_pulls(pulls, root, pmap):
    """The pull requests that wait for the author: the open ones that change a reserved path, by the map of the default branch, or
    that nobody else may merge for another reason."""
    if pmap is None:
        return []
    tip = next((pull["base"] for pull in (pulls or {}).values() if pull.get("base")), None)
    try:
        reserved_map = teamlib.ProjectMap.at(root, tip or pmap.default_ref())
    except teamlib.TeamError:
        reserved_map = pmap
    found = []
    for pull in (pulls or {}).values():
        if pull.get("state") != "OPEN":
            continue
        names, whole = files_of(root, reserved_map, pull)
        classes = sorted({cls for name in names for cls in reserved_map.reserved_classes(name)})
        why = "Reserved path" if classes else why_it_waits(root, reserved_map, pull, names, whole)
        if not why:
            continue
        occasion = re.search(r"^Occasion:\s*(.+)$", pull.get("body") or "", re.M)
        approves = bool(occasion and re.search(r"task list|close of the stage", occasion.group(1)))
        task = teamlib.task_of_branch(pull.get("headRefName") or "")
        entry = {"id": "pr-%s" % pull.get("number"), "kind": "approve" if approves else "merge",
                 "title": pull.get("title") or "", "where": (occasion.group(1).strip() if occasion else why),
                 "occasion": occasion.group(1).strip() if occasion else None, "asks": None, "session": None,
                 "at": pull.get("updatedAt"), "pr": pull.get("number"), "url": pull.get("url"), "task": task, "role": None}
        if pull.get("headRefOid"):
            entry["head_oid"] = pull["headRefOid"]
        if classes:
            entry["reserved"] = classes
        if not whole:
            entry["not_read"] = True
        if pull.get("statusCheckRollup") is not None:
            entry["pr_checks"] = authorlib.check_triad(pull.get("statusCheckRollup") or [], reserved_map.delivery_checks)
        found.append(entry)
    return found


def since_when(text, now):
    """The time that a row of the list gives, such as "1 Dec 05:53" or "2026-12-01"; None where it cannot be read."""
    for form in ("%d %b %Y %H:%M", "%d %b %Y", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%d %b %H:%M", "%d %b"):
        try:
            # Without a year the form needs one: the present year, or the last where the day would lie ahead.
            year = time.localtime(now).tm_year
            full = text.strip() if "%Y" in form else "%s %d" % (text.strip(), year)
            found = time.mktime(time.strptime(full, form if "%Y" in form else form + " %Y"))
        except ValueError:
            continue
        if found > now and "%Y" not in form:
            found = time.mktime(time.strptime("%s %d" % (text.strip(), year - 1), form + " %Y"))
        return iso(found)
    return None


def _pulls_by_number(pulls):
    if pulls is None:
        return {}
    if isinstance(pulls, PullMap) and pulls.by_number:
        return pulls.by_number
    return {p.get("number"): p for p in pulls.values() if isinstance(p, dict) and p.get("number")}


def _board_row_times(root, board_ref, board_path, now):
    """Exact commit timestamps for `| A-<n> |` rows on `board_ref` when `Since` is date-only."""
    if root is None or not board_ref or not board_path:
        return {}
    done = subprocess.run(
        ["git", "-C", str(root), "blame", "--line-porcelain", str(board_ref), "--", str(board_path)],
        capture_output=True, text=True,
    )
    if done.returncode != 0:
        return {}
    times = {}
    cur_ts = None
    for line in done.stdout.splitlines():
        if line.startswith("committer-time "):
            try:
                cur_ts = int(line.split()[1])
            except (IndexError, ValueError):
                cur_ts = None
        elif line.startswith("\t") and cur_ts is not None:
            cells = [c.strip() for c in line[1:].strip().strip("|").split("|")]
            if cells and cells[0]:
                times[cells[0]] = iso(min(cur_ts, now))
            cur_ts = None
    return times


def listed(board, waiting, now, root=None, pmap=None, pulls=None, board_ref=None):
    """The rows of the board's list for the author that no pull request of `waiting` already shows."""
    shown = {item["pr"] for item in waiting}
    by_number = _pulls_by_number(pulls)
    row_times = _board_row_times(root, board_ref, pmap.path("board"), now) if (root is not None and pmap is not None and board_ref) else {}
    delegations = {}
    reserved_map = None
    if root is not None and pmap is not None:
        text, _ = newest(root, ("records", pmap.remote + "/records", pmap.default_ref(), pmap.default_branch), pmap.path("delegations"))
        if text:
            delegations = teamlib.delegations(text)
        try:
            reserved_map = teamlib.ProjectMap.at(root, pmap.default_ref())
        except teamlib.TeamError:
            reserved_map = pmap
    found = []
    for row in teamlib.author_list(board) or []:
        joined = " ".join(row.values())
        pull = re.search(r"\b(?:PR|pull request)\s*#?(\d+)", joined, re.I)
        if pull and int(pull.group(1)) in shown:
            continue
        task = teamlib.TASK_ID.search(row.get("Blocks", ""))
        item_no = (row.get("No.") or "").strip() or None
        blocks = (row.get("Blocks") or "").strip() or None
        since_raw = (row.get("Since") or "").strip()
        if ":" in since_raw:
            at_val = since_when(since_raw, now)
        else:
            at_val = (row_times.get(item_no) if item_no else None) or since_when(since_raw, now)
        entry = {"id": "list-%s" % row.get("No."), "kind": "decide", "title": row.get("What") or "",
                 "where": row.get("Settle it with") or "", "occasion": None, "asks": None, "session": None,
                 "at": at_val,
                 "pr": None, "url": None, "task": task.group(0) if task else None, "role": None}
        if item_no:
            entry["item_no"] = item_no
        if blocks:
            entry["blocks"] = blocks
        if pull:
            pr_num = int(pull.group(1))
            pr_obj = by_number.get(pr_num)
            if pr_obj and pr_obj.get("state") == "OPEN":
                entry["kind"] = "merge"
                entry["pr"] = pr_num
                entry["url"] = pr_obj.get("url")
                if pr_obj.get("headRefOid"):
                    entry["head_oid"] = pr_obj["headRefOid"]
                if reserved_map is not None:
                    names, whole = files_of(root, reserved_map, pr_obj)
                    classes = sorted({cls for name in names for cls in reserved_map.reserved_classes(name)})
                    if classes:
                        entry["reserved"] = classes
                    if not whole:
                        entry["not_read"] = True
                if pr_obj.get("statusCheckRollup") is not None:
                    entry["pr_checks"] = authorlib.check_triad(pr_obj.get("statusCheckRollup") or [], *names_of_checks(reserved_map))
            else:
                entry["ref_pr"] = pr_num
                if pr_obj:
                    if pr_obj.get("state"):
                        entry["ref_pr_state"] = str(pr_obj["state"]).lower()
                    if pr_obj.get("url"):
                        entry["url"] = pr_obj["url"]
        match_g = re.search(r"\b(G-\d+)\b", joined, re.I)
        if match_g:
            gid = match_g.group(1).upper()
            info = delegations.get(gid)
            if info and (info.get("fields", {}).get("Status", "")).startswith("proposed"):
                fields = info["fields"]
                entry["kind"] = "approve"
                entry["delegation"] = {
                    "id": gid,
                    "role": fields.get("Who decides") or fields.get("Role") or "Coordinator",
                    "bounds": fields.get("Bounds") or info.get("title") or "",
                    "status": "proposed",
                }
        found.append(entry)
    return found


def mode_of(root):
    """Whether the team is in autopilot, since when, and until when."""
    mode = authorlib.mode(root)
    data = mode.data
    raw = authorlib.raw_mode(root)
    out = {"autopilot": mode.autopilot, "since": iso(data["since"]) if data.get("since") else None,
           "end": iso(data["end"]) if data.get("end") else None, "stage": data.get("last_stage")}
    if mode.allowed_reserved:
        out["allowed_reserved"] = mode.allowed_reserved
    limit, limit_since = teamlib.worker_limit(root)
    if limit_since is not None:
        out["worker_limit"] = limit
    if isinstance(raw.get("last_report"), dict):
        out["last_report"] = raw["last_report"]
    return out


def markers_of(root):
    """The role markers of the project: which session is which role, on which task."""
    found = []
    folder = teamlib.marker_dir(root)
    for path in folder.glob("*.json") if folder.is_dir() else []:
        if path.name == "last.json":
            continue
        try:
            marker = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(marker, dict) and marker.get("session") and marker.get("role") in teamlib.ROLES:
            found.append(marker)
    return found


def writing_workers(root):
    """The worker records of the project that have a worktree of their own and have not ended, by session."""
    by_session = {}
    folder = teamlib.worker_dir(root)
    for path in folder.glob("*.json") if folder.is_dir() else []:
        try:
            worker = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(worker, dict) and worker.get("worktree") and not worker.get("ended"):
            by_session.setdefault(worker.get("session"), []).append({"id": worker.get("agent"), "branch": worker.get("branch"), "writes": True})
    return by_session


def roles_of(root, sessions, now, broker=None, runtime=None, tasks=None):
    """Live sessions of each role, plus the newest session per role when none are concurrently active.

    A session without a role marker is not the team's and is left out. Parallel live sessions
    (working, waiting, queued, pending approval, or newest non-ended session on an open task)
    are all kept so multi-worker/reviewer worktrees remain individually addressable.
    """
    writing = writing_workers(root)
    titles = native_sessions.session_titles(root)
    bus_store = getattr(runtime, "bus", None)
    if bus_store is None:
        try:
            if teamlib.bus_folder(root).is_dir():
                from .bus_store import BusStore
                bus_store = BusStore()
        except Exception:  # noqa: BLE001
            bus_store = None
    open_task_ids = {t["id"] for t in (tasks or []) if t.get("step", 4) < 4 and not t.get("dropped")}
    by_role = {}
    for marker in markers_of(root):
        session = sessions.get(marker["session"])
        if session is None:
            continue  # no sign of it since the tool was turned on
        if session["state"] == "ended" and now - session["seen"] > ENDED_SHOWN_FOR:
            continue
        rank = (session["state"] != "ended", session["seen"])
        by_role.setdefault(marker["role"], []).append((rank, marker, session))
    found = []
    for role in teamlib.ROLES:
        candidates = by_role.get(role)
        if not candidates:
            continue
        candidates.sort(key=lambda entry: entry[0], reverse=True)
        selected = [candidates[0]]
        seen_ids = {candidates[0][2]["id"]}
        seen_open_tasks = {(role, candidates[0][1].get("task"))}
        for rank, marker, session in candidates[1:]:
            sid = session["id"]
            if sid in seen_ids or session["state"] == "ended":
                continue
            has_pending = broker is not None and bool(broker.pending_for_session(root, sid))
            has_queue = (
                (runtime is not None and runtime.queued_count(root, sid) > 0)
                or (bus_store is not None and bus_store.queued_count_for_session(root, sid) > 0)
            )
            task_name = marker.get("task") if marker.get("task") != "records" else None
            is_live_open_task = bool(
                task_name and task_name in open_task_ids and (now - session["seen"]) <= ENDED_SHOWN_FOR
                and (role, task_name) not in seen_open_tasks
            )
            if session["state"] in ("working", "waiting") or has_pending or has_queue or is_live_open_task:
                selected.append((rank, marker, session))
                seen_ids.add(sid)
                if task_name:
                    seen_open_tasks.add((role, task_name))
        for _, marker, session in selected:
            task = marker.get("task") if marker.get("task") != "records" else None
            workers = writing.get(session["id"], [])
            reading = [worker for worker in session["workers"].values() if worker["id"] not in {own["id"] for own in workers}]
            item = {
                "role": role, "task": task, "session_id": session["id"],
                "session": session["title"] or "%s · %s" % (role.capitalize(), task or "records"),
                "state": session["state"], "since": iso(session["since"]), "seen": iso(session["seen"]),
                "waiting_for": session["waiting_for"], "asks": session["asks"], "last": live.last_message(status_folder(root), session["id"]) or session["text"],
                "said_at": iso(session["said_at"]),
                "workers": workers + [{"id": worker["id"], "branch": None, "writes": False} for worker in reading],
            }
            custom_title = titles.get(session["id"])
            if custom_title:
                item["title"] = custom_title
            tpath = native_sessions.resolve_transcript_path(root, session["id"])
            last_sdk = runtime.last_sdk_write_ms(root, session["id"]) if runtime is not None else 0.0
            if tpath is not None and native_sessions.is_busy_externally(tpath, last_sdk_write_ms=last_sdk, now_ms=now * 1000.0):
                item["busy_externally"] = True
            q_count = runtime.queued_count(root, session["id"]) if runtime is not None else 0
            if bus_store is not None:
                q_count += bus_store.queued_count_for_session(root, session["id"])
            if q_count:
                item["queued_count"] = q_count
            if broker is not None:
                pending = broker.pending_for_session(root, session["id"])
                if pending:
                    item["pending_approval_id"] = pending[0]["id"]
                    item["state"] = "waiting"
                    item["asks"] = pending[0]["asks"]
            found.append(item)
    return found


def project_record(root, now=None, pulls=None, ask_github=True, broker=None, runtime=None):
    """The record of one project, made from its main folder. `pulls` may be given by a caller that keeps them."""
    root = Path(root)
    now = now or time.time()
    problems = []
    pmap = teamlib.ProjectMap.load(root)
    if pulls is None and ask_github:
        pulls = pull_requests(root)
        if pulls is None:
            problems.append(NO_GITHUB)
    board, board_ref = newest(root, ("records", pmap.remote + "/records", pmap.default_ref(), pmap.default_branch), pmap.path("board"))
    if board is None:
        board = (root / pmap.path("board")).read_text(encoding="utf-8") if (root / pmap.path("board")).is_file() else ""
    plan, _ = newest(root, (pmap.default_ref(), pmap.default_branch), pmap.path("plan"))
    tasks = tasks_of(root, pmap, board, pulls)
    stages = stages_of(plan, tasks)
    open_stages = [stage["n"] for stage in stages if stage["state"] == "open"]
    closed = [stage["n"] for stage in stages if stage["state"] == "closed"]

    folder = status_folder(root)
    lines = live.read_events(folder) if folder.is_dir() else []
    sessions = live.sessions(lines, now)
    roles = roles_of(root, sessions, now, broker=broker, runtime=runtime, tasks=tasks)
    by_session = {role["session_id"]: role for role in roles}
    approvals = broker.pending_for_project(root) if broker is not None else []
    approval_by_session = {item["session_id"]: item for item in approvals}

    waiting = waiting_pulls(pulls, root=root, pmap=pmap)
    covered_approvals = set()
    for role in roles:
        if role["state"] == "waiting":
            appr = approval_by_session.get(role["session_id"])
            if appr:
                covered_approvals.add(appr["id"])
            asked = role["waiting_for"] or (appr["title"] if appr else "Your answer")
            entry = {"id": appr["id"] if appr else ("session-" + role["session_id"]), "kind": "answer",
                     "title": appr["title"] if appr else ("The %s asks for %s" % (role["role"], asked[0].lower() + asked[1:])),
                     "where": "Session “%s”" % role["session"], "occasion": None,
                     "asks": appr["asks"] if appr else role["asks"], "session": role["session"],
                     "session_id": role["session_id"],
                     "at": appr["created_at"] if appr else role["since"], "pr": None, "url": None,
                     "task": role["task"], "role": role["role"]}
            if appr:
                entry["approval_id"] = appr["id"]
            waiting.append(entry)
    for appr in approvals:
        if appr["id"] in covered_approvals:
            continue
        waiting.append({
            "id": appr["id"], "approval_id": appr["id"], "kind": "answer",
            "title": appr["title"], "where": "Session “%s”" % (appr.get("role") or appr["session_id"]),
            "occasion": None, "asks": appr["asks"], "session": appr["session_id"],
            "session_id": appr["session_id"],
            "at": appr["created_at"], "pr": None, "url": None,
            "task": appr.get("task"), "role": appr.get("role"),
        })
    waiting += listed(board, waiting, now, root=root, pmap=pmap, pulls=pulls, board_ref=board_ref)
    bus_store = getattr(runtime, "bus", None)
    if bus_store is None:
        try:
            if teamlib.bus_folder(root).is_dir():
                from .bus_store import BusStore
                bus_store = BusStore()
        except Exception:  # noqa: BLE001
            bus_store = None
    if bus_store is not None:
        waiting += bus_store.waiting_alerts(root)
    waiting += [{"id": "uncertified-" + entry["commit"][:12], "kind": "decide", "title": "%s is uncertified: %s" % (task, entry["problem"]),
                 "where": authorlib.to_accept(task, entry), "occasion": None, "asks": None, "session": None, "at": iso(entry.get("t")),
                 "pr": None, "ref_pr": entry["pr"] or None, "ref_pr_state": "merged", "url": None, "task": task, "role": None}
                for task, entry in sorted(authorlib.uncertified(root).items())]
    if authorlib.landed(root).get("unknown"):
        waiting.append({"id": "uncertified-unknown", "kind": "decide", "title": authorlib.UNKNOWN, "where": "the Coordinator's session",
                        "occasion": None, "asks": None, "session": None, "at": iso(now), "pr": None, "ref_pr": None, "ref_pr_state": None,
                        "url": None, "task": None, "role": "coordinator"})
    waiting.sort(key=lambda item: item["at"] or "", reverse=True)

    happenings = []
    for item in live.happenings(lines):
        role = by_session.get(item["session"])
        if role:
            happenings.append({"at": iso(item["at"]), "role": role["role"], "task": role["task"], "kind": item["kind"], "text": item["text"],
                               "code": item["code"], "detail": item["detail"]})
        if len(happenings) >= HAPPENINGS:
            break

    result = {
        "v": VERSION, "label": pmap.data.get("project_label") or root.name, "folder_name": root.name,
        "root": str(root), "team": installed.release_of(root),
        "made_at": iso(now), "turned_on": folder.is_dir(), "mode": mode_of(root), "board_from": board_ref,
        "stage": (open_stages[0] if open_stages else (closed[-1] if closed else (stages[0]["n"] if stages else 0))),
        "stages": stages, "waiting": waiting, "roles": roles, "tasks": tasks, "events": happenings,
        "github": {"ok": pulls is not None, "asked": ask_github}, "problems": problems,
    }
    if approvals:
        result["approvals"] = approvals
    return result
