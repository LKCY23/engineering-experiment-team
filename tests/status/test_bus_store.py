"""Offline unit tests for `status/server/bus_store.py` (docs/session-bus.md, Sections 3 and 4)."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pytest

import spec

sys.path.insert(0, str(spec.ROOT))
sys.path.insert(0, str(spec.ROOT / "tools"))
import teamlib  # noqa: E402
from status.server import build, native_sessions  # noqa: E402
from status.server.bus_store import (  # noqa: E402
    VALID_DRIVERS,
    BusAuthError,
    BusCapError,
    BusCircuitOpenError,
    BusConflictError,
    BusError,
    BusRoutingError,
    BusStore,
    normalize_driver,
)


def _dummy_starter(project):
    counter = {"n": 0}

    def start_fn(role, task, title=None, slot_name=None):
        counter["n"] += 1
        sid = "sid-%s-%d" % (slot_name or role, counter["n"])
        wt = project.root / ".claude" / "worktrees" / ("%s-%d" % (slot_name or role, counter["n"]))
        wt.mkdir(parents=True, exist_ok=True)
        return {"session_id": sid, "worktree": str(wt), "role": role, "task": task, "title": title}

    return start_fn


def test_host_lock_refuses_active_desktop_session_and_allows_idle_switch(project):
    bus = BusStore()
    status_dir = build.status_folder(project.root)
    status_dir.mkdir(parents=True, exist_ok=True)
    now = 1_796_750_000.0
    (status_dir / "events.jsonl").write_text(
        json.dumps({"at": now - 10, "event": "SessionStart", "session": "desktop-1"}) + "\n"
        + json.dumps({"at": now - 5, "event": "UserPromptSubmit", "session": "desktop-1"}) + "\n",
        encoding="utf-8",
    )

    with pytest.raises(BusConflictError, match="desktop_sessions_active"):
        bus.acquire_cli_host(project.root, now=now)

    # Explicit switch_host overrides; releasing restores desktop mode
    host = bus.acquire_cli_host(project.root, switch_host=True, now=now)
    assert host["host_mode"] == "cli" and bus.is_cli_active(project.root)
    assert teamlib.bus_host_mode(project.root) == "cli"

    bus.release_cli_host(project.root, now=now + 10)
    assert not bus.is_cli_active(project.root)
    assert teamlib.bus_host_mode(project.root) == "desktop"

    # Once Desktop session finishes its turn (`Stop` -> `idle`), clean acquire works without switch_host
    with open(status_dir / "events.jsonl", "a", encoding="utf-8") as handle:
        handle.write(json.dumps({"at": now + 12, "event": "Stop", "session": "desktop-1", "text": "done"}) + "\n")
    host2 = bus.acquire_cli_host(project.root, now=now + 20)
    assert host2["host_mode"] == "cli"


def test_logical_addressing_slot_role_task_disambiguation_and_errors(project):
    bus = BusStore()
    bus.acquire_cli_host(project.root, now=1000.0)
    starter = _dummy_starter(project)

    bus.register_slot(project.root, "coordinator", "coordinator", "sid-coord", "records", str(project.root), now=1000.0)
    bus.spawn_slot(project.root, "coordinator", "developer", "S1-T1", starter, now=1001.0)
    bus.spawn_slot(project.root, "coordinator", "developer", "S1-T2", starter, slot="developer-2", now=1002.0)

    # Explicit slot routes directly
    assert bus.resolve_target(project.root, "developer-2")["task"] == "S1-T2"
    # Role + explicit task disambiguates parallel slots
    assert bus.resolve_target(project.root, "developer", task="S1-T2")["slot"] == "developer-2"
    assert bus.resolve_target(project.root, "developer", task="S1-T1")["slot"] == "developer"
    # Role + caller_task inference disambiguates parallel slots
    assert bus.resolve_target(project.root, "developer", caller_task="S1-T2")["slot"] == "developer-2"
    # Coordinator (caller_task=records) targeting bare primary slot hits primary `developer`
    assert bus.resolve_target(project.root, "developer", caller_task="records")["slot"] == "developer"

    # Unspawned role raises routing error
    with pytest.raises(BusRoutingError, match="no active session slot"):
        bus.resolve_target(project.root, "reviewer")

    # Two non-primary slots without task disambiguator raise ambiguity error
    bus.spawn_slot(project.root, "coordinator", "reviewer", "S1-T1", starter, slot="reviewer-a", now=1003.0)
    bus.spawn_slot(project.root, "coordinator", "reviewer", "S1-T2", starter, slot="reviewer-b", now=1004.0)
    with pytest.raises(BusRoutingError, match="ambiguous target role"):
        bus.resolve_target(project.root, "reviewer")
    assert bus.resolve_target(project.root, "reviewer", task="S1-T2")["slot"] == "reviewer-b"


def test_mailbox_state_machine_retries_dead_letter_escalation_and_waiting_alerts(project):
    bus = BusStore()
    now = 2000.0
    bus.acquire_cli_host(project.root, now=now)
    starter = _dummy_starter(project)
    bus.register_slot(project.root, "coordinator", "coordinator", "sid-coord", "records", str(project.root), now=now)
    dev = bus.spawn_slot(project.root, "coordinator", "developer", "S1-T1", starter, now=now + 1)["slot"]

    # 1. Happy path: queued -> delivering -> delivered
    msg1 = bus.enqueue_signal(project.root, "coordinator", "coordinator", "developer", "Build brief.md", task="S1-T1", now=now + 2)
    assert msg1["state"] == "queued"
    assert bus.queued_count_for_session(project.root, dev["session_id"]) == 1

    # Busy guard defers delivery
    assert bus.claim_deliverable(project.root, is_busy_fn=lambda _s: True, now=now + 3) == []
    claimed = bus.claim_deliverable(project.root, is_busy_fn=lambda _s: False, now=now + 4)
    assert len(claimed) == 1 and claimed[0][1]["id"] == msg1["id"]
    done = bus.complete_delivery(project.root, msg1["id"], ok=True, now=now + 5)
    assert done["state"] == "delivered"

    # 2. Failure backoff (5s, 20s) -> dead_letter -> escalated to coordinator
    msg2 = bus.enqueue_signal(project.root, "reviewer", "reviewer", "developer", "Fix F1", task="S1-T1", now=now + 100)
    c1 = bus.claim_deliverable(project.root, lambda _s: False, now=now + 101)
    assert len(c1) == 1
    r1 = bus.complete_delivery(project.root, msg2["id"], ok=False, error="network reset", now=now + 102)
    assert r1["state"] == "retry_wait" and r1["retries"] == 1 and r1["next_attempt_at"] == pytest.approx(now + 107.0)

    # Too early -> not claimed; at +5s -> claimed
    assert bus.claim_deliverable(project.root, lambda _s: False, now=now + 106) == []
    c2 = bus.claim_deliverable(project.root, lambda _s: False, now=now + 107)
    assert len(c2) == 1
    r2 = bus.complete_delivery(project.root, msg2["id"], ok=False, error="api 503", now=now + 108)
    assert r2["state"] == "retry_wait" and r2["retries"] == 2 and r2["next_attempt_at"] == pytest.approx(now + 128.0)

    # Third failure exhausts retries -> escalated to coordinator
    c3 = bus.claim_deliverable(project.root, lambda _s: False, now=now + 129)
    assert len(c3) == 1
    r3 = bus.complete_delivery(project.root, msg2["id"], ok=False, error="still failing", now=now + 130)
    assert r3["state"] == "escalated"
    assert bus.queued_count_for_session(project.root, "sid-coord") == 1

    # Coordinator's own dead letter stays `dead_letter` and surfaces in build.project_record waiting
    coord_msg = bus.enqueue_signal(project.root, "reviewer", "reviewer", "coordinator", "PR ready", now=now + 200)
    for step_t in (now + 201, now + 207, now + 229):
        bus.claim_deliverable(project.root, lambda _s: False, now=step_t)
        final = bus.complete_delivery(project.root, coord_msg["id"], ok=False, error="coord crashed", now=step_t + 0.5)
    assert final["state"] == "dead_letter"
    rec = build.project_record(project.root, now=now + 240, ask_github=False)
    assert any(item["id"].startswith("bus-dead-") for item in rec["waiting"])


def test_fission_caps_rate_and_rapid_crash_circuit_breakers_and_rotate_rebind(project):
    bus = BusStore()
    now = 3000.0
    bus.acquire_cli_host(project.root, max_active_sessions=3, max_per_role=2, now=now)
    starter = _dummy_starter(project)
    bus.register_slot(project.root, "coordinator", "coordinator", "sid-coord", "records", str(project.root), now=now)

    # Non-coordinator refused
    with pytest.raises(BusAuthError):
        bus.spawn_slot(project.root, "developer", "reviewer", "S1-T1", starter, now=now + 1)

    # Cannot retire coordinator from agent call
    with pytest.raises(BusAuthError):
        bus.retire_slot(project.root, "coordinator", "coordinator", "done", now=now + 1)

    # Spawn up to max_active_sessions=3 (coordinator + developer + reviewer)
    bus.spawn_slot(project.root, "coordinator", "developer", "S1-T1", starter, now=now + 2)
    bus.spawn_slot(project.root, "coordinator", "reviewer", "S1-T1", starter, now=now + 3)
    with pytest.raises(BusCapError, match="max_active_sessions"):
        bus.spawn_slot(project.root, "coordinator", "experimenter", "S1-T2", starter, now=now + 4)

    # Enqueue message to developer, then rotate developer -> queued message rebinds to new session_id
    pending = bus.enqueue_signal(project.root, "coordinator", "coordinator", "developer", "Keep going", task="S1-T1", now=now + 5)
    closed_ids = []
    rot = bus.rotate_slot(
        project.root, "coordinator", "developer", "S1-T1", "compaction", starter,
        close_fn=closed_ids.append, now=now + 6,
    )
    assert rot["rebound"] == 1 and len(closed_ids) == 1
    new_dev_sid = rot["slot"]["session_id"]
    assert new_dev_sid != rot["previous_session_id"]
    assert bus.queued_count_for_session(project.root, new_dev_sid) == 1
    assert native_sessions.session_titles(project.root)[new_dev_sid] == "developer · S1-T1"

    # Rapid consecutive crashes within 60s of slot creation trip circuit breaker
    bus.claim_deliverable(project.root, lambda _s: False, now=now + 7)
    bus.complete_delivery(project.root, pending["id"], ok=False, error="crash 1", now=now + 8)
    bus.claim_deliverable(project.root, lambda _s: False, now=now + 14)
    bus.complete_delivery(project.root, pending["id"], ok=False, error="crash 2", now=now + 15)

    with pytest.raises(BusCircuitOpenError, match="rapid_consecutive_crashes"):
        bus.spawn_slot(project.root, "coordinator", "analyst", "S1-T9", starter, now=now + 20)
    alerts = bus.waiting_alerts(project.root)
    assert any(a["id"] == "bus-circuit-open" for a in alerts)

    # Author reset clears breaker, then 6 spawns in 10 minutes trip spawn_rate_exceeded
    bus.reset_circuit(project.root, now=now + 25)
    bus.acquire_cli_host(project.root, max_active_sessions=10, max_per_role=2, switch_host=True, now=now + 26)
    for idx in range(6):
        bus.rotate_slot(project.root, "coordinator", "developer", "S1-T1", "compaction", starter, now=now + 30 + idx)
    with pytest.raises(BusCircuitOpenError, match="spawn circuit breaker tripped"):
        bus.rotate_slot(project.root, "coordinator", "developer", "S1-T1", "compaction", starter, now=now + 40)
    assert bus.status_snapshot(project.root, now=now + 41)["circuit_open"]["reason"] == "spawn_rate_exceeded"


def test_watchdog_detects_stale_slot_once_and_dispatches_to_coordinator(project):
    bus = BusStore()
    now = 5000.0
    bus.acquire_cli_host(project.root, now=now)
    starter = _dummy_starter(project)
    bus.register_slot(project.root, "coordinator", "coordinator", "sid-coord", "records", str(project.root), now=now)
    dev = bus.spawn_slot(project.root, "coordinator", "developer", "S1-T1", starter, now=now + 1)["slot"]

    status_dir = build.status_folder(project.root)
    status_dir.mkdir(parents=True, exist_ok=True)
    (status_dir / "events.jsonl").write_text(
        json.dumps({"at": now + 2, "event": "SessionStart", "session": dev["session_id"]}) + "\n"
        + json.dumps({"at": now + 3, "event": "UserPromptSubmit", "session": dev["session_id"]}) + "\n",
        encoding="utf-8",
    )

    dispatched = []
    # 20 minutes later -> developer slot is stale (> 15m without heartbeat)
    res1 = bus.tick_watchdog(
        project.root,
        is_busy_fn=lambda _s: False,
        dispatch_fn=lambda slot, msg: dispatched.append((slot["slot"], msg["message"])),
        now=now + 1200.0,
    )
    assert len(res1["stale_notified"]) == 1
    assert any(slot == "coordinator" and "is stale" in text for slot, text in dispatched)

    # Repeating tick for the same stale timestamp does not spam duplicate alerts
    res2 = bus.tick_watchdog(
        project.root,
        is_busy_fn=lambda _s: False,
        dispatch_fn=lambda slot, msg: dispatched.append((slot["slot"], msg["message"])),
        now=now + 1215.0,
    )
    assert res2["stale_notified"] == []


def test_driver_taxonomy_normalizes_legacy_sdk_and_rejects_retired_cli_bg(project):
    assert VALID_DRIVERS == ("tui", "headless")
    assert normalize_driver("sdk") == "headless"
    assert normalize_driver("tui") == "tui"
    assert normalize_driver("headless") == "headless"

    bus = BusStore()
    host = bus.acquire_cli_host(project.root, driver="sdk", now=6000.0)
    assert host["driver"] == "headless"
    assert bus.get_host(project.root)["driver"] == "headless"

    # Existing legacy host.json written with `"driver": "sdk"` is normalized on read
    host_path = teamlib.bus_folder(project.root) / "host.json"
    raw = json.loads(host_path.read_text(encoding="utf-8"))
    raw["driver"] = "sdk"
    host_path.write_text(json.dumps(raw), encoding="utf-8")
    assert bus.get_host(project.root)["driver"] == "headless"

    with pytest.raises(BusError, match="unknown driver"):
        bus.acquire_cli_host(project.root, driver="cli-bg", now=6001.0)
