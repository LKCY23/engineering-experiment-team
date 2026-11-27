"""This repository's own CI workflow names every check of the maintenance design, Section 5."""
import yaml

import _docs

WORKFLOW = _docs.ROOT / ".github" / "workflows" / "ci.yml"
REQUIRED = {"tests", "documents", "links", "role files", "version", "credentials"}


def load():
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def test_the_workflow_parses_and_runs_on_pull_requests_and_on_main():
    workflow = load()
    triggers = workflow[True] if True in workflow else workflow["on"]  # YAML reads a bare `on` as true
    assert "pull_request" in triggers
    assert triggers["push"]["branches"] == ["main"]


def test_every_required_check_is_a_job_by_its_name():
    entries = load()["jobs"]["check"]["strategy"]["matrix"]["include"]
    assert {entry["name"] for entry in entries} == REQUIRED


def test_every_check_selects_tests_that_exist():
    for entry in load()["jobs"]["check"]["strategy"]["matrix"]["include"]:
        assert (_docs.ROOT / entry["select"]).exists(), entry


def test_the_workflow_only_reads_the_repository():
    assert load()["permissions"] == {"contents": "read"}
