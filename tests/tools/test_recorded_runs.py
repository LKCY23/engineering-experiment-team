"""The index of the runs that have a record, which check 6 of the project asks (tools/check.py, `recorded_runs`)."""
import json
import os
import shutil
import sys
from pathlib import Path

import pytest

import _sound
import spec

sys.path.insert(0, str(spec.ROOT / "tools"))
import check  # noqa: E402

SUM = "a" * 64
LINES = ["r-1/metrics.json", "./r-2/metrics.json", "*r-3.json", "runs/r-4/metrics.json", "./runs/r-5/metrics.json", "*runs/r-6.eval.json",
         "*./runs/r-7/a/b.csv", "r-8.tar.gz", ".hidden/x", "/elsewhere/r-9/x", "runs/runs/r-10", "r-11 with a space/x", "S6-T14_safe-rl_0.json"]
ENTRIES = ["r-20.json", "r-21/metrics.json", "r-22.eval.json", ".gitkeep", "sub/list.sha256"]
STEMS = ["r-%d" % number for number in range(1, 23)] + ["", ".", "r", "r-", "runs", "sub", "list", "elsewhere", "metrics", "metrics.json", "space/x",
                                                       "hidden", ".hidden", ".gitkeep", "SHA256SUMS", "S6-T14", "S6-T14_safe-rl_0", "T1", "absent"]
IDS = [stem + ending for stem in STEMS for ending in ("", ".", ".json", ".eval", ".eval.json", ".tar", ".tar.gz", ".sha256", "/metrics.json")]
IDS += ["./r-1", "*r-1", "runs/r-4", "./runs/r-4", "*runs/r-6", "R-1"]


def one_by_one(project, run_id):
    """What 0.27.0 did for each run: it read the folder and every list again. The index answers as this does."""
    runs = check.folder_of(project, "runs")
    if runs is None or not runs.is_dir():
        return False
    names = [path.name for path in runs.iterdir() if path.name != "SHA256SUMS" and not path.name.endswith(".sha256")]
    runs_prefix = project.pmap.path("runs").strip("/") + "/"
    for sums in [runs / "SHA256SUMS"] + sorted(runs.glob("*.sha256")):
        if not sums.is_file():
            continue
        for line in sums.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            entry = line.split()[-1].lstrip("*")
            if entry.startswith("./"):
                entry = entry[2:]
            if runs_prefix != "/" and entry.startswith(runs_prefix):
                entry = entry[len(runs_prefix):]
            names.append(entry.split("/", 1)[0])
    return any(name == run_id or name.startswith(run_id + ".") for name in names)


def agrees(project):
    """The ids that have a record, once the index and the old way were asked for every id."""
    asked = check.Project(project.root)
    found = {run_id for run_id in IDS if check.run_exists(asked, run_id)}
    assert found == {run_id for run_id in IDS if one_by_one(asked, run_id)}
    return found


@pytest.fixture
def empty(project):
    shutil.rmtree(project.root / "runs", ignore_errors=True)
    return project


@pytest.fixture
def reads(monkeypatch):
    """The names of the lists that were read as text, and `runs` for each time that folder was listed."""
    seen, read, listed = [], check.teamlib.read_text, Path.iterdir

    def read_text(path):
        if str(path).endswith((".sha256", "SHA256SUMS")):
            seen.append(Path(path).name)
        return read(path)

    def iterdir(folder):
        if folder.name == "runs":
            seen.append("runs")
        return listed(folder)

    monkeypatch.setattr(check.teamlib, "read_text", read_text)
    monkeypatch.setattr(Path, "iterdir", iterdir)
    return seen


@pytest.mark.parametrize("name", ["SHA256SUMS", "T1.sha256"])
def test_a_list_names_the_same_runs_as_before(empty, name):
    empty.write("runs/" + name, "\n".join("%s  %s" % (SUM, line) for line in LINES) + "\n\n   \nr-12\n")
    found = agrees(empty)
    assert {"r-1", "r-2", "r-3", "r-3.json", "r-4", "r-5", "r-6", "r-6.eval", "r-6.eval.json", "r-7", "r-8", "r-8.tar", "r-12", "S6-T14_safe-rl_0"} <= found
    assert not found & {"r-9", "r-10", "r-11", "r-", "r-1.json", "r-6.json", "S6-T14", "T1", "T1.sha256", "SHA256SUMS", "metrics", "absent", "runs/r-4"}


def test_a_file_or_a_folder_names_the_same_runs_as_before(empty):
    for entry in ENTRIES:
        empty.write("runs/" + entry, "%s  r-1/x\n" % SUM)
    found = agrees(empty)
    assert {"r-20", "r-20.json", "r-21", "r-22", "r-22.eval", "sub"} <= found and not found & {"r-1", "r-2", "list", "r-21.json", "metrics"}


def test_a_folder_and_several_lists_together(empty):
    empty.write("runs/r-20.json", "{}")
    empty.write("runs/SHA256SUMS", "%s  r-1/x\n" % SUM)
    empty.write("runs/A.sha256", "%s  r-2/x\n" % SUM)
    empty.write("runs/B.sha256", "%s  runs/r-3/x\n" % SUM)
    (empty.root / "runs/C.sha256").mkdir()
    assert {"r-1", "r-2", "r-3", "r-20"} <= agrees(empty)


def test_without_runs_no_run_has_a_record(empty):
    assert agrees(empty) == set()
    empty.write("runs", "a file, and no folder")
    assert agrees(empty) == set()


def test_a_map_that_names_no_runs(empty):
    empty.write("runs/r-1.json", "{}")
    asked = check.Project(empty.root)
    del asked.pmap.data["paths"]["runs"]
    assert not check.run_exists(asked, "r-1") and not one_by_one(asked, "r-1")


def test_the_lists_are_read_once_for_a_project(empty, reads):
    empty.write("runs/SHA256SUMS", "%s  r-1/x\n" % SUM)
    empty.write("runs/A.sha256", "%s  r-2/x\n" % SUM)
    asked = check.Project(empty.root)
    assert reads == [], "a command that asks for no run reads no list"
    answers = [check.run_exists(asked, run_id) for run_id in ("r-1", "r-2", "absent") * 50]
    assert answers == [True, True, False] * 50 and sorted(reads) == ["A.sha256", "SHA256SUMS", "runs"]
    empty.write("runs/A.sha256", "%s  r-3/x\n" % SUM)
    assert check.run_exists(check.Project(empty.root), "r-3"), "the next command reads them again"


def test_no_runs_is_read_once_too(empty, reads):
    (empty.root / "runs").mkdir()
    asked = check.Project(empty.root)
    assert not any(check.run_exists(asked, run_id) for run_id in ("r-1", "r-2", "r-3")) and reads == ["runs"]


def test_check_6_reads_the_lists_once_for_all_tables(tmp_path, reads):
    from fixtures import Project
    sound = _sound.build(Project(tmp_path))
    sound.write("runs/T1.sha256", "".join("%s  runs/r-%d/x\n" % (SUM, number) for number in range(30)))
    provenance = dict(json.loads(_sound.PROVENANCE), runs=["r-%d" % number for number in range(31)])
    for table in "abcd":
        sound.write("results/stage-1/tables/%s.csv" % table, "x\n")
        sound.write("results/stage-1/tables/%s.csv.provenance.json" % table, json.dumps(provenance))
    asked, report = check.Project(sound.root), check.Report("", [(6, "")])
    for _ in range(2):
        check.check_provenance(asked, report)
    assert report.failures[6] == ["results/stage-1/tables/%s.csv.provenance.json names the run r-30, which has no record" % table for table in "abcd"] * 2
    assert sorted(reads) == ["SHA256SUMS", "T1.sha256", "runs"]


def test_a_list_that_is_no_text_is_said_for_each_run_and_read_once(empty, reads):
    (empty.root / "runs").mkdir()
    (empty.root / "runs/T1.sha256").write_bytes(b"\xff\xfe")
    empty.write("tools/t.py", "")
    empty.write("results/stage-1/tables/a.csv", "x\n")
    empty.write("results/stage-1/tables/a.csv.provenance.json", json.dumps({"script": "tools/t.py", "commit": "1", "runs": ["r-1", "r-2"]}))
    asked = check.Project(empty.root)
    faults, _ = check.provenance_faults(asked, empty.root / "results/stage-1/tables/a.csv")
    assert faults == ["%s is not text in UTF-8, so it cannot be judged" % os.path.join(asked.root, "runs/T1.sha256")] * 2
    assert reads == ["runs", "T1.sha256"]
