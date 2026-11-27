"""The header rules of a role file (maintenance design, Section 5; models design, Section 4).

A role file is a Claude Code subagent file: a YAML header between two `---` lines,
then the role's instructions. Claude Code requires `name` and `description`; a name
may not start with `-`, contain `:`, or be longer than 256 characters
(docs/dependencies.md, entry 18).
"""
from __future__ import annotations

from pathlib import Path

import yaml

ROLES = ("coordinator", "developer", "experimenter", "reviewer", "mathematician", "librarian", "analyst")

# Nothing runs below the default effort `high`, and `xhigh` is the ceiling that a
# rule may reach; `max` and a model above the ceiling stay with the author.
EFFORTS = ("high", "xhigh")
DESCRIPTION_LIMIT = 300


def split(text: str) -> tuple[dict, str]:
    """The header of a role file as a mapping, and its body."""
    if not text.startswith("---\n"):
        raise ValueError("the file does not start with a header")
    end = text.find("\n---\n", 4)
    if end == -1:
        raise ValueError("the header is not closed")
    header = yaml.safe_load(text[4:end])
    if not isinstance(header, dict):
        raise ValueError("the header is not a list of fields")
    return header, text[end + 5:]


def problems(path: Path) -> list[str]:
    """Everything that is wrong with one role file."""
    try:
        header, body = split(path.read_text(encoding="utf-8"))
    except (ValueError, yaml.YAMLError) as error:
        return [f"{path.name}: {error}"]
    found: list[str] = []
    name = header.get("name")
    if not isinstance(name, str) or not name:
        found.append("no name")
    else:
        if name != path.stem:
            found.append(f"the name {name!r} is not the file's name {path.stem!r}")
        if name not in ROLES:
            found.append(f"{name!r} is not one of the seven roles")
        if name.startswith("-") or ":" in name or len(name) > 256:
            found.append(f"Claude Code does not load the name {name!r}")
    description = header.get("description")
    if not isinstance(description, str) or not description.strip():
        found.append("no description")
    elif len(description) > DESCRIPTION_LIMIT:
        found.append(f"the description has {len(description)} characters, more than {DESCRIPTION_LIMIT}")
    if header.get("effort") not in EFFORTS:
        found.append(f"effort is {header.get('effort')!r}, not one of {EFFORTS}")
    if header.get("model", "inherit") != "inherit":
        found.append(f"model is {header['model']!r}: the model comes from the account and the policy file")
    if "memory" in header:
        found.append("the memory field is not used (learning design, Section 9)")
    if not body.strip():
        found.append("no instructions after the header")
    return [f"{path.name}: {problem}" for problem in found]
