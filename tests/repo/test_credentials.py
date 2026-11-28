"""No token, key or password is in the repository (maintenance design, Section 9)."""
import re
import subprocess

import pytest

import _docs

PATTERNS = {
    "a private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "a GitHub token": re.compile(r"\b(ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36}\b|\bgithub_pat_[A-Za-z0-9_]{60,}"),
    "an Anthropic key": re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}"),
    "an AWS key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "a Slack token": re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
    "a password in a URL": re.compile(r"[a-z]+://[^/\s:@]+:[^/\s:@]+@"),
}


def findings(text: str) -> list[str]:
    return [kind for kind, pattern in PATTERNS.items() if pattern.search(text)]


def tracked_files():
    names = subprocess.run(["git", "-C", str(_docs.ROOT), "ls-files"], check=True,
                           capture_output=True, text=True).stdout.splitlines()
    return [_docs.ROOT / name for name in names]


def test_no_tracked_file_holds_a_credential():
    found = []
    for path in tracked_files():
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        found += [f"{path.relative_to(_docs.ROOT)}: {kind}" for kind in findings(text)]
    assert found == []


def test_no_credential_file_is_tracked():
    names = [path.name for path in tracked_files()]
    assert not [name for name in names if name == ".env" or name.endswith(".env") or name.endswith(".pem")]


# The samples are put together at run time, so that this file holds no credential itself.
@pytest.mark.parametrize("sample, kind", [
    ("-----BEGIN OPENSSH " + "PRIVATE KEY-----", "a private key"),
    ("ghp_" + "a1B2" * 9, "a GitHub token"),
    ("sk-ant-" + "api03-" + "x" * 30, "an Anthropic key"),
    ("AKIA" + "ABCDEFGHIJKLMNOP", "an AWS key"),
    ("xoxb-" + "1234567890-abcdef", "a Slack token"),
    ("https://user:" + "secret@example.com/repo.git", "a password in a URL"),
])
def test_each_kind_of_credential_is_found(sample, kind):
    assert kind in findings(f"token = {sample}\n")


@pytest.mark.parametrize("text", [
    "No token, key or password in the repository.",
    "https://github.com/owner/repo.git",
    "the tag `v0.1.0` and the file `sdk/.env`",
    "git@github.com:owner/repo.git",
])
def test_ordinary_text_is_not_flagged(text):
    assert findings(text) == []
