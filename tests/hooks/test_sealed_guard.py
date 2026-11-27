"""The sealed guard (implementation plan, P2-4; design, Section 4.3)."""
import pytest


@pytest.fixture
def sealed(project):
    project.set_map(sealed=["data/test/**", "data/heldout.csv"])
    for path in ("data/test/day1.csv", "data/heldout.csv", "data/train/day1.csv", "data/testing/notes.md"):
        project.write(path, "x\n")
    return project


def call(project, tool, cwd=None, **tool_input):
    return project.hook("sealed_guard.py", {"tool_name": tool, "tool_input": tool_input}, cwd=cwd)


def read(project, path, cwd=None):
    return call(project, "Read", cwd=cwd, file_path=str((cwd or project.root) / path))


def bash(project, command, cwd=None):
    return call(project, "Bash", cwd=cwd, command=command)


def allowed(done):
    assert done.returncode == 0, done.stderr
    return True


def refused(done, *said):
    assert done.returncode == 2, "allowed, but must be refused"
    for words in said:
        assert words in done.stderr, done.stderr
    return True


# --- reading ---

@pytest.mark.parametrize("path", ["data/test/day1.csv", "data/test/deep/er/day2.csv", "data/heldout.csv"])
def test_a_read_of_a_sealed_path_is_refused(sealed, path):
    assert refused(read(sealed, path), "may not be read", "sealed by the project map")


@pytest.mark.parametrize("path", ["data/train/day1.csv", "data/testing/notes.md", "data/heldout.csv.md5", "src/model.py"])
def test_a_read_beside_a_sealed_path_is_allowed(sealed, path):
    assert allowed(read(sealed, path))


def test_the_rule_holds_for_every_session_and_in_every_worktree(sealed):
    sealed.commit("seal")
    sealed.git("push", "-q", "origin", "main")
    tree = sealed.worktree("dev", "s1/t3-x")
    assert refused(read(sealed, "data/test/day1.csv", cwd=tree))
    payload = {"tool_name": "Read", "tool_input": {"file_path": str(tree / "data/test/day1.csv")},
               "agent_id": "agent-1", "agent_type": "analyst"}
    assert refused(sealed.hook("sealed_guard.py", payload, cwd=tree))


def test_a_relative_path_is_read_from_the_sessions_folder(sealed):
    assert refused(call(sealed, "Read", cwd=sealed.root / "data", file_path="test/day1.csv"))
    assert refused(call(sealed, "Read", file_path="src/../data/test/day1.csv")), "a path that climbs around"


# --- searching ---

def test_a_search_inside_a_sealed_folder_is_refused(sealed):
    assert refused(call(sealed, "Grep", pattern="load", path=str(sealed.root / "data/test")), "may not be searched")


def test_a_search_of_a_folder_that_holds_a_sealed_path_is_refused_and_names_the_open_folders(sealed):
    done = call(sealed, "Grep", pattern="load")
    assert refused(done, "would read the sealed paths below it", "Search a folder that holds none")
    assert "src" in done.stderr and "tests" in done.stderr
    assert refused(call(sealed, "Grep", pattern="load", path=str(sealed.root / "data")), "train")


def test_a_search_of_a_folder_that_holds_no_sealed_path_is_allowed(sealed):
    for path in ("src", "data/train", "tests", "data/testing"):
        assert allowed(call(sealed, "Grep", pattern="load", path=str(sealed.root / path))), path


def test_listing_names_is_refused_only_where_the_pattern_names_a_sealed_path(sealed):
    assert refused(call(sealed, "Glob", pattern="data/test/**/*.csv"), "names a sealed path")
    assert refused(call(sealed, "Glob", pattern="*.csv", path=str(sealed.root / "data/test")))
    assert refused(call(sealed, "Glob", pattern="heldout.csv", path=str(sealed.root / "data")))
    assert allowed(call(sealed, "Glob", pattern="**/*.py"))
    assert allowed(call(sealed, "Glob", pattern="data/train/*.csv"))
    assert allowed(call(sealed, "Glob", pattern="data/testing/*.md"))


# --- shell commands ---

@pytest.mark.parametrize("command", [
    "cat data/test/day1.csv", "head -n 3 ./data/test/day1.csv", "python -m loaders --input data/test",
    "ls data/test/", "wc -l 'data/heldout.csv'", "cp data/heldout.csv /tmp/x", "git add data/test && git commit -m x",
    "python - <<'EOF'\nopen('data/test/day1.csv').read()\nEOF",
])
def test_a_command_that_names_a_sealed_path_is_refused(sealed, command):
    assert refused(bash(sealed, command), "the command names", "sealed by the project map")


@pytest.mark.parametrize("command", [
    "cat data/train/day1.csv", "ls data/testing", "python -m pytest tests", "cat data/heldout.csv.md5",
    "git status", "echo 'the test data is sealed'", "ls data/tests-of-loaders",
])
def test_a_command_that_names_none_is_allowed(sealed, command):
    assert allowed(bash(sealed, command))


def test_a_command_run_from_beside_the_sealed_path_is_refused_when_it_names_it(sealed):
    assert refused(bash(sealed, "cat test/day1.csv", cwd=sealed.root / "data"), "from inside data")
    assert refused(bash(sealed, "wc -l heldout.csv", cwd=sealed.root / "data"))
    assert allowed(bash(sealed, "cat train/day1.csv", cwd=sealed.root / "data"))
    assert allowed(bash(sealed, "python -m pytest test", cwd=sealed.root / "src")), "`test` elsewhere is another folder"


# --- nothing sealed, and outside a project ---

def test_with_nothing_sealed_everything_is_allowed(project):
    project.write("data/test/day1.csv", "x\n")
    assert allowed(read(project, "data/test/day1.csv"))
    assert allowed(call(project, "Grep", pattern="x"))
    assert allowed(bash(project, "cat data/test/day1.csv"))


def test_outside_a_project_of_the_team_the_guard_stays_out_of_the_way(sealed, tmp_path):
    outside = tmp_path / "elsewhere"
    (outside / "data/test").mkdir(parents=True)
    assert allowed(call(sealed, "Read", cwd=outside, file_path=str(outside / "data/test/day1.csv")))
    assert allowed(bash(sealed, "cat data/test/day1.csv", cwd=outside))


def test_a_broken_project_map_refuses_and_says_why(sealed):
    sealed.write("team/project.json", "{ not json")
    assert refused(read(sealed, "src/model.py"), "could not decide")


def test_the_deployed_copy_works_from_where_deployment_puts_it(sealed):
    payload = {"tool_name": "Read", "tool_input": {"file_path": str(sealed.root / "data/test/day1.csv")}}
    assert refused(sealed.hook("sealed_guard.py", payload, deployed=True), "may not be read")
