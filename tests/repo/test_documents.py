"""Every design document and its Chinese version match (maintenance design, Section 5)."""
import pytest

import _docs

PAIRS = _docs.document_pairs()


def test_the_design_documents_are_found():
    names = {english.name for english, _ in PAIRS}
    assert {"DESIGN.md", "checking-protocol.md", "decision-rights.md", "deployment.md",
            "learning.md", "maintenance.md", "models.md", "task-workflow.md",
            "implementation-plan.md"} <= names


@pytest.mark.parametrize("english, chinese", PAIRS, ids=[english.stem for english, _ in PAIRS])
def test_chinese_version_follows_the_english(english, chinese):
    assert chinese.exists(), f"{english.name} has no Chinese version"
    problems = _docs.compare_pair(english.read_text(encoding="utf-8"), chinese.read_text(encoding="utf-8"))
    assert not problems, "\n".join(problems)


def test_every_chinese_version_has_its_english():
    for chinese in _docs.DOCS.glob("*_ZH.md"):
        assert chinese.with_name(chinese.name.replace("_ZH.md", ".md")).exists(), chinese.name


def test_english_only_documents_exist():
    for name in _docs.ENGLISH_ONLY:
        assert (_docs.DOCS / name).exists(), name


# --- the checker itself: each way a Chinese version can fall out of step is found ---

ENGLISH = """# Title

> The Chinese version is `docs/x_ZH.md`.

## 1. A section

Text with `a term` and `docs/other.md`, and the id `S<stage>-T<number>`.

| A | B |
|---|---|
| `x \\| y` | two |

```
code line
```
"""

CHINESE = """# 标题

> 英文版为 `docs/x.md`。

## 1. 一节

带有 `a term` 和 `docs/other_ZH.md` 的文字，以及编号 `S<阶段>-T<序号>`。

| 甲 | 乙 |
|---|---|
| `x \\| y` | 二 |

```
代码行
```
"""


def test_a_sound_pair_passes():
    assert _docs.compare_pair(ENGLISH, CHINESE) == []


def change(text: str, old: str, new: str) -> str:
    assert old in text
    return text.replace(old, new, 1)


@pytest.mark.parametrize("broken", [
    change(CHINESE, "## 1. 一节\n\n", "## 1. 一节\n"),                       # a line removed
    change(CHINESE, "## 1. 一节", "### 1. 一节"),                            # a heading at another level
    change(CHINESE, "| `x \\| y` | 二 |", "| `x \\| y` | 二 | 三 |"),         # a table row with another width
    change(CHINESE, "`a term`", "`another term`"),                          # a code term changed
    change(CHINESE, "`a term` 和 ", ""),                                    # a code term dropped
    change(CHINESE, "代码行\n", "代码行\n第二行\n"),                          # a line added inside a fence
    change(CHINESE, "> 英文版为", "英文版为"),                                # a quote turned into text
], ids=["line removed", "heading level", "table width", "term changed", "term dropped", "fence longer", "quote lost"])
def test_a_broken_pair_is_found(broken):
    assert _docs.compare_pair(ENGLISH, broken) != []


def test_removing_one_line_of_a_real_chinese_version_is_found():
    english, chinese = PAIRS[0]
    lines = chinese.read_text(encoding="utf-8").splitlines()
    del lines[len(lines) // 2]
    assert _docs.compare_pair(english.read_text(encoding="utf-8"), "\n".join(lines)) != []


@pytest.mark.parametrize("name, heading", [("DESIGN.md", "## 10."), ("DESIGN_ZH.md", "## 10."), ("deployment.md", "## 2."), ("deployment_ZH.md", "## 2.")])
def test_the_layout_names_every_hook_tool_and_part_of_the_plugin(name, heading):
    root = _docs.DOCS.parent
    text = (_docs.DOCS / name).read_text(encoding="utf-8").split("\n" + heading, 1)[1].split("```")[1]
    wanted = [path.name for folder in ("hooks", "tools") for path in (root / folder).glob("*.*") if path.suffix in (".py", ".json")]
    wanted += [".claude-plugin/", "plugin.json", "bin/", "eet", "project-ci"] + (["plugin.md", "project-ci.md"] if name.startswith("DESIGN") else [])
    assert [one for one in wanted if one not in text] == []
