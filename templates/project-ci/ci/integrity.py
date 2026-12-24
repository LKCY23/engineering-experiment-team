#!/usr/bin/env python3
"""Checks what a pull request adds or changes among a project's results, checksums and archive.

    python3 ci/integrity.py --base <commit or branch> [--head HEAD] [--data-root <folder>]

It is the project's own file. It needs git and Python 3.9 or later, and reads one configuration, `ci/integrity.json`. Three
rules can stand there under `rules`. A rule that is not there is not checked.

  provenance   `outputs`, `run_records`   Each output has a file beside it, `<file>.provenance.json` or `<stem>.provenance.json`,
                                          with `script`, `commit`, `runs`, `output_sha256` and `script_sha256`. The commit exists
                                          and lies before the head; the script has its checksum at that commit and at the head;
                                          the output has its own; each run has a record in a folder of `run_records`. Other keys
                                          are allowed. `source_pr` names the pull request that keeps a commit which a squash
                                          merge left out. Where a stem fits several outputs, `output` names the one.
  checksums    `manifests`                Each new line is a SHA-256 checksum and a file's name, as `sha256sum` writes them. A
                                          file that is in git is hashed again. Another one is "declared, not verified": with
                                          --data-root the files in that folder are hashed as well, and all of them must be there.
  archive      `paths`                    A file there is never changed, moved or deleted. Files may be added.

Only what lies between the base and the head counts. An untouched file passes as it is, and so does one that is only renamed. An
output is judged again where the provenance that applies to it is no longer the one it had.

A path pattern: `*` is any text in one name, `?` one character of it, `**` any number of folders. A pattern without any of them
is that file, or everything in that folder.

Everything is read from git, at the head, and never from the working folder. Exit codes: 0 nothing is wrong; 1 something is, or
the configuration cannot be read; 2 it could not be judged.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from collections import Counter

SCHEMA = 1
RULES = {"provenance": ("outputs", "run_records"), "checksums": ("manifests",), "archive": ("paths",)}
ENDING = ".provenance.json"
LFS = b"version https://git-lfs.github.com/spec/v1\n"
FILES = ("100644", "100755")  # the modes of a regular file in git: a link and a submodule have others
EMPTY_TREE = {40: "4b825dc642cb6eb9a060e54bf8d69288fbee4904", 64: "6ef19b41225c5369f1c104d45d8d85efa9b057b53b14b4b9b939dd74decc5321"}


class CannotJudge(Exception):
    """Something is missing that the check needs. It never passes on that."""


class BadConfiguration(Exception):
    """The configuration says something that nobody meant."""


# ---------------------------------------------------------------------------
# git


class Git:
    def __init__(self, folder):
        self.folder = folder

    def run(self, *arguments, check=True):
        try:
            done = subprocess.run(["git", "-C", self.folder, "-c", "core.quotePath=false", *arguments], capture_output=True)
        except OSError as error:
            raise CannotJudge("git could not be run: %s" % error)
        if check and done.returncode != 0:
            raise CannotJudge("git %s: %s" % (arguments[0], done.stderr.decode("utf-8", "replace").strip()))
        return done

    def text(self, *arguments):
        return self.run(*arguments).stdout.decode("utf-8", "surrogateescape").strip()

    def commit(self, name):
        if name.startswith("-"):
            return None
        done = self.run("rev-parse", "--verify", "--quiet", name + "^{commit}", check=False)
        return done.stdout.decode().strip() if done.returncode == 0 else None

    def files(self, commit):
        """Every file of a commit: its path mapped to (mode, object)."""
        found = {}
        for entry in self.run("ls-tree", "-r", "-z", "--full-tree", commit).stdout.split(b"\0"):
            if entry:
                facts, _, path = entry.partition(b"\t")
                mode, _, name = facts.split()
                found[path.decode("utf-8", "surrogateescape")] = (mode.decode(), name.decode())
        return found

    def blob(self, name):
        return self.run("cat-file", "blob", name).stdout

    def before(self, one, other):
        return self.run("merge-base", "--is-ancestor", one, other, check=False).returncode == 0


class Change:
    """One file between the base and the head: what it was (None where it was not there) and what it is (None where it is gone)."""

    def __init__(self, status, old, new, old_object, new_object, old_mode, new_mode):
        self.status, self.old, self.new = status, old, new
        self.old_object, self.new_object, self.old_mode, self.new_mode = old_object, new_object, old_mode, new_mode

    @property
    def stays(self):
        """Whether the content is what it was, and still that of a file: a link holds the name it leads to, which can read the same."""
        return self.old_object == self.new_object and (self.old_mode in FILES) == (self.new_mode in FILES)

    @property
    def only_renamed(self):
        return self.status == "R" and self.stays


def changes(git, base, head):
    """What lies between two commits. Only a rename that changes nothing counts as one: any other is a file gone and a file new."""
    fields = git.run("diff", "--raw", "-z", "--no-abbrev", "--find-renames=100%", "--no-ext-diff", "--ignore-submodules=none", base, head).stdout.split(b"\0")
    found, index = [], 0
    while index < len(fields) and fields[index]:
        old_mode, new_mode, old_object, new_object, status = fields[index].decode().lstrip(":").split()
        path = fields[index + 1].decode("utf-8", "surrogateescape")
        index += 2
        old = new = path
        if status[0] in "RC":
            new = fields[index].decode("utf-8", "surrogateescape")
            index += 1
        found.append(Change(status[0], None if status[0] in "AC" else old, None if status[0] == "D" else new,
                            old_object, new_object, old_mode, new_mode))
    return found


# ---------------------------------------------------------------------------
# the configuration


def without_doubles(pairs):
    found = {}
    for key, value in pairs:
        if key in found:
            raise BadConfiguration("the key %r stands there twice" % key)
        found[key] = value
    return found


def pattern_problem(pattern):
    if not isinstance(pattern, str) or not pattern.strip() or pattern != pattern.strip():
        return "is no path pattern"
    parts = pattern.rstrip("/").split("/")
    if pattern.startswith("/") or "" in parts or "." in parts or ".." in parts or "\\" in pattern:
        return "is no path from the top of the repository"
    if any("**" in part and part != "**" for part in parts):
        return "holds `**` beside other text: it stands alone between two `/`"
    if any(char in pattern for char in "[]{}"):
        return "holds a bracket, which means nothing here"
    return None


def configuration(text):
    """The rules of a configuration. Whatever is not understood is refused: a typing error must not turn a rule off."""
    try:
        data = json.loads(text, object_pairs_hook=without_doubles)
    except ValueError as error:
        raise BadConfiguration("it is not valid JSON: %s" % error)
    if not isinstance(data, dict):
        raise BadConfiguration("it is not an object")
    unknown = sorted(set(data) - {"schema", "rules"})
    if unknown:
        raise BadConfiguration("unknown key: %s" % ", ".join(unknown))
    if type(data.get("schema")) is not int or data["schema"] != SCHEMA:
        raise BadConfiguration("`schema` must be %d" % SCHEMA)
    rules = data.get("rules", {})
    if not isinstance(rules, dict):
        raise BadConfiguration("`rules` must be an object")
    for name, rule in rules.items():
        if name not in RULES:
            raise BadConfiguration("unknown rule: %s. The rules are %s" % (name, ", ".join(RULES)))
        if not isinstance(rule, dict):
            raise BadConfiguration("the rule `%s` must be an object" % name)
        unknown = sorted(set(rule) - set(RULES[name]))
        if unknown:
            raise BadConfiguration("unknown key in `%s`: %s" % (name, ", ".join(unknown)))
        for key in RULES[name]:
            if not isinstance(rule.get(key), list):
                raise BadConfiguration("`%s.%s` must be a list of path patterns" % (name, key))
            for pattern in rule[key]:
                why = pattern_problem(pattern)
                if why:
                    raise BadConfiguration("`%s.%s`: %r %s" % (name, key, pattern, why))
    return rules


def taken_out(before, now):
    """What a pull request takes out of the configuration: whole rules, and patterns of a rule that stays."""
    said = []
    for name, rule in before.items():
        if name not in now:
            said.append("the rule `%s` is taken out: it is not checked any more" % name)
            continue
        for key in RULES[name]:
            gone = [pattern for pattern in rule[key] if pattern not in now[name][key]]
            if gone:
                said.append("`%s.%s` no longer holds %s" % (name, key, ", ".join(gone)))
    return said


_compiled = {}


def matches(path, patterns):
    for pattern in patterns:
        if pattern not in _compiled:
            text = pattern.rstrip("/")
            out = []
            for index, part in enumerate(text.split("/")):
                last = index == text.count("/")
                if part == "**":
                    out.append(".+" if last else "(?:[^/]+/)*")
                else:
                    out.append("".join("[^/]*" if char == "*" else "[^/]" if char == "?" else re.escape(char) for char in part) + ("" if last else "/"))
            plain = not any(char in text for char in "*?")
            _compiled[pattern] = re.compile("".join(out) + ("(?:/.*)?" if plain else ""), re.S)
        if _compiled[pattern].fullmatch(path):
            return True
    return False


# ---------------------------------------------------------------------------
# what is said


class Report:
    def __init__(self):
        self.problems, self.warnings, self.notes, self.counts = [], [], [], {}

    def fail(self, rule, path, text):
        self.problems.append((rule, path, text))


def plain(text):
    """A text that stays on its line and starts no command of GitHub's, whatever a file's name holds."""
    return "".join(char if char.isprintable() else "?" for char in str(text))


def annotation(kind, rule, path, text):
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return None

    def escaped(value, also=""):
        value = plain(value).replace("%", "%25")
        for char in also:
            value = value.replace(char, "%%%02X" % ord(char))
        return value
    where = "file=%s," % escaped(path, ":,") if path else ""
    return "::%s %stitle=integrity %s::%s" % (kind, where, escaped(rule, ":,"), escaped(text))


# ---------------------------------------------------------------------------
# the three rules


HASH = re.compile(r"(?:sha256:)?([0-9a-fA-F]{64})")


def checksum_of(value):
    """The checksum that a field holds, or None where it holds none: nothing but zeros is none."""
    match = HASH.fullmatch(value) if isinstance(value, str) else None
    found = match.group(1).lower() if match else None
    return None if found is None or not found.strip("0") else found


class Tree:
    """The files of the head, and what the rules ask of them."""

    def __init__(self, git, head):
        self.git, self.head, self.files = git, head, git.files(head)
        self.in_folder = {}
        for path in self.files:
            self.in_folder.setdefault(os.path.dirname(path), []).append(path)

    def regular(self, path):
        return self.files.get(path, ("",))[0] in FILES

    def checksum(self, path):
        """Of a file's content. A file that git keeps by LFS is a pointer, which holds the checksum of the content."""
        content = self.git.blob(self.files[path][1])
        if content.startswith(LFS):
            match = re.search(rb"^oid sha256:([0-9a-f]{64})$", content, re.M)
            if match:
                return match.group(1).decode()
        return hashlib.sha256(content).hexdigest()


def is_output(path, patterns):
    name = path.rsplit("/", 1)[-1]
    return matches(path, patterns) and not name.endswith(ENDING) and not name.startswith(".")


def beside(path, name):
    folder = os.path.dirname(path)
    return folder + "/" + name if folder else name


def names_of_provenance(path):
    """Where the provenance of an output may lie: under its whole name, which wins, and under its name without the ending."""
    name = path.rsplit("/", 1)[-1]
    exact, stem = beside(path, name + ENDING), beside(path, os.path.splitext(name)[0] + ENDING)
    return exact, stem


def sharers(tree, stem, patterns):
    """The outputs that a provenance file may mean: those it fits, without the ones that have a file under their whole name."""
    found = []
    for path in tree.in_folder.get(os.path.dirname(stem), []):
        exact, short = names_of_provenance(path)
        if is_output(path, patterns) and (exact == stem or short == stem and exact not in tree.files):
            found.append(path)
    return sorted(found)


def outputs_of(tree, provenance, patterns):
    """The outputs whose provenance a file is, or was."""
    return [path for path in tree.in_folder.get(os.path.dirname(provenance), []) if is_output(path, patterns)
            and provenance in names_of_provenance(path) and (names_of_provenance(path)[0] == provenance or names_of_provenance(path)[0] not in tree.files)]


class Runs:
    """The runs that have a record: a file or folder of their name, or a line in a list of checksums."""

    def __init__(self, tree, folders):
        self.names, folders = set(), [folder[:-3] if folder.endswith("/**") else folder for folder in folders]
        for path in tree.files:
            parts = path.split("/")
            for index in range(1, len(parts)):
                if not matches("/".join(parts[:index]), folders):
                    continue
                name = parts[index]
                if index == len(parts) - 1 and (name == "SHA256SUMS" or name.endswith(".sha256")):
                    if tree.regular(path):
                        self.from_a_list(tree.git.blob(tree.files[path][1]).decode("utf-8", "replace"), "/".join(parts[:index]) + "/")
                else:
                    self.names.add(name)
                break

    def from_a_list(self, text, folder):
        for line in text.splitlines():
            entry = manifest_line(line)
            if entry:
                name = entry[1][2:] if entry[1].startswith("./") else entry[1]
                self.names.add((name[len(folder):] if name.startswith(folder) else name).split("/", 1)[0])

    def has(self, run):
        return any(name == run or name.startswith(run + ".") for name in self.names)


def provenance_of(tree, path):
    """The provenance file of an output, by its name alone, or None."""
    return next((name for name in names_of_provenance(path) if name in tree.files), None)


def means_another(tree, path, where, data, patterns):
    """Why a provenance file, by what it says, is not that of an output beside which it lies; or None."""
    name, named = where.rsplit("/", 1)[-1], data.get("output")
    if named is not None:
        return None if isinstance(named, str) and os.path.normpath(named) in (path, path.rsplit("/", 1)[-1]) else \
            "%s is the provenance of another output: %s" % (name, named)
    several = sharers(tree, where, patterns) if where != names_of_provenance(path)[0] else ()
    return "%s fits %d outputs (%s), and names none under `output`" % (
        name, len(several), ", ".join(one.rsplit("/", 1)[-1] for one in several)) if len(several) > 1 else None


def read_provenance(git, tree, where):
    """What a provenance file says: an object, or whatever else stands there. ValueError where it is no JSON."""
    return json.loads(git.blob(tree.files[where][1]).decode("utf-8")) if tree.regular(where) else None


def stands(git, tree, path, patterns):
    """What an output is and what vouches for it: its content, the provenance file's, and whether that one means it."""
    where = provenance_of(tree, path)
    if where is None:
        return tree.files[path][1], tree.regular(path), None, None, None
    try:
        data = read_provenance(git, tree, where)
    except ValueError:
        data = None
    return (tree.files[path][1], tree.regular(path), tree.files[where][1], tree.regular(where),
            not isinstance(data, dict) or means_another(tree, path, where, data, patterns) is None)


def provenance_rule(git, tree, before, found, rule, report, remote):
    """`before` is the tree of the base. An output is judged where it is new, or where it or what vouches for it changed. One that was
    there without provenance stays as it is, and so does one that is renamed together with its provenance."""
    patterns, near, came_from = rule["outputs"], set(), {}
    for change in found:
        if change.new and is_output(change.new, patterns):
            near.add(change.new)
            came_from[change.new] = change.old
            stem = names_of_provenance(change.new)[1]
            if change.old != change.new and stem in tree.files:  # one file more that the provenance beside it may mean
                near.update(sharers(tree, stem, patterns))
        for path in {change.old, change.new} - {None}:
            if path.endswith(ENDING):
                near.update(outputs_of(tree, path, patterns))
    asked = set()
    for path in near:
        old = came_from.get(path, path)
        if old is None or old not in before.files or not is_output(old, patterns) or \
                stands(git, before, old, patterns) != stands(git, tree, path, patterns):
            asked.add(path)
    report.counts["provenance"] = len(asked)
    runs = Runs(tree, rule["run_records"]) if asked else None
    for path in sorted(asked):
        for problem in provenance_problems(git, tree, path, rule["outputs"], runs, remote):
            report.fail("provenance", path, problem)


def provenance_problems(git, tree, path, patterns, runs, remote):
    if not tree.regular(path):
        return ["it is no regular file, so nothing vouches for what it shows"]
    where = provenance_of(tree, path)
    if where is None:
        return ["it has no provenance file beside it: %s" % names_of_provenance(path)[0].rsplit("/", 1)[-1]]
    name = where.rsplit("/", 1)[-1]
    try:
        data = read_provenance(git, tree, where)
    except ValueError as error:
        return ["%s is not valid JSON: %s" % (name, error)]
    if not isinstance(data, dict):
        return ["%s is not an object" % name]
    why = means_another(tree, path, where, data, patterns)
    if why:
        return [why]
    problems = []
    expected = checksum_of(data.get("output_sha256"))
    if expected is None:
        problems.append("%s holds no checksum under `output_sha256`" % name)
    elif tree.checksum(path) != expected:
        problems.append("it is not the file that %s describes: its checksum is another one than `output_sha256`" % name)
    problems += ["%s: %s" % (name, why) for why in script_problems(git, tree, data, remote)]
    listed = data.get("runs")
    if not isinstance(listed, list) or not listed or not all(isinstance(run, str) and run.strip() for run in listed):
        problems.append("%s names no run under `runs`" % name)
    else:
        problems += ["%s: the run %s has no record" % (name, run) for run in listed if not runs.has(run)]
    return problems


def script_problems(git, tree, data, remote):
    script, named, expected = data.get("script"), data.get("commit"), checksum_of(data.get("script_sha256"))
    problems = []
    if not isinstance(script, str) or not script.strip():
        problems.append("it names no `script`")
        script = None
    if expected is None:
        problems.append("it holds no checksum under `script_sha256`")
    commit, why = commit_problem(git, tree.head, named, data.get("source_pr"), remote)
    if why:
        problems.append(why)
    if script is None or expected is None:
        return problems
    script = os.path.normpath(script)
    if not tree.regular(script):
        problems.append("the script %s is not in this pull request's head" % script)
    elif tree.checksum(script) != expected:
        problems.append("the script %s is not the one that made the output: it has another checksum now than `script_sha256`" % script)
    if commit:
        done = git.run("ls-tree", "-z", "--full-tree", commit, "--", ":(literal)" + script, check=False).stdout.split(b"\0")[0]
        mode = done.split()[0].decode() if done else ""
        if mode not in FILES:
            problems.append("the script %s is not there at the commit %s" % (script, named))
        elif hashlib.sha256(git.blob(done.split()[2].decode())).hexdigest() != expected:
            problems.append("the script %s has another checksum at the commit %s than `script_sha256`" % (script, named))
    return problems


def commit_problem(git, head, named, source, remote):
    """(the commit, None), or (None, why): it exists, and lies before the head or in the pull request that is named for it."""
    if not isinstance(named, str) or not re.fullmatch(r"[0-9a-fA-F]{7,64}", named):
        return None, "it names no `commit`"
    if source is not None and (type(source) is not int or source < 1):
        return None, "`source_pr` is no number of a pull request"
    commit = git.commit(named)
    commit = commit if commit and commit.startswith(named.lower()) else None
    if commit and git.before(commit, head):
        return commit, None
    if source is None:
        return None, ("the commit %s %s. Where a squash merge left it out, name its pull request under `source_pr`"
                      % (named, "is not part of this branch's history" if commit else "does not exist"))
    ref = "refs/pull/%d/head" % source
    listed = git.run("ls-remote", remote, ref, check=False).stdout.decode("utf-8", "replace").split()
    if not listed:
        return None, "the pull request %d, which `source_pr` names, could not be found at %s" % (source, remote)
    git.run("fetch", "--quiet", "--no-tags", "--no-write-fetch-head", remote, ref, check=False)
    commit = git.commit(named)
    if commit and commit.startswith(named.lower()) and git.commit(listed[0]) and git.before(commit, listed[0]):
        return commit, None
    return None, "the commit %s is not part of the pull request %d, which `source_pr` names" % (named, source)


def manifest_line(line):
    """(the checksum, the file's name) of a line of a manifest, or None where it is no such line."""
    escaped = line.startswith("\\")
    match = re.fullmatch(r"([0-9a-fA-F]{64}) [ *](.+)", line[1:] if escaped else line)
    if match:
        name = match.group(2)
        if escaped:
            name = re.sub(r"\\([\\nr])", lambda found: {"\\": "\\", "n": "\n", "r": "\r"}[found.group(1)], name)
        return match.group(1).lower(), name
    match = re.fullmatch(r"SHA256 \((.+)\) = ([0-9a-fA-F]{64})", line)
    return (match.group(2).lower(), match.group(1)) if match else None


def lines_of(content):
    return [line.rstrip("\r") for line in content.decode("utf-8", "surrogateescape").split("\n") if line.strip() and not line.startswith("#")]


def checksums_rule(git, tree, found, rule, report, data_root):
    declared = verified = files = 0
    for change in found:
        if not change.new or not matches(change.new, rule["manifests"]) or change.stays and not (
                change.only_renamed and not matches(change.old, rule["manifests"])):
            continue
        files += 1
        if not tree.regular(change.new):
            report.fail("checksums", change.new, "it is no regular file")
            continue
        now = Counter(lines_of(git.blob(tree.files[change.new][1])))
        if change.old and matches(change.old, rule["manifests"]) and change.old_mode in FILES:
            now -= Counter(lines_of(git.blob(change.old_object)))
        for line in now:
            entry = manifest_line(line)
            if entry is None:
                report.fail("checksums", change.new, "this is no line of a list of SHA-256 checksums: %s" % line[:120])
                continue
            expected, name = entry
            if not expected.strip("0"):
                report.fail("checksums", change.new, "the checksum of %s is nothing but zeros" % name)
                continue
            # A bare name is a file beside its list, in git or not. One of that name at the top of the repository is another file.
            whole = os.path.normpath(name)
            places = () if name.startswith("/") else (os.path.normpath(beside(change.new, name)),) + ((whole,) if "/" in whole else ())
            path = next((place for place in places if tree.regular(place)), None)
            if path:
                verified += 1
                if tree.checksum(path) != expected:
                    report.fail("checksums", change.new, "%s has another checksum" % path)
            elif data_root:
                why = in_the_data(data_root, change.new, name, expected)
                verified += why is None
                if why:
                    report.fail("checksums", change.new, why)
            else:
                declared += 1
                if declared <= 20:
                    report.notes.append("%s: %s is declared, not verified" % (change.new, name))
    if declared > 20:
        report.notes.append("and %d more, declared, not verified" % (declared - 20))
    report.counts["checksums"] = files
    if files:
        report.notes.append("checksums: %d verified, %d declared, not verified" % (verified, declared))


def in_the_data(root, manifest, name, expected):
    """Why a file outside git does not have its checksum, looked for in the folder that holds the data; or None.

    That folder may be laid out as the repository is, or be the one that the list speaks of. So a name is looked for beside the
    list's place in it and then at its top, a bare name as well: in the repository's own tree it is not (`checksums_rule`)."""
    root = os.path.realpath(root)
    for place in (beside(manifest, name), name):
        path = os.path.realpath(os.path.join(root, place))
        if path.startswith(root + os.sep) and os.path.isfile(path):
            found = hashlib.sha256()
            try:
                with open(path, "rb") as content:
                    for part in iter(lambda: content.read(1 << 20), b""):
                        found.update(part)
            except OSError as error:
                return "%s could not be read: %s" % (path, error.strerror)
            return None if found.hexdigest() == expected else "%s has another checksum" % path
    return "%s is not in %s" % (name, root)


def archive_rule(found, rule, report):
    count = 0
    for change in found:
        if change.old and matches(change.old, rule["paths"]):
            count += 1
            what = "deleted" if change.new is None else "moved to %s" % change.new if change.new != change.old else "changed"
            report.fail("archive", change.old, "it was %s. What is in the archive stays as it is; a newer state is added beside it" % what)
        elif change.new and matches(change.new, rule["paths"]):
            count += 1
    report.counts["archive"] = count


# ---------------------------------------------------------------------------


def read_rules(git, commit, path):
    """The configuration's rules at a commit, or None where it holds no configuration."""
    entry = git.files(commit).get(path) if commit else None
    if entry is None:
        return None
    if entry[0] not in FILES:
        raise BadConfiguration("it is no regular file")
    try:
        return configuration(git.blob(entry[1]).decode("utf-8"))
    except UnicodeDecodeError:
        raise BadConfiguration("it is not text in UTF-8")


def judge(options, report):
    git = Git(options.repository)
    if git.text("rev-parse", "--is-shallow-repository") == "true":
        raise CannotJudge("this clone holds a part of the history alone. Fetch all of it (`fetch-depth: 0`)")
    head = git.commit(options.head)
    if head is None:
        raise CannotJudge("there is no commit %s" % options.head)
    if options.all:
        base = None
    else:
        given = git.commit(options.base)
        if given is None:
            raise CannotJudge("there is no commit %s to compare with" % options.base)
        done = git.run("merge-base", given, head, check=False)
        base = done.stdout.decode().strip()
        if done.returncode != 0 or not base:
            raise CannotJudge("%s and %s have no commit in common" % (options.base, options.head))
    rules = read_rules(git, head, options.config) or {}
    try:
        before = read_rules(git, base, options.config) or {}
    except BadConfiguration:
        before = {}  # it is put right here
    report.warnings += taken_out(before, rules)
    if rules:
        found, tree = changes(git, base or EMPTY_TREE[len(head)], head), Tree(git, head)
        if "provenance" in rules:
            before = Tree(git, base or EMPTY_TREE[len(head)])
            provenance_rule(git, tree, before, found, rules["provenance"], report, options.remote)
        if "checksums" in rules:
            checksums_rule(git, tree, found, rules["checksums"], report, options.data_root)
        if "archive" in rules:
            archive_rule(found, rules["archive"], report)
    return rules


def main(arguments=None):
    parse = argparse.ArgumentParser(description="Checks what a pull request adds or changes among a project's results, checksums and archive.")
    parse.add_argument("--base", help="the branch or commit that the pull request goes to")
    parse.add_argument("--all", action="store_true", help="judge every file of the head, as if all of it were new")
    parse.add_argument("--head", default="HEAD", help="the newest commit of the pull request; HEAD otherwise")
    parse.add_argument("--config", default="ci/integrity.json", help="the configuration, as a path of the repository")
    parse.add_argument("--data-root", help="a folder that holds the files that are not in git: they are hashed as well")
    parse.add_argument("--remote", default="origin", help="where a pull request that `source_pr` names is fetched from")
    parse.add_argument("--repository", default=".", help=argparse.SUPPRESS)
    options = parse.parse_args(arguments)
    if bool(options.base) == options.all:
        parse.error("name what to compare with: --base <commit or branch>, or --all")
    if options.data_root and not os.path.isdir(options.data_root):
        parse.error("--data-root names no folder: %s" % options.data_root)
    report = Report()
    try:
        rules = judge(options, report)
    except BadConfiguration as why:
        report.fail("configuration", options.config, str(why))
        rules = None
    except CannotJudge as why:
        print(annotation("error", "check", None, why) or "integrity: it could not be judged: %s" % plain(why))
        return 2
    for name in RULES if rules is not None else ():
        count, wrong = report.counts.get(name, 0), len({path for rule, path, _ in report.problems if rule == name})
        print("%-11s %s" % (name, "not configured" if name not in rules else "0 files" if not count else
                            "%d file%s, %s" % (count, "" if count == 1 else "s", "%d with a problem" % wrong if wrong else "all in order")))
    for text in report.notes:
        print("note: " + plain(text))
    for text in report.warnings:
        print(annotation("warning", "configuration", options.config, text) or "warning: %s: %s" % (options.config, plain(text)))
    for rule, path, text in report.problems:
        said = annotation("error", rule, path, "%s: %s" % (path, text))
        print(said or "%s: %s: %s" % (rule, plain(path), plain(text)))
    print("integrity: %s" % ("%d problem%s" % (len(report.problems), "" if len(report.problems) == 1 else "s") if report.problems else "nothing is wrong"))
    return 1 if report.problems else 0


if __name__ == "__main__":
    sys.exit(main())
