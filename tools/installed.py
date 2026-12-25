#!/usr/bin/env python3
"""The team as it is installed on this computer: published releases, fetched from GitHub like any other package.

    installed.py list                                      the releases that are here, and which project uses which
    installed.py install <tag> --repository <owner/name>   one more release, beside the others
    installed.py prune <version>                           take one away that nothing refers to

Two things lie in the one folder (`place`), and nothing that a project uses needs the folder in which the team is developed:

- a clone of the team repository, at the tag of a published release. Projects that hold the team's files themselves are
  updated from it (docs/deployment.md, Section 8). It moves from release to release, so no session's plugin is loaded from it;
- `versions/<version>/`, one folder for each release, which is the plugin of that release and is never changed once it is
  there, and `projects/<id>/current`, the link that tells which of them a project uses (docs/plugin.md, Section 2).

Exit codes: 0 done; 2 refused, and nothing was changed; 1 a wrong call.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tarfile
from pathlib import Path

if __name__ == "__main__":
    sys.dont_write_bytecode = True  # a release is not changed once it is there, by a folder of compiled files either

RELEASE = re.compile(r"v(\d+)\.(\d+)\.(\d+)")
PAGE = "status-page.tar.gz"  # the built status page, which each release carries
VERSIONS, PROJECTS = "versions", "projects"
MANIFEST = ".installed.json"  # written last into a release's folder: what is in it, and that it is whole
LINK, RECORD = "current", "project.json"  # of a project: the release it uses, and which folder it is
CREDENTIALS = ["-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential"]


class Missing(Exception):
    """Why the installed copy cannot be used. Nothing was changed in a project."""


def place():
    return Path(os.environ.get("TEAM_INSTALLED") or "~/.local/share/engineering-experiment-team").expanduser()


def run(*args, cwd=None, timeout=240, check=True, raw=False):
    try:
        done = subprocess.run([str(arg) for arg in args], cwd=str(cwd) if cwd else None, capture_output=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Missing("%s could not be run: %s" % (args[0], error))
    if check and done.returncode != 0:
        raise Missing("%s: %s" % (" ".join(str(arg) for arg in args if not str(arg).startswith("credential"))[:90],
                                  (done.stderr or done.stdout).decode("utf-8", "replace").strip()[-400:]))
    return done.stdout if raw else done.stdout.decode("utf-8", "replace").strip()


def version(tag):
    match = RELEASE.fullmatch(tag if tag.startswith("v") else "v" + tag)
    if not match:
        raise Missing("%r is no release of the team" % tag)
    return tuple(int(part) for part in match.groups())


def source(repository):
    """Where the team repository is fetched from. A test puts a folder in its place."""
    return os.environ.get("TEAM_SOURCE") or "https://github.com/%s.git" % repository


def newest(repository):
    """The newest published release, as GitHub names it."""
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repository or ""):
        raise Missing("the project map names no team repository")
    tag = run("gh", "api", "repos/%s/releases/latest" % repository, "--jq", ".tag_name", timeout=60)
    version(tag)
    return tag


def fetched(repository, tag):
    """The clone of the team repository with this release in it, checked and not switched. (its folder, whether it holds files)."""
    here = place()
    version(tag)
    if not (here / ".git").exists():
        here.parent.mkdir(parents=True, exist_ok=True)
        partial = here.with_name(here.name + ".partial")
        shutil.rmtree(partial, ignore_errors=True)
        run("git", *CREDENTIALS, "clone", "--quiet", "--no-checkout", source(repository), partial)
        here.mkdir(exist_ok=True)  # it may hold what is known of the projects already
        os.replace(partial / ".git", here / ".git")
        partial.rmdir()
    origin = run("git", "-C", here, "remote", "get-url", "origin")
    if origin != source(repository):
        raise Missing("%s is a copy of %s, and the project's team repository is %s" % (here, origin, repository))
    used = (here / ".git" / "team-release").is_file()  # a copy that was never switched to a release holds no files yet
    if used and run("git", "-C", here, "status", "--porcelain", "--untracked-files=no"):
        raise Missing("somebody changed files in the installed copy %s, so it is not used" % here)
    run("git", *CREDENTIALS, "-C", here, "fetch", "--quiet", "--tags", "--prune", "origin")
    if not run("git", "-C", here, "rev-parse", "--verify", "--quiet", "refs/tags/" + tag, check=False):
        raise Missing("the release %s is not among the tags of %s" % (tag, repository))
    main = run("git", "-C", here, "symbolic-ref", "--short", "refs/remotes/origin/HEAD", check=False) or "origin/main"
    done = subprocess.run(["git", "-C", str(here), "merge-base", "--is-ancestor", "refs/tags/" + tag, main])
    if done.returncode != 0:
        raise Missing("the tag %s does not lie on the default branch of %s, so it is not used" % (tag, repository))
    return here, used


def bring(repository, tag):
    """The clone at this release: cloned where it is missing, else fetched and switched. Returns its folder."""
    here, used = fetched(repository, tag)
    run("git", "-C", here, "checkout", "--quiet", "--detach", *([] if used else ["--force"]), "refs/tags/" + tag)
    (here / ".git" / "team-release").write_text(tag + "\n", encoding="utf-8")
    return here


def page(here, repository, tag):
    """The built status page of this release, from the release itself. Why it is not there, or None."""
    folder = here / "status" / "ui" / "dist"
    mark = folder / ".release"
    if mark.is_file() and mark.read_text(encoding="utf-8").strip() == tag:
        return None
    try:
        data = run("gh", "release", "download", tag, "--repo", repository, "--pattern", PAGE, "--output", "-", raw=True, timeout=120)
    except Missing as why:
        return "the page did not come with %s (%s)" % (tag, str(why)[-160:])
    partial = folder.with_name("dist.partial")
    shutil.rmtree(partial, ignore_errors=True)
    partial.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        archive.extractall(partial, filter="data")
    (partial / ".release").write_text(tag + "\n", encoding="utf-8")
    shutil.rmtree(folder, ignore_errors=True)
    os.replace(partial, folder)
    return None


def links(here):
    """Point the author's personal commands and `team-status` CLI to this copy, where missing or already linked here.

    An installed release (`versions/<version>`) gets `team-status` alone. `/team-deploy` and `/team-dashboard` serve the projects
    that hold the team's files, and read the tags of the clone, so they stay with it; the plugin brings its own `/team-dashboard`.
    """
    done = []
    if os.environ.get("TEAM_INSTALLED"):
        return done  # a copy at another place than the usual one, as in a try, is not the author's
    for name in () if (Path(here) / MANIFEST).is_file() else ("team-dashboard", "team-deploy"):
        link = Path("~/.claude/skills").expanduser() / name
        target = here / "author" / "skills" / name
        if not target.is_dir() or (link.exists() and not link.is_symlink()):
            continue  # a folder of the author's own is left alone
        if link.is_symlink():
            if os.readlink(link) == str(target):
                continue
            if not os.readlink(link).endswith("/author/skills/" + name):
                continue
            link.unlink()
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(target)
        done.append(name)
    cli_target = Path(here) / ".venv" / "bin" / "team-status"
    cli_link = Path("~/.local/bin/team-status").expanduser()
    if cli_target.is_file() and not (cli_link.exists() and not cli_link.is_symlink()):
        should_link = True
        if cli_link.is_symlink():
            current = os.readlink(cli_link)
            if current == str(cli_target):
                should_link = False
            elif not current.endswith("/.venv/bin/team-status"):
                should_link = False
            else:
                cli_link.unlink()
        if should_link:
            cli_link.parent.mkdir(parents=True, exist_ok=True)
            cli_link.symlink_to(cli_target)
            done.append("team-status")
    return done


UV_PLACES = ("~/.local/bin/uv", "~/.cargo/bin/uv", "/opt/homebrew/bin/uv", "/usr/local/bin/uv")  # a program of the app has a short PATH


def sync(folder):
    """Make the Python environment of a copy of the team. Why it was not made, or None."""
    uv = shutil.which("uv") or next((place for place in map(os.path.expanduser, UV_PLACES) if os.access(place, os.X_OK)), None)
    if not uv:
        return "`uv` was not found (https://docs.astral.sh/uv/)"
    try:
        done = subprocess.run([uv, "sync", "--locked", "--quiet"], cwd=str(folder), capture_output=True, timeout=300)
    except (OSError, subprocess.SubprocessError) as error:
        return str(error)
    if done.returncode != 0:
        return done.stderr.decode("utf-8", "replace").strip()[-400:] or "`uv sync` ended with %d" % done.returncode
    return None if (Path(folder) / ".venv" / "bin" / "team-status").is_file() else "`uv sync` made no `team-status`"


def ensure_venv(here):
    """Ensure `<here>/.venv` is synced via `uv sync --locked` when `uv` is present; return its Python or `sys.executable`."""
    folder = Path(here)
    venv_python = folder / ".venv" / "bin" / "python"
    if (folder / MANIFEST).is_file():  # a release that is there is not changed; its environment was made with it
        return venv_python if venv_python.is_file() else Path(sys.executable)
    if os.environ.get("TEAM_SKIP_VENV_SYNC") != "1" and (folder / "pyproject.toml").is_file():
        sync(folder)
    if (folder / ".venv" / "bin" / "team-status").is_file() and folder.parent != place() / VERSIONS:
        try:
            links(folder)
        except OSError:
            pass
    if venv_python.is_file() and os.access(venv_python, os.X_OK):
        return venv_python
    return Path(sys.executable)


# ---------------------------------------------------------------------------
# the releases side by side: each is the plugin of its version, whole, and never changed (docs/plugin.md, Section 2)


def release_of(main):
    """The version that a project uses: of the files that it holds, or of the release that it was put on. "none" where there is neither."""
    import teamlib
    if teamlib.holds_the_team(main):
        return teamlib.team_version(main)
    return chosen(teamlib.main_folder(main)) or "none"


def version_folder(number):
    return place() / VERSIONS / str(number).lstrip("v")


def versions():
    """The releases that are here and whole, oldest first."""
    folder = place() / VERSIONS
    found = [path.name for path in folder.iterdir() if RELEASE.fullmatch("v" + path.name) and (path / MANIFEST).is_file()] \
        if folder.is_dir() else []
    return sorted(found, key=version)


def manifest(folder):
    try:
        data = json.loads((Path(folder) / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and isinstance(data.get("files"), dict) else None


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def changed_files(folder):
    """The files of an installed release that are no longer what was installed."""
    folder, data = Path(folder), manifest(folder)
    if data is None:
        return [MANIFEST]
    return sorted(name for name, expected in data["files"].items() if not (folder / name).is_file() or digest(folder / name) != expected)


def usable(number):
    """The folder of an installed release, or `Missing` where it is not here or somebody changed it."""
    folder = version_folder(number)
    if not (folder / MANIFEST).is_file():
        raise Missing("the release %s is not installed here. Installed are: %s" % (str(number).lstrip("v"), ", ".join(versions()) or "none"))
    changed = changed_files(folder)
    if changed:
        raise Missing("somebody changed the installed release %s (%s), so it is not used" % (folder, ", ".join(changed[:4])))
    return folder


def folders_of(folder):
    """Every folder of an installed release, itself first. A link leads elsewhere and is none of them."""
    return [Path(place) for place, _, _ in os.walk(folder)]


def let_write(folders, yes):
    """Open folders for writing, or close them. In a closed one nothing is added: Python leaves no compiled files there either,
    whatever is started from it."""
    for folder in folders:
        mode = stat.S_IMODE(folder.stat().st_mode)
        folder.chmod(mode | 0o200 if yes else mode & ~0o222)


def take_away(folder):
    """Delete a release's folder, a closed one as well."""
    if folder.is_dir():
        for place, _, _ in os.walk(folder):  # each is opened before what lies in it is listed
            for inside in [Path(place)] + [path for path in Path(place).iterdir() if path.is_dir() and not path.is_symlink()]:
                inside.chmod(stat.S_IMODE(inside.stat().st_mode) | 0o700)
        shutil.rmtree(folder)


def page_of_a_release(folder, repository, tag):
    """The page of a release that is there already, where it did not come with it. What to tell the author."""
    ui = folder / "status" / "ui"
    if (ui / "dist" / ".release").is_file():
        return []
    let_write(folders_of(ui), True)
    try:
        why = page(folder, repository, tag)
    finally:
        let_write(folders_of(ui), False)
    return [why[0].upper() + why[1:]] if why else ["The page of %s was missing, and is there now." % tag]


def install(repository, tag):
    """The release in a folder of its own, beside the others and without touching them. (its folder, what to tell the author).

    Its last file is written once everything is there that it cannot do without, and nothing is added after that but a page
    that could not be fetched."""
    import teamlib
    number = "%d.%d.%d" % version(tag)
    tag, folder = "v" + number, version_folder(number)
    with teamlib.locked(place().with_name(place().name + ".lock"), wait=300):
        here, _ = fetched(repository, tag)
        commit = run("git", "-C", here, "rev-list", "-n", "1", "refs/tags/" + tag)
        if (folder / MANIFEST).is_file():
            usable(number)
            if manifest(folder).get("commit") != commit:
                raise Missing("the tag %s names another commit than the release that is installed. Nothing was changed" % tag)
            return folder, page_of_a_release(folder, repository, tag)
        take_away(folder)  # without its last file it is what an interrupted installation left
        folder.mkdir(parents=True)
        with tarfile.open(fileobj=io.BytesIO(run("git", "-C", here, "archive", "--format=tar", "refs/tags/" + tag, raw=True))) as archive:
            archive.extractall(folder, filter="data")
        named = folder / ".claude-plugin" / "plugin.json"
        if not named.is_file() or json.loads(named.read_text(encoding="utf-8")).get("version") != number:
            take_away(folder)
            raise Missing("the release %s is not a plugin: it is older than that, and works only as files of a project" % tag)
        files = {path.relative_to(folder).as_posix(): digest(path) for path in sorted(folder.rglob("*")) if path.is_file()}
        why = None if os.environ.get("TEAM_SKIP_VENV_SYNC") == "1" else sync(folder)  # made where it stays: the programs in it name their folder
        if why:
            take_away(folder)
            raise Missing("the Python environment of %s could not be made, so it was not installed: %s" % (tag, why))
        why = page(folder, repository, tag)
        for name in files:
            path = folder / name
            path.chmod(stat.S_IMODE(path.stat().st_mode) & ~0o222)
        teamlib.write_whole(folder / MANIFEST, json.dumps(
            {"version": number, "tag": tag, "commit": commit, "record_format": record_format_of(folder), "files": files}, indent=1) + "\n")
        let_write(folders_of(folder), False)
    return folder, [why[0].upper() + why[1:]] if why else []


def record_format_of(folder):
    """The form of a project's records that a release reads, as its own code says it."""
    match = re.search(r"^RECORD_FORMAT = (\d+)", (Path(folder) / "tools" / "teamlib.py").read_text(encoding="utf-8"), re.M)
    return int(match.group(1)) if match else 1


# ---------------------------------------------------------------------------
# which project uses which release


def project_place(main):
    """The folder of a project here. Two projects of one name are two: the whole path is in it."""
    main = Path(main).resolve()
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", main.name).strip("-.") or "project"
    return place() / PROJECTS / ("%s-%s" % (name, hashlib.sha256(str(main).encode("utf-8")).hexdigest()[:10]))


def remember(main):
    """Know this project from now on, so that a release that its sessions use is not taken away. Returns its folder here."""
    import teamlib
    folder, record = project_place(main), {"folder": str(Path(main).resolve())}
    if not (folder / RECORD).is_file():
        folder.mkdir(parents=True, exist_ok=True)
        teamlib.write_whole(folder / RECORD, json.dumps(record) + "\n")
    return folder


def projects():
    """(the folder here, the project's own folder or None where the record cannot be read) of every project that is known."""
    found = []
    for folder in sorted((place() / PROJECTS).glob("*")):
        try:
            found.append((folder, Path(json.loads((folder / RECORD).read_text(encoding="utf-8"))["folder"])))
        except (OSError, ValueError, KeyError, TypeError):
            found.append((folder, None))
    return found


def chosen(main):
    """The release that a project was put on: by its link, or by what its host was started with. None where it was put on none."""
    import teamlib
    link = project_place(main) / LINK
    if link.is_symlink():
        return Path(os.readlink(link)).name
    named = teamlib.bus_host(main).get("version")
    return str(named) if named else None


def switch(main, number):
    """Put a project on an installed release. Only while nobody holds a role there: a session in the app names the link and
    not the folder behind it, so moving it would put another release's hooks into a session that is open. Returns what to say."""
    import slots
    import teamlib
    number, main = str(number).lstrip("v"), teamlib.main_folder(main).resolve()
    folder = usable(number)
    if teamlib.holds_the_team(main):
        raise Missing("%s holds the team's files itself, and the plugin does not run beside them. A project like this is brought over the "
                      "bridge first (docs/plugin.md, Section 7)" % (teamlib.tracked_installation(main) or main))
    needs = teamlib.record_format(main)
    if manifest(folder).get("record_format") != needs:
        raise Missing("the records of %s have the form %s, and the release %s reads the form %s. The project's records are brought "
                      "to that form first, in a pull request of the project" % (main, needs, number, manifest(folder).get("record_format")))
    link, before = project_place(main) / LINK, chosen(main)
    try:
        with slots.locked(main):
            if before == number and link.is_symlink() and Path(os.readlink(link)) == folder:
                return "%s uses the release %s already." % (main, number)
            held = slots.live(slots.load(main))
            if held:
                raise Missing("%s stays on %s: %s held now, and an open session would get the hooks of another release. Close the "
                              "team's sessions, then type `/team-mode release all` in a session of the project, and switch again"
                              % (main, before or "no release", ", ".join("%s on %s is" % (slot.get("role"), slot.get("task")) for slot in held)))
            remember(main)
            partial = link.with_name("%s.partial.%s" % (LINK, secrets.token_hex(4)))
            partial.symlink_to(folder)
            os.replace(partial, link)
            host = teamlib.bus_folder(main) / "host.json"
            if host.is_file():
                teamlib.write_whole(host, json.dumps(dict(teamlib.bus_host(main), version=number), ensure_ascii=False, indent=2) + "\n")
    except slots.SlotError as why:
        raise Missing("%s was not switched: %s" % (main, why))
    return "%s uses the release %s from now on%s." % (main, number, ", and no longer %s" % before if before and before != number else "")


# ---------------------------------------------------------------------------
# taking a release away: by hand alone, and only where nothing refers to it


def _own_links():
    home = Path("~").expanduser()
    return [home / ".local/bin/team-status", home / ".claude/skills/team-dashboard", home / ".claude/skills/team-deploy"]


def uses_in(main, number):
    """Why a project still needs a release: a slot, a session whose marker names it, or its host."""
    import slots
    import teamlib
    if not main.is_dir():
        return ["%s is not there, so nobody can tell what its sessions use. Where it is gone for good, take %s away" % (main, project_place(main))]
    try:
        registry = slots.load(main)
    except teamlib.TeamError as why:
        return ["%s: %s" % (main, why)]
    found, live = [], {slot.get("session_id"): slot for slot in slots.live(registry)}
    for session, slot in live.items():
        marker = teamlib.read_marker(main, session or "")
        if marker is None or marker.get("team") == number:
            found.append("%s: %s on %s is held by a session of it" % (main, slot.get("role"), slot.get("task")))
    markers = teamlib.marker_dir(main)
    for path in sorted(markers.glob("*.json")) if markers.is_dir() else []:
        if path.name == teamlib.SHARED_MARKER or path.stem in live or path.stem in registry["released"]:
            continue  # a released session does nothing for the team any more, with whatever hooks
        state, marker = teamlib.marker_state(main, path.stem)
        if state == "damaged" or marker and marker.get("team") == number:
            found.append("%s: the session %s names it, and was not released" % (main, path.stem[:8]))
    if teamlib.bus_host_mode(main) == "cli" and teamlib.bus_host(main).get("version") == number:
        found.append("%s: its host runs with it" % main)
    return found


def uses(number):
    """Everything that refers to an installed release."""
    folder, found = version_folder(number), []
    if folder.resolve() in Path(os.path.abspath(__file__)).resolve().parents:
        found.append("this very program runs from it")
    for link in _own_links():
        if link.is_symlink() and Path(os.path.realpath(link)).is_relative_to(folder.resolve()):
            found.append("the link %s leads to it" % link)
    try:
        server = json.loads((Path(os.environ.get("TEAM_STATUS_HOME") or "~/.claude/team-status").expanduser() / "server.json").read_text(encoding="utf-8"))
        os.kill(int(server["pid"]), 0)
        if server.get("version") == number:
            found.append("the status server runs from it (`team-status stop` ends it)")
    except (OSError, ValueError, KeyError, TypeError):
        pass  # none runs
    for here, main in projects():
        link = here / LINK
        if link.is_symlink() and Path(os.readlink(link)) == folder:
            found.append("the project %s uses it" % (main or here))
        found += uses_in(main, number) if main else ["the record %s cannot be read, so nobody can tell what that project uses" % (here / RECORD)]
    return found


def prune(number):
    """Take one release away, which the author names. Nothing calls this by itself."""
    import teamlib
    number = str(number).lstrip("v")
    version(number)
    folder = version_folder(number)
    if not folder.is_dir():
        raise Missing("the release %s is not installed here" % number)
    with teamlib.locked(place().with_name(place().name + ".lock"), wait=300):
        found = uses(number)
        if found:
            raise Missing("the release %s stays, because something refers to it:\n%s" % (number, "\n".join("- " + why for why in found)))
        let_write([folder], True)  # a closed folder is not renamed everywhere
        gone = folder.with_name(".%s.gone.%s" % (number, secrets.token_hex(4)))
        os.replace(folder, gone)  # from here on it is not there for anybody, however long the rest takes
        take_away(gone)
    return "The release %s is taken away." % number


def main(arguments):
    try:
        if arguments == ["list"]:
            there = projects()
            for number in versions():
                print("%s%s" % (number, "".join("\n  used by %s" % (main or here) for here, main in there if main and chosen(main) == number)))
            if not versions():
                print("No release is installed in %s" % (place() / VERSIONS))
            return 0
        if len(arguments) == 2 and arguments[0] == "prune":
            print(prune(arguments[1]))
            return 0
        if len(arguments) == 4 and arguments[0] == "install" and arguments[2] == "--repository":
            folder, said = install(arguments[3], arguments[1])
            print("\n".join(["The release is in %s. No project was changed." % folder] + said))
            return 0
    except Missing as why:
        sys.stderr.write("[team installed] %s\n" % why)
        return 2
    sys.stderr.write("usage: installed.py list | install <tag> --repository <owner/name> | prune <version>\n")
    return 1


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    sys.exit(main(sys.argv[1:]))
