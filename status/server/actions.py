"""GitHub PR, delegation, mode and worker-limit action wrappers for `status.server` (docs/status.md, Section 5.2)."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import authorlib  # noqa: E402
import teamlib  # noqa: E402


def get_pr_detail(root, number, max_bytes=131072, run=subprocess.run):
    """Inspect PR metadata, files, reserved classes, check triad and bounded unified diff."""
    detail = authorlib.inspect_pr(root, number, run=run)
    diff = authorlib.diff_pr(root, number, max_bytes=max_bytes, run=run)
    detail["diff"] = diff["diff"]
    detail["diff_truncated"] = diff["truncated"]
    return detail


def merge_pr(root, number, expected_oid, confirm_reserved=False, status=None, session="", run=subprocess.run):
    res = authorlib.merge_pr(
        root, number, expected_oid, confirm_reserved=confirm_reserved,
        actor="dashboard", session=session, run=run,
    )
    if status is not None:
        status.invalidate(root)
    return res


def comment_pr(root, number, body="", close=False, status=None, session="", run=subprocess.run):
    res = authorlib.comment_pr(
        root, number, body=body, close=close, actor="dashboard", session=session, run=run,
    )
    if status is not None:
        status.invalidate(root)
    return res


def approve_delegation(root, gid, status=None, session="", run=subprocess.run):
    res = authorlib.approve_delegation_item(root, gid, actor="dashboard", session=session, run=run)
    if status is not None:
        status.invalidate(root)
    return res


def set_mode(root, target_mode, end_words="", allowed_reserved=None, status=None, session="", run=subprocess.run):
    res = authorlib.switch_mode(
        root, target_mode, end_words=end_words, allowed_reserved=allowed_reserved,
        actor="dashboard", session=session, run=run,
    )
    if status is not None:
        status.invalidate(root)
    return res


def set_worker_limit(root, limit, status=None, session=""):
    res = authorlib.change_worker_limit(root, limit, actor="dashboard", session=session)
    if status is not None:
        status.invalidate(root)
    return res


def execute_slash_command(root, line, session="", status=None, run=subprocess.run):
    """Execute a `/team-*` slash line typed in the dashboard composer directly via `authorlib` (bypassing the model)."""
    parts = line.strip().split()
    if not parts or not teamlib.bare(parts[0]).startswith("/team-"):
        raise ValueError("not a /team-* slash command")
    cmd = teamlib.bare(parts[0])[1:]
    rest = " ".join(parts[1:]).strip()

    if cmd == "team-mode":
        if not rest:
            return {"command": line, "text": "The mode: %s." % authorlib.mode(root).line()}
        first, _, tail = rest.partition(" ")
        if first == "allow-reserved":
            classes = [p.strip(",") for p in tail.split() if p.strip(",")]
            updated = authorlib.allow_reserved(root, classes)
            authorlib.typed(root, session, line, "allowed_reserved=" + ",".join(updated), via="dashboard")
            if status is not None:
                status.invalidate(root)
            return {"command": line, "text": "Standing manual allow-reserved: %s." % ", ".join(updated)}
        if first == "clear-reserved":
            classes = [p.strip(",") for p in tail.split() if p.strip(",")]
            updated = authorlib.clear_reserved(root, classes or None)
            authorlib.typed(root, session, line, "allowed_reserved=" + ",".join(updated), via="dashboard")
            if status is not None:
                status.invalidate(root)
            return {"command": line, "text": "Standing manual allow-reserved: %s." % (", ".join(updated) or "none")}
        if first == "release":
            try:
                lines = authorlib.release_slots(root, tail)
            except teamlib.TeamError as error:
                raise ValueError(str(error)) from error
            authorlib.typed(root, session, line, lines[0][:300], via="dashboard")
            if status is not None:
                status.invalidate(root)
            return {"command": line, "text": " ".join(lines)}
        if first in ("manual", "autopilot"):
            res = set_mode(root, first, end_words=tail, status=status, session=session, run=run)
            return {"command": line, "result": res, "text": "The mode is now %s." % authorlib.mode(root).line()}
        raise ValueError("unknown /team-mode arguments: %s" % rest)

    if cmd == "team-worker-parallel":
        if not rest:
            limit, _ = teamlib.worker_limit(root)
            return {"command": line, "text": "The writing-worker limit is %d." % limit}
        if not rest.isdigit():
            raise ValueError("/team-worker-parallel takes one whole number")
        res = set_worker_limit(root, int(rest), status=status, session=session)
        return {"command": line, "result": res, "text": "Set writing-worker limit to %d." % res["limit"]}

    if cmd == "team-approve":
        match_g = re.fullmatch(r"G-(\d+)", rest, re.I)
        if match_g:
            res = approve_delegation(root, "G-" + match_g.group(1), status=status, session=session, run=run)
            return {"command": line, "result": res, "text": "Approved %s (%s)." % (res["gid"], res["title"])}
        import delivery
        match_pr, entry = re.fullmatch(r"(?:PR\s*#?|#)(\d+)", rest, re.I), None
        if match_pr or teamlib.TASK_ID.fullmatch(rest.upper()):
            try:
                entry = delivery.accept_as_it_landed(root, int(match_pr.group(1)) if match_pr else rest.upper())
            except teamlib.TeamError as why:
                raise ValueError("what landed as %s could not be looked at: %s. Nothing was changed" % (rest, why)) from why
        if entry is not None:
            text = "%s, which landed at %s, is accepted as it landed." % (", ".join(entry["tasks"]), entry["commit"][:7])
            authorlib.typed(root, session, line, text, via="dashboard")
            if status is not None:
                status.invalidate(root)
            return {"command": line, "text": text}
        raise ValueError("use the PR merge sheet to merge pull requests with head commit pinning, or `/team-approve G-<n>`")

    raise ValueError("slash command `/%s` is not supported directly from the composer" % cmd)
