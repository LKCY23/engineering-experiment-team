"""VERSION, the changelog and the release rule (maintenance design, Sections 5 and 6)."""
import subprocess

import pytest

import _docs
import _version


def test_version_files_agree():
    assert _version.file_problems(_docs.ROOT) == []


def test_a_change_to_what_is_deployed_raises_the_version():
    assert _version.release_problems(_docs.ROOT) == []


@pytest.mark.parametrize("text", ["0.1", "1.2.3.4", "v1.2.3", "01.2.3", "1.2.x", ""])
def test_a_malformed_version_is_refused(text):
    with pytest.raises(ValueError):
        _version.parse(text)


def test_versions_compare_as_numbers():
    assert _version.parse("0.10.0") > _version.parse("0.9.9")


def test_the_tool_of_the_release_before_knows_every_path_that_this_one_deploys():
    """An update arrives by a pull request that the installed tool judges, so a release adds no file at a place it does not know."""
    import importlib.util
    import sys
    sys.path.insert(0, str(_docs.ROOT / "tools"))
    import deploy
    here = _version.parse((_docs.ROOT / "VERSION").read_text().strip())
    tags = subprocess.run(["git", "-C", str(_docs.ROOT), "tag", "--list", "v*"], capture_output=True, text=True).stdout.split()
    older = sorted((tag for tag in tags if _version.parse(tag[1:]) < here), key=lambda tag: _version.parse(tag[1:]))
    if not older:
        pytest.skip("no release tag here")
    text = subprocess.run(["git", "-C", str(_docs.ROOT), "show", older[-1] + ":tools/teamlib.py"], capture_output=True, text=True, check=True).stdout
    before = importlib.util.module_from_spec(importlib.util.spec_from_loader("teamlib_before", loader=None))
    before.__file__ = str(_docs.ROOT / "tools" / "teamlib.py")
    exec(compile(text, "teamlib_before", "exec"), before.__dict__)  # noqa: S102 - this repository's own file at a tag
    release = object.__new__(deploy.Release)
    release.names = subprocess.run(["git", "-C", str(_docs.ROOT), "ls-files"], capture_output=True, text=True, check=True).stdout.split("\n")
    release.read = lambda name: b""
    paths = release.team_files()
    assert len(paths) > 30
    assert [path for path in paths if not before.is_deployed(path)] == [], "the check of %s would refuse the update" % older[-1]


# --- the rules themselves, on small repositories built for the purpose ---

def git(root, *args):
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True)


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "VERSION").write_text("0.1.0\n")
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "x"\nversion = "0.1.0"\n')
    (tmp_path / "CHANGELOG.md").write_text("# Changelog\n\n## 0.1.0, not yet released\n\n- start\n")
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "check.py").write_text("print('one')\n")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "note.md").write_text("note\n")
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "test@example.invalid")
    git(tmp_path, "config", "user.name", "Test")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-q", "-m", "start")
    return tmp_path


def commit(root, message):
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", message)


def test_file_rules_pass_on_a_sound_repository(repo):
    assert _version.file_problems(repo) == []


def test_pyproject_out_of_step_is_found(repo):
    (repo / "VERSION").write_text("0.2.0\n")
    problems = _version.file_problems(repo)
    assert any("pyproject.toml" in problem for problem in problems)
    assert any("CHANGELOG.md" in problem for problem in problems)


def test_before_the_first_release_nothing_is_compared(repo):
    (repo / "tools" / "check.py").write_text("print('two')\n")
    commit(repo, "change a tool")
    assert _version.release_problems(repo) == []


def test_after_a_release_a_changed_tool_needs_a_higher_version(repo):
    git(repo, "tag", "v0.1.0")
    (repo / "tools" / "check.py").write_text("print('two')\n")
    commit(repo, "change a tool")
    problems = _version.release_problems(repo)
    assert len(problems) == 1 and "tools/check.py" in problems[0]

    (repo / "VERSION").write_text("0.1.1\n")
    commit(repo, "raise the version")
    assert _version.release_problems(repo) == []


def test_after_a_release_a_changed_document_needs_no_new_version(repo):
    git(repo, "tag", "v0.1.0")
    (repo / "docs" / "note.md").write_text("another note\n")
    commit(repo, "change a document")
    assert _version.release_problems(repo) == []


def test_the_newest_release_is_the_one_compared(repo):
    git(repo, "tag", "v0.1.0")
    (repo / "tools" / "check.py").write_text("print('two')\n")
    (repo / "VERSION").write_text("0.10.0\n")
    commit(repo, "release 0.10.0")
    git(repo, "tag", "v0.10.0")
    (repo / "tools" / "check.py").write_text("print('three')\n")
    (repo / "VERSION").write_text("0.9.0\n")
    commit(repo, "a lower version after 0.10.0")
    assert _version.release_problems(repo) != []
