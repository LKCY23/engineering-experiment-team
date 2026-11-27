"""Reads the design documents, so that a test can compare what is built with what is specified."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"

_UNESCAPED_PIPE = re.compile(r"(?<!\\)\|")
_CODE_TERM = re.compile(r"`([^`]+)`")


def document(name: str) -> str:
    return (DOCS / name).read_text(encoding="utf-8")


def section(text: str, title: str) -> str:
    """The text under the heading with this title, up to the next heading of its level or above."""
    lines = text.splitlines()
    in_fence = False
    start = level = None
    for number, line in enumerate(lines):
        if line.startswith("```"):
            in_fence = not in_fence
        if in_fence or not line.startswith("#"):
            continue
        depth = len(line) - len(line.lstrip("#"))
        if start is None:
            if line.lstrip("#").strip() == title:
                start, level = number, depth
        elif depth <= level:
            return "\n".join(lines[start + 1:number])
    if start is None:
        raise KeyError(f"no heading {title!r}")
    return "\n".join(lines[start + 1:])


def fences(text: str) -> list[str]:
    """The content of each fenced block, in order."""
    return re.findall(r"^```[a-z]*\n(.*?)\n```$", text, re.S | re.M)


def tables(text: str) -> list[list[list[str]]]:
    """Every table outside a fence: its rows, each a list of cells, the header row first."""
    found, current, in_fence = [], [], False
    for line in text.splitlines() + [""]:
        if line.startswith("```"):
            in_fence = not in_fence
        if line.startswith("|") and not in_fence:
            cells = [cell.strip().replace("\\|", "|") for cell in _UNESCAPED_PIPE.split(line)[1:-1]]
            if not all(set(cell) <= set("-: ") for cell in cells):
                current.append(cells)
        elif current:
            found.append(current)
            current = []
    return found


def table(text: str, first_header: str) -> list[list[str]]:
    """The rows, without the header, of the first table whose first header cell is this."""
    for rows in tables(text):
        if rows[0][0] == first_header:
            return rows[1:]
    raise KeyError(f"no table whose first column is {first_header!r}")


def code_terms(text: str) -> list[str]:
    return _CODE_TERM.findall(text)
