"""What the roles read can be done as it stands: the forms pass the checks, and the commands exist (docs/task-workflow.md)."""
import json
import re

import pytest

import _skills
import spec
from fixtures import Project

TEXTS = sorted((spec.ROOT / "agents").glob("*.md")) + sorted(_skills.SKILLS.rglob("*.md")) + sorted((spec.ROOT / "templates").rglob("*.md"))


def test_a_task_written_from_the_skill_s_forms_passes_every_check(tmp_path):
    project = Project(tmp_path)
    forms = {re.search(r"^type: (\w+)", block, re.M).group(1): block
             for block in re.findall(r"```\n(---\n.*?)\n```", _skills.text("team-protocol", "reference/handover.md"), re.S)}
    assert sorted(forms) == ["brief", "inner", "report", "review"]
    project.add_task("S1-T3", title="loaders for the two data sources", branch="s1/t3-loaders")
    project.commit("Records: the task list of stage 1")
    project.git("push", "-q", "origin", "main")
    tree = project.worktree("wt", "s1/t3-loaders")
    task = "team/tasks/S1-T3/"

    # the only changes to the forms: what this small project does not have, and the round and commits of this task
    brief = forms["brief"].replace("inputs: [math/M-004-loader-spec, references/cards/smith2021.md]", "inputs: []")
    brief = brief.replace("  - `python -m loaders.build --all-training-days` ends with \"366 days built\"\n", "")
    project.write(task + "brief.md", brief + "\n", tree)
    project.commit("S1-T3: brief", tree)
    project.git("push", "-q", "-u", "origin", "s1/t3-loaders", cwd=tree)
    project.write("src/loaders/align.py", "from configs import TOLERANCE\n", tree)
    project.write("tests/loaders/test_align.py", "def test_it():\n    assert True\n", tree)
    fix = project.commit("S1-T3: loaders", tree)[:7]
    report = forms["report"].replace("round: 2", "round: 1").replace("8a1b2c3", fix)
    report = re.sub(r"Review 1:\n(  .*\n)+", "", report).replace("\n             round 2: build opus/xhigh, raised by E1", "")
    report = report.replace("  $ python -m loaders.build --all-training-days\n  366 days built\n", "")
    report = report.replace("Decisions:   D-301, D-304", "Decisions:   none")
    project.write(task + "report-1.md", report + "\n", tree)
    handed = project.commit("S1-T3: report 1", tree)[:7]
    review = forms["review"].replace("round: 2", "round: 1").replace("8a1b2c3", handed)
    review = review.replace("[report-2.md]", "[report-1.md]")
    review = re.sub(r"Earlier findings:\n(  .*\n)+", "", review)
    review = review.replace("  [x] python -m loaders.build --all-training-days\n      366 days built\n", "")
    project.write(task + "review-1.md", review + "\n", tree)
    project.commit("S1-T3: review 1, pass", tree)
    project.git("push", "-q", cwd=tree)

    body = project.tool("check.py", "--task", "S1-T3", "--pr-body", cwd=tree)
    assert body.returncode == 0 and "team check:      10 of 10 passed" in body.stdout, body.stdout + body.stderr
    project.fake_gh({"pr view": json.dumps({"title": "S1-T3: loaders for the two data sources", "body": body.stdout})})
    for words, says in ((("--task", "S1-T3"), "10 of 10 passed"), ((), "11 of 11 passed"), (("--leave",), "6 of 6 passed")):
        done = project.tool("check.py", *words, cwd=tree)
        assert done.returncode == 0 and says in done.stdout, done.stdout + done.stderr


@pytest.mark.parametrize("tool", ["check", "role", "bus"])
def test_every_option_that_a_text_gives_a_tool_exists(tmp_path, tool):
    source = (spec.ROOT / "tools" / (tool + ".py")).read_text(encoding="utf-8")
    known = set(re.findall(r"(--[a-z][a-z-]+)", source))
    named = set()
    for path in TEXTS:
        for call in re.findall(r"\beet %s((?:[ \t]+[^\s`|)]+){1,8})" % tool, path.read_text(encoding="utf-8")):
            named |= set(re.findall(r"(--[a-z][a-z-]+)", call))
    assert len(named) >= {"check": 8, "role": 1, "bus": 1}[tool], named
    assert named <= known, named - known


def test_no_text_names_a_tool_by_a_path_in_the_project():
    assert [path.name for path in TEXTS if ".claude/team/" in path.read_text(encoding="utf-8")] == []


def test_every_push_and_pull_of_the_protocol_names_its_remote_and_its_branch():
    """Each can be run as it stands: it needs no upstream."""
    commands = [(path.name, command.strip()) for path in TEXTS for line in path.read_text(encoding="utf-8").split("\n")
                if "never" not in line.lower()  # a rule that says what is never run
                for command in re.findall(r"git (?:push|pull|switch|checkout|branch)\b[^`|&;\n]*", line)]
    assert len([command for _, command in commands if command.startswith("git push")]) >= 4, commands
    wrong = []
    for source, command in commands:
        words = command.split()
        if words[1] in ("push", "pull"):
            named = [word for word in words[2:] if not word.startswith("-")]
            if "-u" in words or "--set-upstream" in words or len(named) < 2:
                wrong.append((source, command))
        if words[1] in ("switch", "checkout") and any(word.startswith("origin/") for word in words) \
                and ("-c" in words or "-b" in words) and "--no-track" not in words:
            wrong.append((source, command))
        if words[1] == "branch" and ("-m" in words or "-u" in words or "--set-upstream-to" in " ".join(words)):
            wrong.append((source, command))
    assert wrong == []
