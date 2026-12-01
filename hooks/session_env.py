#!/usr/bin/env python3
"""Session environment of the Engineering Experiment Team: public web hosts can be reached from the sandbox on a Mac.

Inside Claude Code's sandbox a program cannot ask the Mac whether it trusts a certificate, and falls back to the list of
roots of `/etc/ssl/cert.pem`, which is older than the Mac's own. Hosts with a newer root then fail, although the network
is open (docs/protection.md). So this hook, which runs outside the sandbox when a session starts, writes the Mac's own
roots into one file, which no sandboxed shell can write, and names it to the programs of the session.

It informs and never stands in the way: whatever goes wrong, the session starts as it would without it. On any other
system it does nothing.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

# A deployed file compiles nothing into the project.
sys.dont_write_bytecode = True

OWN = "/System/Library/Keychains/SystemRootCertificates.keychain"
BEFORE = "/etc/ssl/cert.pem"
NAMES = ("SSL_CERT_FILE", "CURL_CA_BUNDLE", "REQUESTS_CA_BUNDLE", "NODE_EXTRA_CA_CERTS")
KEPT_FOR = 30 * 86400


def place():
    return Path(os.environ.get("TEAM_ROOTS") or
                os.path.expanduser("~/.local/share/engineering-experiment-team.roots.pem"))


def roots():
    """The file with the Mac's own roots and those of before, made anew once a month; None where there are none."""
    target = place()
    if target.is_file() and target.stat().st_size and time.time() - target.stat().st_mtime < KEPT_FOR:
        return target
    found = subprocess.run(["security", "find-certificate", "-a", "-p", OWN], capture_output=True, text=True, timeout=20)
    if found.returncode != 0 or "BEGIN CERTIFICATE" not in found.stdout:
        return None
    try:
        before = Path(BEFORE).read_text(encoding="utf-8", errors="replace")
    except OSError:
        before = ""
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name("%s.%d" % (target.name, os.getpid()))
    partial.write_text(found.stdout.rstrip("\n") + "\n" + before, encoding="utf-8")
    os.replace(partial, target)
    return target


def main():
    named = os.environ.get("CLAUDE_ENV_FILE")
    if sys.platform != "darwin" or not named:
        return
    target = roots()
    if target is None:
        return
    # What the author has set for their own network, such as the root of a company's proxy, stays.
    lines = ["export %s='%s'" % (name, target) for name in NAMES if not os.environ.get(name)]
    with open(named, "a", encoding="utf-8") as handle:
        handle.write("".join(line + "\n" for line in lines))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # noqa: BLE001 - this hook helps; it must never stand in the way
        sys.stderr.write("[team session environment] nothing was set: %s: %s\n" % (type(error).__name__, error))
    sys.exit(0)
