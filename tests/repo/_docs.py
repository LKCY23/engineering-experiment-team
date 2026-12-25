"""Checks of this repository's documents, used by the tests beside it.

A design document `docs/X.md` has a Chinese version `docs/X_ZH.md` that follows it
line for line: the same headings, the same tables, the same code terms
(docs/maintenance.md, Section 5). Two documents exist in English only.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"

# Written in English only (docs/DESIGN.md, Section 10).
ENGLISH_ONLY = {"decision-log.md", "dependencies.md", "coordination.md", "commands-and-modes.md", "plugin.md", "project-ci.md"}

_CODE_TERM = re.compile(r"`[^`]+`")
_UNESCAPED_PIPE = re.compile(r"(?<!\\)\|")
_ZH_DOC = re.compile(r"(docs/[A-Za-z0-9_.-]+?)_ZH\.md")
_PLACEHOLDER = re.compile(r"<[^<>`]*>")


def line_kinds(lines: list[str]) -> list[str]:
    """One label per line: what kind of Markdown line it is."""
    kinds: list[str] = []
    in_fence = False
    for line in lines:
        if line.startswith("```"):
            in_fence = not in_fence
            kinds.append("fence")
        elif in_fence:
            kinds.append("code")
        elif line.startswith("#"):
            kinds.append(f"heading{len(line) - len(line.lstrip('#'))}")
        elif line.startswith("|"):
            kinds.append(f"row{len(_UNESCAPED_PIPE.findall(line))}")
        elif line.startswith(">"):
            kinds.append("quote")
        elif not line.strip():
            kinds.append("blank")
        else:
            kinds.append("text")
    return kinds


def code_terms(line: str) -> set[str]:
    """The code terms of a line, in the form that both languages share.

    A Chinese version points to the Chinese version of another document, and may
    translate the words inside a placeholder such as `S<stage>-T<number>`.
    """
    terms = set()
    for term in _CODE_TERM.findall(line):
        term = _ZH_DOC.sub(r"\1.md", term)
        term = _PLACEHOLDER.sub("<>", term)
        terms.add(term)
    return terms


def compare_pair(english: str, chinese: str) -> list[str]:
    """Every difference between a document and its Chinese version, as text."""
    en, zh = english.splitlines(), chinese.splitlines()
    problems: list[str] = []
    if len(en) != len(zh):
        problems.append(f"{len(en)} lines in English, {len(zh)} in Chinese")
    kinds_en, kinds_zh = line_kinds(en), line_kinds(zh)
    for number, (a, b) in enumerate(zip(kinds_en, kinds_zh), start=1):
        if a != b:
            problems.append(f"line {number}: {a} in English, {b} in Chinese")
    for number, (a, b, kind) in enumerate(zip(en, zh, kinds_en), start=1):
        if kind in ("fence", "code"):
            continue
        if code_terms(a) != code_terms(b):
            only_en = sorted(code_terms(a) - code_terms(b))
            only_zh = sorted(code_terms(b) - code_terms(a))
            problems.append(f"line {number}: code terms differ: English only {only_en}, Chinese only {only_zh}")
    return problems


def document_pairs(docs: Path = DOCS) -> list[tuple[Path, Path]]:
    """Each design document with its Chinese version."""
    return [
        (path, path.with_name(path.stem + "_ZH.md"))
        for path in sorted(docs.glob("*.md"))
        if not path.stem.endswith("_ZH") and path.name not in ENGLISH_ONLY
    ]


_LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
_DOC_REFERENCE = re.compile(r"`(docs/[A-Za-z0-9_./-]+\.md)`")


def broken_links(path: Path, root: Path = ROOT) -> list[str]:
    """Links and document references in a Markdown file that lead nowhere."""
    problems: list[str] = []
    in_fence = False
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if line.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        for target in _LINK.findall(line):
            if re.match(r"[a-z]+:", target) or target.startswith("#"):
                continue
            if not (path.parent / target.split("#")[0]).exists():
                problems.append(f"{path.name}:{number}: link to {target}")
        for reference in _DOC_REFERENCE.findall(line):
            if not (root / reference).exists():
                problems.append(f"{path.name}:{number}: reference to {reference}")
    return problems
