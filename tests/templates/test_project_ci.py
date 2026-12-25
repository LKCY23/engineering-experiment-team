"""The checks that a project owns: `templates/project-ci/` (docs/project-ci.md). Every row of its tables has a test here."""
import hashlib
import importlib.util
import json
import subprocess
import sys

import pytest
import yaml

import fixtures
import spec

HERE = spec.ROOT / "templates" / "project-ci"
SCRIPT = HERE / "ci" / "integrity.py"
WORKFLOW = HERE / ".github" / "workflows" / "project-ci.yml"
DEFAULT = json.loads((HERE / "ci" / "integrity.json").read_text(encoding="utf-8"))
TABLE = "results/rev3/stage1/tables/success.csv"  # deeper than one folder, where the team's own check does not look
MAKER = "results/rev3/analysis/success.py"

_spec = importlib.util.spec_from_file_location("project_integrity", SCRIPT)
integrity = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(integrity)


def sha(text):
    return hashlib.sha256(text if isinstance(text, bytes) else text.encode("utf-8")).hexdigest()


class Repository:
    """A project with the default configuration on `main`, and a pull request on the branch `work`."""

    def __init__(self, base):
        self.base, self.root, self.remote = base, base / "project", base / "remote.git"
        fixtures.run(["git", "init", "-q", "--bare", "-b", "main", self.remote], base)
        fixtures.run(["git", "init", "-q", "-b", "main", self.root], base)
        for key, value in (("user.email", "a@example.invalid"), ("user.name", "A"), ("commit.gpgsign", "false")):
            self.git("config", key, value)
        self.git("remote", "add", "origin", self.remote)
        self.configure(DEFAULT)
        self.write("README.md", "A project.\n")
        self.write("runs/r-1.json", "{}\n")
        self.write("archive/old.md", "what was\n")
        self.commit("start")
        self.git("push", "-q", "origin", "main")
        self.git("switch", "-q", "-c", "work")

    def git(self, *arguments):
        return fixtures.run(["git", *arguments], self.root).stdout.strip()

    def write(self, path, content):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))

    def configure(self, data):
        self.write("ci/integrity.json", data if isinstance(data, str) else json.dumps(data))

    def commit(self, message="a change"):
        self.git("add", "-A", "-f")
        self.git("commit", "-q", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD")

    def on_main(self):
        """What is on the branch now becomes the state of `main`: what comes next is the pull request."""
        self.git("branch", "-f", "main", "HEAD")

    def output(self, path=TABLE, text="a,b\n1,2\n", made_by="print(1)\n", beside=None, **fields):
        """An output as the rule wants it: its script committed first, then the output with its provenance."""
        self.write(MAKER, made_by)
        commit = self.commit("the script")
        self.write(path, text)
        data = {"script": MAKER, "commit": commit[:9], "runs": ["r-1"], "output_sha256": sha(text), "script_sha256": sha(made_by)}
        data.update(fields)
        self.write(beside or path + ".provenance.json", json.dumps({key: value for key, value in data.items() if value is not None}))
        self.commit("the output")
        return commit


@pytest.fixture
def repository(tmp_path):
    return Repository(tmp_path)


@pytest.fixture
def judge(repository, capsys, monkeypatch):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)

    def run(*arguments, base="main"):
        code = integrity.main(["--repository", str(repository.root), *(["--base", base] if base else []), *map(str, arguments)])
        return code, capsys.readouterr().out
    return run


def passes(judged, *words):
    code, said = judged
    assert code == 0, said
    for word in words:
        assert word in said, said


def fails(judged, *words):
    code, said = judged
    assert code == 1, said
    for word in words:
        assert word in said, said


# --- provenance ---

def test_a_sound_output_passes_in_a_folder_of_any_depth(repository, judge):
    repository.output()
    passes(judge(), "provenance  1 file, all in order", "nothing is wrong")


@pytest.mark.parametrize("path", ["results/tables/a.csv", "results/s1/tables/a.csv", "results/a/b/c/figures/x/y.png"])
def test_the_default_patterns_reach_every_depth(repository, judge, path):
    repository.write(path, "x")
    repository.commit()
    fails(judge(), "%s: it has no provenance file beside it" % path)


@pytest.mark.parametrize("fields, says", [
    ({"script": None}, "names no `script`"), ({"commit": None}, "names no `commit`"), ({"runs": None}, "names no run"),
    ({"runs": []}, "names no run"), ({"runs": "r-1"}, "names no run"), ({"output_sha256": None}, "no checksum under `output_sha256`"),
    ({"script_sha256": None}, "no checksum under `script_sha256`"), ({"output_sha256": "0" * 64}, "no checksum under `output_sha256`"),
    ({"script_sha256": "sha256:" + "0" * 64}, "no checksum under `script_sha256`"), ({"commit": "main"}, "names no `commit`"),
    ({"output_sha256": "1" * 64}, "another one than `output_sha256`"), ({"script_sha256": "1" * 64}, "another checksum"),
    ({"commit": "abcdef1"}, "the commit abcdef1 does not exist"), ({"script": "nowhere.py"}, "the script nowhere.py is not in"),
    ({"script": "../x.py"}, "the script ../x.py is not in"), ({"runs": ["r-1", "r-2"]}, "the run r-2 has no record")])
def test_each_field_is_needed_and_must_hold(repository, judge, fields, says):
    repository.output(**fields)
    fails(judge(), "provenance: %s" % TABLE, says)


def test_other_keys_and_the_form_with_the_algorithm_in_front_are_allowed(repository, judge):
    repository.output(execution_commit="x", scratch_manifest=["y"], output_sha256="sha256:" + sha("a,b\n1,2\n").upper())
    passes(judge())


@pytest.mark.parametrize("text", ["{", "[]", "\"x\"", b"\xff\xfe"])
def test_a_provenance_file_that_cannot_be_read_fails(repository, judge, text):
    repository.output()
    repository.write(TABLE + ".provenance.json", text)
    repository.commit()
    fails(judge(), "success.csv.provenance.json is not")


def test_the_commit_lies_before_the_head(repository, judge):
    repository.git("switch", "-q", "-c", "aside")
    commit = repository.commit("on another branch")
    repository.git("switch", "-q", "work")
    repository.output(commit=commit)
    fails(judge(), "is not part of this branch's history", "`source_pr`")


def test_the_script_is_the_same_at_its_commit_and_now(repository, judge):
    repository.output()
    repository.write(MAKER, "print(2)\n")
    repository.commit("another script")
    fails(judge(), "is not the one that made the output")
    repository.output(made_by="print(3)\n", commit=repository.git("rev-parse", "HEAD"))
    fails(judge(), "has another checksum at the commit")


def test_the_script_was_there_at_the_commit(repository, judge):
    before = repository.git("rev-parse", "HEAD")
    repository.output(commit=before)
    fails(judge(), "is not there at the commit")


def test_a_run_has_its_record_as_a_file_a_folder_or_a_line_of_checksums(repository, judge):
    repository.write("runs/r-2/metrics.json", "{}")
    repository.write("runs/SHA256SUMS", "%s  runs/r-3/out.bin\n" % ("a" * 64))
    repository.write("runs/S1-T2.sha256", "%s  ./r-4/out.bin\n" % ("b" * 64))
    repository.output(runs=["r-1", "r-2", "r-3", "r-4"])
    passes(judge())
    repository.output(runs=["r-1", "S1-T2"])
    fails(judge(), "the run S1-T2 has no record")


def test_an_output_that_changes_again_is_judged_again(repository, judge):
    repository.output()
    repository.on_main()
    repository.write(TABLE, "a,b\n1,3\n")
    repository.commit("a number, by hand")
    fails(judge(), "another one than `output_sha256`")


# --- files that were there before ---

OLD = {"script": MAKER, "commit": "d9b5861", "runs": ["r-9"]}


def test_an_untouched_file_from_before_passes(repository, judge):
    repository.write(TABLE, "old\n")
    repository.write(TABLE + ".provenance.json", json.dumps(OLD))
    repository.commit()
    repository.on_main()
    repository.write("README.md", "Another text.\n")
    repository.commit()
    passes(judge(), "provenance  0 files")


def test_a_pure_rename_of_a_file_from_before_passes_and_a_changed_one_does_not(repository, judge):
    repository.write(TABLE, "old\n")
    repository.write(TABLE + ".provenance.json", json.dumps(OLD))
    repository.commit()
    repository.on_main()
    repository.git("mv", "results/rev3", "results/rev4")
    repository.commit("only a new name")
    passes(judge(), "provenance  0 files")
    repository.write(TABLE.replace("rev3", "rev4"), "old\nand a line\n")
    repository.commit()
    fails(judge(), "results/rev4/stage1/tables/success.csv")


def test_a_file_that_is_moved_among_the_outputs_is_new_there(repository, judge):
    repository.write("drafts/success.csv", "old\n")
    repository.commit()
    repository.on_main()
    (repository.root / TABLE).parent.mkdir(parents=True)
    repository.git("mv", "drafts/success.csv", TABLE)
    repository.commit()
    fails(judge(), "it has no provenance file beside it")


@pytest.mark.parametrize("how", ["deleted", "renamed", "changed"])
def test_an_output_does_not_lose_its_provenance_unseen(repository, judge, how):
    repository.output()
    repository.on_main()
    where = repository.root / (TABLE + ".provenance.json")
    if how == "deleted":
        where.unlink()
    elif how == "renamed":
        where.rename(where.with_name("other.json"))
    else:
        where.write_text(json.dumps(dict(json.loads(where.read_text()), runs=["r-7"])))
    repository.commit()
    fails(judge(), "provenance: " + TABLE)


def test_an_output_that_goes_with_its_provenance_is_no_problem(repository, judge):
    repository.output()
    repository.on_main()
    repository.git("rm", "-q", "-r", "results/rev3/stage1")
    repository.commit()
    passes(judge())


# --- the two names of a provenance file ---

STEM = TABLE.replace(".csv", ".provenance.json")
OTHER = TABLE.replace(".csv", ".pdf")


def test_the_name_without_the_ending_works(repository, judge):
    repository.output(beside=STEM)
    passes(judge())


def test_the_whole_name_wins(repository, judge):
    repository.output()
    repository.write(STEM, "{}")
    repository.commit()
    passes(judge())


def test_a_stem_that_fits_several_outputs_names_the_one_it_means(repository, judge):
    repository.write(OTHER, "a figure")
    repository.output(beside=STEM)
    fails(judge(), "%s: success.provenance.json fits 2 outputs (success.csv, success.pdf), and names none under `output`" % TABLE)
    for named in ("success.csv", TABLE):
        repository.output(beside=STEM, output=named)
        code, said = judge()
        assert code == 1 and TABLE + ":" not in said, said
        assert "%s: success.provenance.json is the provenance of another output" % OTHER in said


def test_an_output_with_a_file_under_its_whole_name_shares_no_stem(repository, judge):
    repository.output(OTHER, "a figure")
    repository.output(beside=STEM)
    passes(judge(), "2 files")


def test_a_provenance_file_does_not_speak_for_another_output(repository, judge):
    repository.output(output="another.csv")
    fails(judge(), "is the provenance of another output: another.csv")


# --- a commit that a squash merge left out ---

@pytest.fixture
def squashed(repository):
    """Pull request 5 was squashed: its commit is only in `refs/pull/5/head` of the remote."""
    repository.git("switch", "-q", "-c", "five")
    repository.write(MAKER, "print(1)\n")
    commit = repository.commit("in the pull request")
    repository.git("push", "-q", "origin", "HEAD:refs/pull/5/head")
    repository.git("switch", "-q", "work")
    repository.git("branch", "-q", "-D", "five")
    repository.git("reflog", "expire", "--expire=now", "--all")
    repository.git("gc", "-q", "--prune=now")
    repository.lost = commit
    return repository


def test_a_commit_that_was_squashed_away_is_found_in_its_pull_request(squashed, judge):
    squashed.output(commit=squashed.lost)
    fails(judge(), "does not exist", "`source_pr`")
    squashed.output(commit=squashed.lost, source_pr=5)
    refs = squashed.git("for-each-ref")
    passes(judge())
    assert squashed.git("for-each-ref") == refs, "it makes no branch"


@pytest.mark.parametrize("source, says", [(6, "could not be found"), ("5", "is no number"), (True, "is no number"), (0, "is no number")])
def test_a_source_that_does_not_hold_the_commit_does_not_help(squashed, judge, source, says):
    squashed.output(commit=squashed.lost, source_pr=source)
    fails(judge(), says)


def test_an_invented_commit_is_in_no_pull_request(squashed, judge):
    squashed.output(commit="1" * 40, source_pr=5)
    fails(judge(), "is not part of the pull request 5")


# --- checksums ---

def test_new_lines_are_well_formed_and_not_all_zeros(repository, judge):
    repository.write("data/SHA256SUMS", "%s  a.bin\n%s *b.bin\n# a comment\n\nSHA256 (c.bin) = %s\n" % ("a" * 64, "B" * 64, "c" * 64))
    repository.commit()
    passes(judge(), "checksums   1 file, all in order", "0 verified, 3 declared, not verified", "data/SHA256SUMS: a.bin is declared, not verified")
    for line, says in (("%s  a.bin" % ("0" * 64), "nothing but zeros"), ("abc  a.bin", "no line of a list"), ("a" * 64, "no line of a list"),
                       ("%s a.bin" % ("a" * 64), "no line of a list"), ("%s  a.bin" % ("g" * 64), "no line of a list"), ("TODO", "no line of a list")):
        repository.write("deep/er/x.sha256", line + "\n")
        repository.commit()
        fails(judge(), "checksums: deep/er/x.sha256", says)


def test_a_file_in_git_is_hashed_again_from_either_folder(repository, judge):
    repository.write("data/a.txt", "one\n")
    repository.write("data/SHA256SUMS", "%s  a.txt\n%s  data/a.txt\n" % (sha("one\n"), sha("one\n")))
    repository.commit()
    passes(judge(), "2 verified, 0 declared")
    repository.write("data/SHA256SUMS", "%s  a.txt\n" % sha("two\n"))
    repository.commit()
    fails(judge(), "data/a.txt has another checksum")


def test_a_file_in_lfs_is_judged_by_the_checksum_in_its_pointer(repository, judge):
    repository.write("data/big.bin", "version https://git-lfs.github.com/spec/v1\noid sha256:%s\nsize 9\n" % ("d" * 64))
    repository.write("data/SHA256SUMS", "%s  big.bin\n" % ("d" * 64))
    repository.commit()
    passes(judge(), "1 verified")


def test_lines_that_were_there_before_are_not_judged(repository, judge):
    repository.write("runs/SHA256SUMS", "not a line\n%s  old.bin\n" % ("0" * 64))
    repository.commit()
    repository.on_main()
    repository.write("runs/SHA256SUMS", "not a line\n%s  old.bin\n%s  new.bin\n" % ("0" * 64, "a" * 64))
    repository.commit()
    passes(judge(), "1 declared")
    repository.write("runs/SHA256SUMS", "not a line\n%s  other.bin\n" % ("0" * 64))
    repository.commit()
    fails(judge(), "the checksum of other.bin is nothing but zeros")


def test_with_the_data_at_hand_what_was_declared_is_hashed(repository, judge, tmp_path):
    data = tmp_path / "data root"
    (data / "runs" / "r-1").mkdir(parents=True)
    (data / "runs" / "r-1" / "model.pt").write_bytes(b"weights")
    (data / "loose.bin").write_bytes(b"x")
    repository.write("runs/SHA256SUMS", "%s  r-1/model.pt\n%s  loose.bin\n" % (sha(b"weights"), sha(b"x")))
    repository.commit()
    passes(judge(), "2 declared, not verified")
    passes(judge("--data-root", data), "2 verified, 0 declared")
    (data / "loose.bin").write_bytes(b"y")
    fails(judge("--data-root", data), "loose.bin has another checksum")
    (data / "loose.bin").unlink()
    fails(judge("--data-root", data), "loose.bin is not in")


def test_nothing_outside_the_data_is_read(repository, judge, tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "secret").write_bytes(b"x")
    repository.write("runs/SHA256SUMS", "%s  ../../secret\n%s  %s\n" % (sha(b"x"), sha(b"x"), tmp_path / "secret"))
    repository.commit()
    code, said = judge("--data-root", tmp_path / "data")
    assert code == 1 and said.count("is not in") == 2


# --- the archive ---

def test_files_are_added_to_the_archive(repository, judge):
    repository.write("archive/2026/new.md", "x")
    repository.commit()
    passes(judge(), "archive     1 file, all in order")


@pytest.mark.parametrize("change, says", [
    (lambda root: (root / "archive/old.md").write_text("another"), "it was changed"), (lambda root: (root / "archive/old.md").unlink(), "it was deleted"),
    (lambda root: (root / "archive/old.md").chmod(0o755), "it was changed"),
    (lambda root: (root / "archive/old.md").rename(root / "archive/older.md"), "it was moved to archive/older.md"),
    (lambda root: (root / "archive/old.md").rename(root / "old.md"), "it was moved to old.md")])
def test_what_is_in_the_archive_is_not_changed_moved_or_deleted(repository, judge, change, says):
    change(repository.root)
    repository.commit()
    fails(judge(), "archive: archive/old.md: " + says)


# --- where nothing is configured, and where nobody knows what was meant ---

def test_without_a_configuration_nothing_is_checked(repository, judge):
    repository.git("rm", "-q", "ci/integrity.json")
    repository.commit()
    repository.on_main()
    repository.write(TABLE, "x")
    repository.git("rm", "-q", "archive/old.md")
    repository.commit()
    passes(judge(), "provenance  not configured", "checksums   not configured", "archive     not configured")


@pytest.mark.parametrize("rule", ["provenance", "checksums", "archive"])
def test_a_rule_that_is_not_there_is_not_checked_and_the_others_are(repository, judge, rule):
    rules = {name: value for name, value in DEFAULT["rules"].items() if name != rule}
    repository.configure({"schema": 1, "rules": rules})
    repository.commit()
    repository.on_main()
    repository.write(TABLE, "x")
    repository.write("x.sha256", "x")
    repository.git("rm", "-q", "archive/old.md")
    repository.commit()
    code, said = judge()
    assert code == 1 and "%-11s not configured" % rule in said and "\n%s: " % rule not in said and said.count("with a problem") == 2


def test_a_pull_request_that_touches_nothing_of_it_has_0_files(repository, judge):
    repository.write("src/a.py", "x")
    repository.commit()
    passes(judge(), "provenance  0 files", "checksums   0 files", "archive     0 files")


@pytest.mark.parametrize("text, says", [
    ("{", "not valid JSON"), ("[]", "not an object"), ('{"schema": 1, "rule": {}}', "unknown key: rule"), ("{}", "`schema` must be 1"),
    ('{"schema": "1"}', "`schema` must be 1"), ('{"schema": true}', "`schema` must be 1"), ('{"schema": 2}', "`schema` must be 1"),
    ('{"schema": 1, "rules": []}', "`rules` must be an object"), ('{"schema": 1, "rules": {"provenence": {}}}', "unknown rule: provenence"),
    ('{"schema": 1, "rules": {"archive": []}}', "`archive` must be an object"), ('{"schema": 1, "rules": {"archive": {}}}', "`archive.paths` must be a list"),
    ('{"schema": 1, "rules": {"archive": {"paths": "archive/**"}}}', "`archive.paths` must be a list"),
    ('{"schema": 1, "rules": {"archive": {"paths": [1]}}}', "is no path pattern"), ('{"schema": 1, "rules": {"archive": {"paths": ["/a"]}}}', "no path from the top"),
    ('{"schema": 1, "rules": {"archive": {"paths": ["a**"]}}}', "beside other text"), ('{"schema": 1, "rules": {"archive": {"paths": ["a[0]"]}}}', "holds a bracket"),
    ('{"schema": 1, "rules": {"archive": {"path": [], "paths": []}}}', "unknown key in `archive`: path"),
    ('{"schema": 1, "rules": {"provenance": {"outputs": []}}}', "`provenance.run_records` must be a list"),
    ('{"schema": 1, "rules": {"archive": {"paths": []}, "archive": {"paths": []}}}', "stands there twice"), (b"\xff", "not text in UTF-8")])
def test_a_configuration_that_is_not_understood_fails(repository, judge, text, says):
    repository.write("ci/integrity.json", text)
    repository.commit()
    fails(judge(), "configuration: ci/integrity.json", says)


def test_a_rule_that_a_pull_request_takes_out_is_shown_and_passes(repository, judge, monkeypatch):
    repository.configure({"schema": 1, "rules": {"checksums": DEFAULT["rules"]["checksums"],
                                                 "provenance": {"outputs": ["results/**/tables/**"], "run_records": ["runs"]}}})
    repository.commit()
    passes(judge(), "warning: ci/integrity.json: the rule `archive` is taken out", "`provenance.outputs` no longer holds results/**/figures/**")
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    passes(judge(), "::warning file=ci/integrity.json,title=integrity configuration::the rule `archive` is taken out")
    repository.git("rm", "-q", "ci/integrity.json")
    repository.commit()
    assert judge()[1].count("::warning ") == 3


# --- what cannot be judged does not pass ---

def test_what_cannot_be_compared_is_not_passed(repository, judge, tmp_path):
    code, said = judge(base="refs/remotes/origin/nowhere")
    assert code == 2 and "could not be judged" in said
    assert judge("--head", "nowhere")[0] == 2
    fixtures.run(["git", "clone", "-q", "--depth", "1", "file://%s" % repository.remote, tmp_path / "shallow"], tmp_path)
    assert integrity.main(["--repository", str(tmp_path / "shallow"), "--base", "HEAD"]) == 2
    with pytest.raises(SystemExit) as why:
        judge(base=None)
    assert why.value.code == 2


def test_only_the_pull_request_s_own_changes_count(repository, judge):
    """`main` goes on meanwhile, with a table of its own: that is not this pull request's."""
    repository.write("src/a.py", "x")
    repository.commit()
    repository.git("switch", "-q", "main")
    repository.write(TABLE, "from another one")
    repository.commit()
    repository.git("switch", "-q", "work")
    passes(judge(), "provenance  0 files")
    repository.git("merge", "-q", "--no-edit", "main")
    passes(judge(), "provenance  0 files")


def test_what_is_judged_is_in_git_and_not_in_the_folder(repository, judge):
    repository.output()
    repository.write(TABLE, "half an edit")
    repository.write("ci/integrity.json", "{")
    passes(judge())


def test_a_file_s_name_starts_no_command_of_github_s(repository, judge, monkeypatch):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    repository.write("results/tables/a\n::warning::b,c:d.csv", "x")
    repository.commit()
    code, said = judge()
    assert code == 1 and "\n::warning::" not in said and "::error file=results/tables/a?%3A%3Awarning%3A%3Ab%2Cc%3Ad.csv," in said


def test_the_whole_of_a_project_can_be_judged_at_once(repository, judge):
    repository.write(TABLE, "old\n")
    repository.commit()
    repository.on_main()
    passes(judge(), "provenance  0 files")
    code, said = judge("--all", base=None)
    assert code == 1 and "provenance: " + TABLE in said and "archive     1 file, all in order" in said


@pytest.mark.parametrize("pattern, fit, other", [
    ("results/**/tables/**", ["results/tables/a", "results/x/y/tables/b/c"], ["results/x/tables", "my/results/tables/a"]),
    ("**/*.sha256", ["a.sha256", "b/c.sha256"], ["a.sha256/x"]), ("**/SHA256SUMS", ["SHA256SUMS", "a/b/SHA256SUMS"], ["XSHA256SUMS"]),
    ("archive", ["archive", "archive/a/b"], ["archives/a"]), ("a/*.md", ["a/b.md"], ["a/b/c.md"]), ("a?c", ["abc"], ["a/c", "ac"])])
def test_the_patterns(pattern, fit, other):
    assert [path for path in fit if not integrity.matches(path, [pattern])] == []
    assert [path for path in other if integrity.matches(path, [pattern])] == []


# --- what vouches for an output, where the output itself is what it was ---

ONE, TWO, SIDE = "results/s1/tables/a.csv", "results/s1/tables/b.csv", ".provenance.json"


def before_the_request(repository, *legacy):
    for path in legacy:
        repository.write(path, "x of %s\n" % path)
    repository.commit("what was there")
    repository.on_main()


def moved(repository, *pairs):
    for old, new in pairs:
        repository.git("mv", old, new)
    repository.commit()


def test_a_provenance_file_that_is_moved_to_an_output_is_judged_with_it(repository, judge):
    repository.output(ONE)
    repository.git("rm", "-q", ONE)
    before_the_request(repository, TWO)
    moved(repository, (ONE + SIDE, TWO + SIDE))
    fails(judge(), TWO + ": it is not the file that b.csv.provenance.json describes")


def test_so_is_one_that_comes_from_elsewhere_and_means_another(repository, judge):
    repository.write("notes/x" + SIDE, json.dumps({"output": "other.csv"}))
    before_the_request(repository, TWO)
    moved(repository, ("notes/x" + SIDE, TWO + SIDE))
    fails(judge(), "b.csv.provenance.json is the provenance of another output: other.csv")


def test_an_output_that_leaves_its_provenance_behind_is_judged(repository, judge):
    repository.output(ONE)
    before_the_request(repository)
    moved(repository, (ONE, TWO))
    fails(judge(), TWO + ": it has no provenance file beside it")


def test_both_renamed_together_pass(repository, judge):
    repository.output(ONE)
    before_the_request(repository)
    moved(repository, (ONE, TWO), (ONE + SIDE, TWO + SIDE))
    passes(judge(), "provenance  0 files")


def test_also_where_the_provenance_is_from_before_the_checksums(repository, judge):
    repository.write(ONE + SIDE, json.dumps({"script": "gone.py"}))
    before_the_request(repository, ONE)
    moved(repository, (ONE, TWO), (ONE + SIDE, TWO + SIDE))
    passes(judge(), "provenance  0 files")


def test_unless_the_provenance_still_names_the_old_one(repository, judge):
    repository.output(ONE, output="a.csv")
    before_the_request(repository)
    moved(repository, (ONE, TWO), (ONE + SIDE, TWO + SIDE))
    fails(judge(), "b.csv.provenance.json is the provenance of another output: a.csv")


def test_an_output_without_provenance_that_is_renamed_passes_as_it_was(repository, judge):
    before_the_request(repository, ONE)
    moved(repository, (ONE, TWO))
    passes(judge(), "provenance  0 files")


def test_a_second_output_that_the_same_provenance_would_fit_is_seen(repository, judge):
    repository.output(ONE, beside="results/s1/tables/a" + SIDE)
    before_the_request(repository, "results/s1/figures/a.png")
    moved(repository, ("results/s1/figures/a.png", "results/s1/tables/a.png"))
    fails(judge(), ONE + ": a.provenance.json fits 2 outputs")


def as_a_link(repository, path):
    import os
    target = (repository.root / path).read_text()
    (repository.root / path).unlink()
    os.symlink(target, repository.root / path)


def test_a_file_that_becomes_a_link_of_the_same_bytes_is_judged(repository, judge):
    repository.write(ONE, "README.md")
    repository.write("data/SHA256SUMS", "x")
    before_the_request(repository)
    as_a_link(repository, ONE)
    as_a_link(repository, "data/SHA256SUMS")
    repository.commit()
    fails(judge(), "provenance: %s: it is no regular file" % ONE, "checksums: data/SHA256SUMS: it is no regular file")


def test_a_changed_permission_is_no_change(repository, judge):
    before_the_request(repository, ONE)
    (repository.root / ONE).chmod(0o755)
    repository.commit()
    passes(judge(), "provenance  0 files")


# --- what a list is for ---

@pytest.mark.parametrize("name", ["config.yaml", "./config.yaml"])
def test_a_bare_name_in_a_list_is_a_file_beside_it_and_none_at_the_top(repository, judge, name):
    repository.write("config.yaml", "the project's\n")
    before_the_request(repository)
    repository.write("runs/r-1/SHA256SUMS", "%s  %s\n" % (sha("the run's own"), name))
    repository.commit()
    passes(judge(), "%s is declared, not verified" % name)


@pytest.mark.parametrize("name", ["runs/r-1/a.txt", "./runs/r-1/a.txt"])
def test_a_name_with_a_folder_is_looked_for_from_the_top_too(repository, judge, name):
    repository.write("runs/r-1/a.txt", "a")
    before_the_request(repository)
    repository.write("lists/all.sha256", "%s  %s\n" % (sha("b"), name))
    repository.commit()
    fails(judge(), "runs/r-1/a.txt has another checksum")


def test_a_list_is_not_judged_again_when_a_file_of_it_changes_or_it_is_moved(repository, judge):
    repository.write("data/x.bin", "one")
    repository.write("data/SHA256SUMS", sha("one") + "  x.bin\n")
    before_the_request(repository)
    repository.write("data/x.bin", "two")
    repository.git("mv", "data/SHA256SUMS", "README.sha256")
    repository.commit()
    passes(judge(), "checksums   0 files")


def test_what_must_stay_is_kept_by_the_archive_with_its_line_rewritten_or_not(repository, judge):
    repository.configure({"schema": 1, "rules": {"checksums": {"manifests": ["**/SHA256SUMS"]}, "archive": {"paths": ["runs/**/metrics.json"]}}})
    repository.write("runs/r-1/metrics.json", "0.71")
    repository.write("runs/r-1/SHA256SUMS", sha("0.71") + "  metrics.json\n")
    before_the_request(repository)
    repository.write("runs/r-2/metrics.json", "0.5")
    repository.commit()
    passes(judge())
    repository.write("runs/r-1/metrics.json", "0.93")
    repository.write("runs/r-1/SHA256SUMS", sha("0.93") + "  metrics.json\n")
    repository.commit()
    fails(judge(), "archive: runs/r-1/metrics.json")


# --- it is the project's, and stands alone ---

def test_the_script_needs_nothing_of_the_team_and_no_package():
    import ast
    source = SCRIPT.read_text(encoding="utf-8")
    nodes = list(ast.walk(ast.parse(source, feature_version=(3, 9))))
    names = {alias.name for node in nodes if isinstance(node, ast.Import) for alias in node.names}
    taken_from = {node.module or "." for node in nodes if isinstance(node, ast.ImportFrom)}
    assert "collections" in taken_from, "both forms of an import are looked at"
    assert {name.split(".")[0] for name in names | taken_from} <= set(sys.stdlib_module_names)
    for word in (".claude", "team/", "teamlib", "eet"):
        assert word not in source, word


def test_the_script_runs_as_the_workflow_calls_it(repository):
    repository.write("ci/integrity.py", SCRIPT.read_bytes())
    repository.commit()
    step = yaml.safe_load(WORKFLOW.read_text())["jobs"]["project-integrity"]["steps"][-1]
    repository.git("update-ref", "refs/remotes/origin/main", "main")
    done = subprocess.run(["bash", "-c", step["run"]], cwd=repository.root, capture_output=True, text=True,
                          env=dict(fixtures.clean_environment(), BASE_REF="main"))
    assert done.returncode == 0 and "nothing is wrong" in done.stdout, done.stdout + done.stderr


# --- the workflow ---

def test_the_workflow_keeps_what_earlier_faults_taught():
    data = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    on = data[True]  # YAML 1.1 reads the key `on` so
    assert on["pull_request"] == {"types": ["opened", "synchronize", "reopened", "ready_for_review"]}, "no `edited`, and no filter of paths"
    assert on["push"] == {"branches": ["main"]}
    assert data["permissions"] == {"contents": "read"}
    jobs = data["jobs"]
    assert {key: job["name"] for key, job in jobs.items()} == {"project-tests": "project-tests", "project-integrity": "project-integrity"}
    assert jobs["project-tests"]["runs-on"] == "${{ vars.PROJECT_CI_RUNNER || 'ubuntu-latest' }}"
    assert jobs["project-integrity"]["runs-on"] == "${{ vars.PROJECT_CI_LIGHT_RUNNER || vars.PROJECT_CI_RUNNER || 'ubuntu-latest' }}"
    assert "if" not in jobs["project-tests"], "a job that skips itself is reported as passed"
    assert jobs["project-integrity"]["if"] == "github.event_name == 'pull_request'"
    checkout = jobs["project-integrity"]["steps"][0]["with"]
    assert checkout["fetch-depth"] == 0 and checkout["ref"] == "${{ github.event.pull_request.head.sha }}"


def test_a_deferred_draft_and_a_missing_test_command_fail():
    steps = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["project-tests"]["steps"]
    assert steps[0]["if"] == "github.event.pull_request.draft && env.DEFER_TESTS_ON_DRAFTS == 'true'"
    for step in (steps[0], steps[-1]):
        assert subprocess.run(["bash", "-e", "-c", step["run"]], capture_output=True).returncode == 1


def test_the_default_configuration_is_the_one_that_was_decided():
    assert DEFAULT == {"schema": 1, "rules": {
        "provenance": {"outputs": ["results/**/tables/**", "results/**/figures/**"], "run_records": ["runs"]},
        "checksums": {"manifests": ["**/SHA256SUMS", "**/*.sha256"]}, "archive": {"paths": ["archive/**"]}}}
