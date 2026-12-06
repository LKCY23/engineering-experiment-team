"""This repository's own CI workflow names every check of the maintenance design, Section 5."""
import yaml

import _docs

WORKFLOW = _docs.ROOT / ".github" / "workflows" / "ci.yml"
REQUIRED = {"repo-checks", "tests", "status-page"}
RUNNER_EXPR = "${{ vars.TEAM_CI_RUNNER || 'ubuntu-latest' }}"


def load():
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def test_the_workflow_parses_and_runs_on_pull_requests_and_on_main():
    workflow = load()
    triggers = workflow[True] if True in workflow else workflow["on"]  # YAML reads a bare `on` as true
    assert "pull_request" in triggers
    assert triggers["push"]["branches"] == ["main"]
    assert workflow["concurrency"]["cancel-in-progress"] == "${{ github.ref != 'refs/heads/main' }}"


def test_every_required_check_is_a_job_by_its_name():
    jobs = load()["jobs"]
    assert set(jobs) == REQUIRED
    for key, job in jobs.items():
        assert job["name"] == key
        assert "if" not in job, "required checks must not use job-level if conditions"
        assert job["runs-on"] == RUNNER_EXPR


def test_repo_checks_and_tests_do_not_duplicate_and_avoid_heavy_sdk_for_repo_checks():
    jobs = load()["jobs"]
    repo_steps = "\n".join(step.get("run", "") for step in jobs["repo-checks"]["steps"])
    assert "--only-group dev" in repo_steps
    assert "pytest tests/repo" in repo_steps
    assert (_docs.ROOT / "tests" / "repo").is_dir()

    test_steps = "\n".join(step.get("run", "") for step in jobs["tests"]["steps"])
    assert "pytest tests --ignore=tests/repo" in test_steps

    ui_steps = jobs["status-page"]["steps"]
    setup_steps = [s for s in ui_steps if s.get("uses", "").startswith(("pnpm/action-setup@", "actions/setup-node@"))]
    assert len(setup_steps) == 2
    assert all("runner.environment != 'self-hosted'" in s.get("if", "") for s in setup_steps)


def test_the_workflow_only_reads_the_repository():
    assert load()["permissions"] == {"contents": "read"}
