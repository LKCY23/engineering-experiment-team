"""The session's environment: the Mac's own roots for the programs of a sandboxed session."""
import os
import subprocess
import sys

import pytest

import spec

HOOK = spec.ROOT / "hooks" / "session_env.py"
pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="the hook does nothing on another system")


def start(tmp_path, security="echo '-----BEGIN CERTIFICATE-----'; echo own", **more):
    tools = tmp_path / "bin"
    tools.mkdir(exist_ok=True)
    program = tools / "security"
    program.write_text("#!/bin/sh\n%s\n" % security)
    program.chmod(0o755)
    named = tmp_path / "environment"
    environment = {"PATH": "%s:%s" % (tools, os.environ["PATH"]), "HOME": str(tmp_path), "CLAUDE_ENV_FILE": str(named),
                   "TEAM_ROOTS": str(tmp_path / "roots.pem")}
    environment.update(more)
    environment = {name: value for name, value in environment.items() if value is not None}
    done = subprocess.run([sys.executable, str(HOOK)], input="{}", capture_output=True, text=True, env=environment)
    assert done.returncode == 0 and done.stdout == "", "it never stands in the way"
    return (named.read_text() if named.is_file() else ""), done.stderr


def test_the_programs_of_a_session_get_the_roots_of_the_mac_and_those_of_before(tmp_path):
    text, _ = start(tmp_path)
    for name in ("SSL_CERT_FILE", "CURL_CA_BUNDLE", "REQUESTS_CA_BUNDLE", "NODE_EXTRA_CA_CERTS"):
        assert "export %s='%s'\n" % (name, tmp_path / "roots.pem") in text
    roots = (tmp_path / "roots.pem").read_text()
    assert roots.startswith("-----BEGIN CERTIFICATE-----\nown\n") and roots.count("BEGIN CERTIFICATE") > 1


def test_what_the_author_has_set_stays(tmp_path):
    text, _ = start(tmp_path, SSL_CERT_FILE="/my/roots.pem")
    assert "SSL_CERT_FILE" not in text and "CURL_CA_BUNDLE" in text


def test_a_file_that_is_there_is_used_for_a_month(tmp_path):
    kept = tmp_path / "roots.pem"
    kept.write_text("kept")
    start(tmp_path)
    assert kept.read_text() == "kept"
    os.utime(kept, (1, 1))
    start(tmp_path)
    assert kept.read_text() != "kept"


@pytest.mark.parametrize("security", ["exit 1", "echo nothing"])
def test_without_roots_nothing_is_set(tmp_path, security):
    text, _ = start(tmp_path, security)
    assert text == "" and not (tmp_path / "roots.pem").exists()


def test_without_a_place_to_name_it_nothing_is_done(tmp_path):
    text, _ = start(tmp_path, CLAUDE_ENV_FILE=None)
    assert text == "" and not (tmp_path / "roots.pem").exists()


def test_a_failure_is_said_and_stops_nothing(tmp_path):
    text, error = start(tmp_path, TEAM_ROOTS="/dev/null/roots.pem")
    assert text == "" and "nothing was set" in error
