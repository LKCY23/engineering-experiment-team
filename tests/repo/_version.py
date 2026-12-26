"""The version rules of this repository (maintenance design, Sections 5 and 6)."""
from __future__ import annotations

import json
import re
import subprocess
import tomllib
from pathlib import Path

# A change under one of these folders changes what a session of the team has, or what a project receives.
WATCHED = ("agents/", "skills/", "hooks/", "tools/", "templates/", "bin/", ".claude-plugin/")

_VERSION = re.compile(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)")


def parse(text: str) -> tuple[int, int, int]:
    match = _VERSION.fullmatch(text.strip())
    if not match:
        raise ValueError(f"not a version of three numbers: {text.strip()!r}")
    return tuple(int(part) for part in match.groups())  # type: ignore[return-value]


def file_problems(root: Path) -> list[str]:
    """What is wrong with VERSION, pyproject.toml, the plugin's manifest and CHANGELOG.md, read as files."""
    problems: list[str] = []
    text = (root / "VERSION").read_text(encoding="utf-8")
    try:
        parse(text)
    except ValueError as error:
        return [f"VERSION: {error}"]
    version = text.strip()
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    if project["version"] != version:
        problems.append(f"pyproject.toml says {project['version']}, VERSION says {version}")
    manifest = root / ".claude-plugin" / "plugin.json"
    if manifest.is_file() and json.loads(manifest.read_text(encoding="utf-8")).get("version") != version:
        problems.append(f".claude-plugin/plugin.json does not say {version}, as VERSION does")
    headings = re.findall(r"^## (\S+)", (root / "CHANGELOG.md").read_text(encoding="utf-8"), re.M)
    if version not in [heading.rstrip(",") for heading in headings]:
        problems.append(f"CHANGELOG.md has no entry for {version}")
    return problems


def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True).stdout


def release_problems(root: Path) -> list[str]:
    """After the first release: a change to what is deployed raises VERSION.

    Before the first release tag exists there is nothing to compare with.
    """
    tags = [tag for tag in _git(root, "tag", "--list", "v*").split() if _VERSION.fullmatch(tag[1:])]
    if not tags:
        return []
    last = max(tags, key=lambda tag: parse(tag[1:]))
    changed = [name for name in _git(root, "diff", "--name-only", last, "HEAD").splitlines()
               if name.startswith(WATCHED)]
    if not changed:
        return []
    version = (root / "VERSION").read_text(encoding="utf-8")
    if parse(version) <= parse(last[1:]):
        return [f"{len(changed)} deployed files changed since {last} (first: {changed[0]}), "
                f"but VERSION is still {version.strip()}"]
    return []
