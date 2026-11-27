"""Each role file's header (maintenance design, Section 5)."""
import pytest

import _docs
import _rolefiles

FILES = sorted((_docs.ROOT / "agents").glob("*.md"))


@pytest.mark.parametrize("path", FILES, ids=[path.stem for path in FILES])
def test_role_file(path):
    assert _rolefiles.problems(path) == []


def test_no_file_in_agents_is_anything_but_a_role():
    # Claude Code reads every Markdown file of an agents folder as a subagent.
    assert {path.stem for path in FILES} <= set(_rolefiles.ROLES)


# --- the rules themselves ---

SOUND = """---
name: developer
description: Builds the code and tests of one task on that task's branch.
tools: Read, Edit, Write, Bash
effort: high
---

You are the Developer.
"""


def write(tmp_path, text, name="developer.md"):
    path = tmp_path / name
    path.write_text(text)
    return path


def test_a_sound_role_file_passes(tmp_path):
    assert _rolefiles.problems(write(tmp_path, SOUND)) == []


@pytest.mark.parametrize("old, new, expected", [
    ("name: developer\n", "", "no name"),
    ("name: developer", "name: builder", "not the file's name"),
    ("description: Builds the code and tests of one task on that task's branch.\n", "", "no description"),
    ("Builds the code", "Builds " + "x" * 300, "more than 300"),
    ("effort: high", "effort: medium", "effort is 'medium'"),
    ("effort: high\n", "", "effort is None"),
    ("effort: high", "effort: max", "effort is 'max'"),
    ("effort: high", "effort: high\nmodel: fable", "model is 'fable'"),
    ("effort: high", "effort: high\nmemory: project", "memory field"),
    ("You are the Developer.\n", "", "no instructions"),
    ("---\nname", "name", "does not start with a header"),
    ("effort: high\n---\n", "effort: high\n", "not closed"),
    ("tools: Read, Edit, Write, Bash", "tools: [Read, Edit", "developer.md"),
], ids=["no name", "name differs", "no description", "long description", "effort below the floor",
        "no effort", "effort above the ceiling", "a model set", "memory used", "no body",
        "no header", "header open", "header does not parse"])
def test_a_faulty_role_file_is_found(tmp_path, old, new, expected):
    assert old in SOUND
    problems = _rolefiles.problems(write(tmp_path, SOUND.replace(old, new, 1)))
    assert problems and any(expected in problem for problem in problems), problems


def test_a_file_that_is_not_a_role_is_found(tmp_path):
    text = SOUND.replace("name: developer", "name: README")
    problems = _rolefiles.problems(write(tmp_path, text, name="README.md"))
    assert any("not one of the seven roles" in problem for problem in problems)


def test_a_name_that_claude_code_does_not_load_is_found(tmp_path):
    text = SOUND.replace("name: developer", "name: 'team:developer'")
    problems = _rolefiles.problems(write(tmp_path, text))
    assert any("does not load" in problem for problem in problems)
