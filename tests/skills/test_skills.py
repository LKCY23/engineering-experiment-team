"""Every skill loads in Claude Code and points at its own files (implementation plan, P1-3 to P1-5).

Claude Code reads a skill from a folder with `SKILL.md`. Its header may give `name` and
`description`; the description is cut at 1,536 characters in the listing; `SKILL.md` stays
under 500 lines; a reference file is read only when `SKILL.md` points to it
(docs/dependencies.md, entry 19).
"""
import re

import pytest

import _skills

BUILT = _skills.built()


def test_no_folder_of_skills_is_anything_but_a_skill_of_the_design():
    assert {path.name for path in _skills.SKILLS.iterdir() if path.is_dir()} == set(_skills.NAMES)


@pytest.mark.parametrize("skill", BUILT)
def test_the_header_parses_and_names_the_skill(skill):
    header = _skills.header(skill)
    assert header["name"] == skill
    assert 40 <= len(header["description"]) <= 1536
    assert set(header) <= {"name", "description", "allowed-tools", "disable-model-invocation", "user-invocable", "argument-hint"}


@pytest.mark.parametrize("skill", BUILT)
def test_skill_md_is_short(skill):
    assert len(_skills.text(skill).splitlines()) < 500


POINTER = re.compile(r"`(reference/[A-Za-z0-9_.-]+)`(?: of the skill `([a-z-]+)`)?")


@pytest.mark.parametrize("skill", BUILT)
def test_every_reference_file_is_pointed_to_by_skill_md(skill):
    folder = _skills.SKILLS / skill
    present = {str(path.relative_to(folder)) for path in folder.rglob("*") if path.is_file()} - {"SKILL.md"}
    pointed = {file for file, other in POINTER.findall(_skills.text(skill)) if not other}
    assert pointed == present


@pytest.mark.parametrize("skill", BUILT)
def test_every_pointer_leads_to_a_file(skill):
    folder = _skills.SKILLS / skill
    for path in folder.rglob("*.md"):
        for file, other in POINTER.findall(_skills.text(skill, path.relative_to(folder).as_posix())):
            target = _skills.SKILLS / (other or skill) / file
            assert target.exists(), f"{path.name} points to {file} of {other or skill}"


@pytest.mark.parametrize("skill", BUILT)
def test_no_skill_names_a_project(skill):
    folder = _skills.SKILLS / skill
    for path in folder.rglob("*.md"):
        lowered = path.read_text(encoding="utf-8").lower()
        for word in ("ieee", "kaiwu", "qagent", "linux44"):
            assert word not in lowered, f"{path.name} names {word}"


def _options_of_the_check_tool():
    """The options that `tools/check.py` takes, read from its own parser."""
    import importlib.util
    module = importlib.util.spec_from_file_location("check_tool", _skills.SKILLS.parent / "tools" / "check.py")
    tool = importlib.util.module_from_spec(module)
    module.loader.exec_module(tool)
    return {option for action in tool.parser()._actions for option in action.option_strings if option.startswith("--")}


@pytest.mark.parametrize("skill", BUILT)
def test_every_command_of_a_skill_is_one_the_tools_have(skill):
    known = _options_of_the_check_tool()
    folder = _skills.SKILLS / skill
    for path in folder.rglob("*.md"):
        for line in path.read_text(encoding="utf-8").splitlines():
            for command in re.findall(r"check\.py((?: --?[a-z-]+| <[^>]+>| [A-Z][A-Za-z0-9-]*)*)", line):
                options = set(re.findall(r"--[a-z-]+", command))
                assert options <= known, f"{path.name}: {command.strip()}"
            for verb in re.findall(r"role\.py (\w+)", line):
                assert verb in ("set", "release", "decided", "mode", "approval"), f"{path.name}: role.py {verb}"


def test_the_author_s_menu_holds_the_author_s_commands_only():
    """docs/commands-and-modes.md, Section 3: a skill that only roles load is not in the menu, and stays open to them."""
    hidden = {skill for skill in _skills.NAMES if _skills.header(skill).get("user-invocable") is False}
    assert hidden == {"team-protocol", "team-review-card", "team-review-code", "team-review-math",
                      "team-review-results", "team-review-runs"}
    for skill in hidden:
        assert "disable-model-invocation" not in _skills.header(skill), skill
