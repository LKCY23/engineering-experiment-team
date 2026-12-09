"""The team's own installed copy on this computer: a published release, fetched from GitHub like any other package.

Updates, the status page and a first installation run from it. Nothing that a project uses needs the folder in which the
team is developed (docs/deployment.md, Section 8). The copy is a clone of the team repository, at the tag of a published
release; nobody works in it, and a copy that somebody changed is not used.
"""
from __future__ import annotations

import io
import os
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

RELEASE = re.compile(r"v(\d+)\.(\d+)\.(\d+)")
PAGE = "status-page.tar.gz"  # the built status page, which each release carries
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


def bring(repository, tag):
    """The installed copy at this release: cloned where it is missing, else fetched and switched. Returns its folder."""
    here = place()
    version(tag)
    if not (here / ".git").exists():
        here.parent.mkdir(parents=True, exist_ok=True)
        partial = here.with_name(here.name + ".partial")
        shutil.rmtree(partial, ignore_errors=True)
        run("git", *CREDENTIALS, "clone", "--quiet", "--no-checkout", source(repository), partial)
        os.replace(partial, here)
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
    """Point the author's personal commands and `team-status` CLI to this copy, where missing or already linked here."""
    done = []
    if os.environ.get("TEAM_INSTALLED"):
        return done  # a copy at another place than the usual one, as in a try, is not the author's
    for name in ("team-dashboard", "team-deploy"):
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


def ensure_venv(here):
    """Ensure `<here>/.venv` is synced via `uv sync --locked` when `uv` is present; return its Python or `sys.executable`."""
    folder = Path(here)
    venv_python = folder / ".venv" / "bin" / "python"
    if os.environ.get("TEAM_SKIP_VENV_SYNC") != "1" and (folder / "pyproject.toml").is_file():
        uv = shutil.which("uv")
        if uv:
            try:
                subprocess.run([uv, "sync", "--locked", "--quiet"], cwd=str(folder), capture_output=True, timeout=180)
            except (OSError, subprocess.SubprocessError):
                pass
    if (folder / ".venv" / "bin" / "team-status").is_file():
        try:
            links(folder)
        except OSError:
            pass
    if venv_python.is_file() and os.access(venv_python, os.X_OK):
        return venv_python
    return Path(sys.executable)
