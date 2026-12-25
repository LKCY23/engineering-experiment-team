"""Reads the skills of this repository, for the tests beside it."""
from __future__ import annotations

import re
import sys

import yaml

import spec

sys.path.insert(0, str(spec.ROOT / "tools"))
from deploy import as_tracked  # noqa: E402

SKILLS = spec.ROOT / "skills"
NAMES = ("team-protocol", "team-coordinate", "team-mode", "team-approve", "team-update", "team-worker-parallel", "team-review-code", "team-review-runs",
         "team-review-results", "team-review-math", "team-review-card")


def built() -> list[str]:
    """The skills that exist so far."""
    return [name for name in NAMES if (SKILLS / name / "SKILL.md").exists()]


def text(skill: str, file: str = "SKILL.md") -> str:
    """A file of a skill as the design documents speak of it: with the names that it has in a project that holds the team's files."""
    return as_tracked((SKILLS / skill / file).read_text(encoding="utf-8"))


def header(skill: str) -> dict:
    content = text(skill)
    assert content.startswith("---\n"), f"{skill}: no header"
    return yaml.safe_load(content[4:content.index("\n---\n", 4)])


def records(content: str) -> list[tuple[dict, str]]:
    """Each fenced example that is a record with a header: its header and its body."""
    found = []
    for block in spec.fences(content):
        block += "\n"
        if block.startswith("---\n") and "\n---\n" in block[4:]:
            end = block.index("\n---\n", 4)
            found.append((yaml.safe_load(block[4:end]), block[end + 5:]))
    return found


def labels(block: str) -> list[str]:
    """The labels of a form: the words before the first colon of each unindented line."""
    return [match.group(1) for line in block.splitlines()
            if (match := re.match(r"([A-Z][A-Za-z' ]*?):", line))]
