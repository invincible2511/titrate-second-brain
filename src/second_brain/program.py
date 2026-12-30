"""How this program was installed, and so how to update or remove the program itself. Titrate uses this too."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from .files import which
from .look import mark, paint


@dataclass(frozen=True)
class Program:
    title: str
    package: str                    # its name on PyPI and npm
    command: str
    version: str
    file: str                       # any file of the program, which tells whether it runs from its source
    lasting: Callable[[], str]      # the command that stays after a one-time run, "" without one
    managers: tuple[str, ...] = ("npm",)   # what else ships a launcher for it, besides uv, pipx and pip
    source: str = "git pull"


def way(p: Program) -> dict:
    """kind, and the commands that update and remove it; None where there is none to run for the user."""
    prefix, name = Path(sys.prefix), p.package

    def by(kind: str, update: str | None = None, remove: str | None = None) -> dict:
        return {"kind": kind, "update": update, "remove": remove}

    if not any(part in ("site-packages", "dist-packages") for part in Path(p.file).parts):
        return by("source")
    if (prefix / "uv-receipt.toml").exists():
        return by("uv", f"uv tool upgrade {name}", f"uv tool uninstall {name}")
    if (prefix / "pipx_metadata.json").exists():
        return by("pipx", f"pipx upgrade {name}", f"pipx uninstall {name}")
    if "archive-v0" in prefix.parts:   # started by uvx: a launcher of another package manager, or once by hand
        launcher = p.lasting()   # often a link into the folder that tells whose it is
        command = f"{launcher}\n{os.path.realpath(launcher) if launcher else ''}".replace("\\", "/").lower()
        folder = Path(launcher).parent
        signs = {"scoop": "/scoop/" in command or launcher and (folder.parent / "apps" / p.command).is_dir(),
                 "homebrew": any(part in command for part in ("/cellar/", "homebrew", "linuxbrew")),
                 "npm": "node_modules" in command or "/npm/" in command or launcher and (folder / "node_modules" / name).is_dir()}
        ways = {"scoop": (f"scoop update {p.command}", f"scoop uninstall {p.command}"),
                "homebrew": (f"brew upgrade {p.command}", f"brew uninstall {p.command}"),
                "npm": (f"npm install -g {name}@latest", f"npm uninstall -g {name}")}
        kind = next((k for k, sign in signs.items() if sign and k in p.managers), None)
        return by(kind, *ways[kind]) if kind else by("uvx")
    return by("pip", f'"{sys.executable}" -m pip install --upgrade {name}', f'"{sys.executable}" -m pip uninstall {name}')


def _run(p: Program, command: str) -> int:
    import shlex

    first, *rest = shlex.split(command)
    exe = which(first) or shutil.which(first)
    if not exe:
        print(f"{p.command}: {first} was not found; run this yourself: {command}", file=sys.stderr)
        return 2
    try:
        return subprocess.run([exe, *rest], check=False).returncode
    except OSError as exc:
        print(f"{p.command}: could not start {first} ({exc}); run this yourself: {command}", file=sys.stderr)
        return 2


@contextmanager
def _out_of_the_way(kind: str):
    """Windows lets nobody replace a program while it runs, as this one does now, but lets it be moved."""
    moved, spare = [], ""
    try:
        if os.name == "nt" and kind == "uv":
            try:
                receipt = tomllib.loads((Path(sys.prefix) / "uv-receipt.toml").read_text(encoding="utf-8"))
                spare = tempfile.mkdtemp(prefix="old-program-")
                for i, entry in enumerate(receipt["tool"]["entrypoints"]):
                    exe, aside = Path(entry["install-path"]), Path(spare, f"{i}.exe")
                    os.rename(exe, aside)
                    moved.append((exe, aside))
            except (OSError, ValueError, KeyError, TypeError):
                pass   # the update may still work, and update() looks at what came of it
        yield
    finally:
        for exe, aside in moved:
            if not exe.exists():   # nothing newer was put there
                os.rename(aside, exe)
        if spare:
            shutil.rmtree(spare, ignore_errors=True)   # the copy that runs stays until the temporary files are cleared


def _installed(p: Program) -> str:
    """The version on disk now, which this process, started before the update, cannot tell by itself."""
    code = f"from importlib.metadata import version; print(version({p.package!r}))"
    try:
        done = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout.strip() if done.returncode == 0 else ""


def update(p: Program, agree: Callable[[], bool]) -> int:
    """agree: asks the person whether to run a command."""
    found = way(p)
    if found["kind"] == "source":
        print(f"{p.title} runs from its source folder here. Update it with: {p.source}")
        return 0
    if found["kind"] == "uvx":
        print(f"This is a one-time run through uvx. Install {p.title} for good with: uv tool install {p.package}")
        return 0
    print(f"{p.title} {p.version}, installed with {found['kind']}. This updates it: {paint(found['update'], 'bold')}", flush=True)
    if not agree():
        print("Nothing changed.")
        return 1
    with _out_of_the_way(found["kind"]):
        code, after = _run(p, found["update"]), ""
    if found["kind"] in ("uv", "pipx", "pip"):   # the others start another copy, which this one cannot look into
        after = _installed(p)
    if code:
        print(f"{p.command}: the update did not finish. Close your AI tools, which may be using {p.title} now, then try again: "
              f"{found['update']}", file=sys.stderr)
        return 2
    if after and after == p.version:
        print(f"{mark('good')} Nothing newer was installed: you have {p.version}.")
        if found["kind"] == "uv":   # it keeps to a version that was asked for by number
            print(f"If you once chose this version by its number, get the newest with: uv tool install {p.package}@latest")
    else:
        print(f"{mark('good')} {p.title} is updated{f' to {after}' if after else ''}. Restart your AI tools to use it.")
    return 0
