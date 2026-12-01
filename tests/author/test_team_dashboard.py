"""The author's command `team-dashboard` (docs/status.md, Section 6)."""
import re

import spec

TEXT = (spec.ROOT / "author" / "skills" / "team-dashboard" / "SKILL.md").read_text(encoding="utf-8")


def test_only_the_author_starts_the_command_and_no_project_receives_it():
    header = TEXT.split("---")[1]
    assert "\nname: team-dashboard\n" in header and "\ndisable-model-invocation: true\n" in header
    assert not (spec.ROOT / "skills" / "team-dashboard").exists(), "everything under skills/ is copied into projects"


def test_every_command_it_names_is_one_of_the_status_tool():
    source = (spec.ROOT / "status" / "server" / "__main__.py").read_text(encoding="utf-8")
    for command in ("add", "forget", "list", "start", "stop"):
        assert '"%s"' % command in source and re.search(r"`%s[ `]" % command, TEXT), command
    assert "--reach" in TEXT and "--reach" in source


def test_it_says_what_the_secret_is_and_that_the_session_stays_where_it_is():
    assert "is a secret" in TEXT and "this session stays in its folder" in TEXT
    assert "Do not try to get round a refusal" in TEXT
    assert "with or without a role, the team's hook has carried the command out" in TEXT
