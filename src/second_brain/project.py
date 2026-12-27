"""The project file: second-brain.toml or titrate.toml at a project's root, whose [memory] table names the notes a team
shares.

A cloned repository is untrusted input. The file is only parsed, never run, and a file that cannot be read counts as no
file at all. The hook reads it on every prompt, so this module stays cheap to import and to call.
"""

from __future__ import annotations

import functools
import os
import stat
import time
import tomllib
from pathlib import Path

from . import owner, product
from .config import settings_path, trusted_projects

MAX_BYTES = 16 * 1024
MAX_DOTS = 100   # in one line: Python 3.11 to 3.13 take seconds for one key of thousands of parts
MAX_IDS = 64   # bounds the work a hostile file causes on every prompt


def project_files() -> tuple[str, ...]:
    """The names a project file may have; in one folder the first that exists counts. Titrate reads only its own, so
    that no second file can say something its other commands do not see."""
    return tuple(dict.fromkeys((product.PROJECT, "titrate.toml")))


class ProjectError(Exception):
    """The project's notes folder cannot be used safely."""


def _same_file(a: Path, b: Path) -> bool:
    try:
        return a.samefile(b)
    except OSError:
        return False


LINKED = "it is a link, which could lead anywhere"
AT_ROOT = "it is at the root of a drive, file system or network share, where other users can create files"
PAST_MOUNT = "it is above a mount point, on another drive or file system"
ABOVE_HOME = "it is above your home folder"
TRUST_HINT = "; add the folder to trusted_projects in your settings to use it"
VERDICT_SECONDS = 2.0   # so two walks for one prompt share one check
_verdicts: dict[tuple, tuple[float, str | None]] = {}


@functools.lru_cache(maxsize=8)
def _home(text: str) -> Path:
    return Path(text).resolve()


def _dev(folder: Path) -> int:
    return os.stat(folder).st_dev   # on Windows the volume's serial number, so a volume mounted in a folder counts


def trusted(folder: Path) -> bool:
    for t in trusted_projects()[0]:
        try:
            real = t.resolve()
        except (OSError, RuntimeError):
            real = t
        if folder.is_relative_to(t) or folder.is_relative_to(real):
            return True
    return False


def _check(start: Path, folder: Path, path: Path) -> str | None:
    """Why the project file in folder, at or above start, may not be used; None when it may."""
    dev = None
    for f in (start, *start.parents):   # one file system from start up to folder, which may itself be a mount point
        try:
            dev, prev = _dev(f), dev
        except FileNotFoundError:   # a start folder that does not exist yet
            continue
        if prev is not None and dev != prev:
            return PAST_MOUNT
        if f == folder:
            break
    why = owner.not_owned_why(path, folder)
    if why is None or trusted(folder):
        return None
    return why + TRUST_HINT


def _verdict(start: Path, folder: Path, path: Path, st: os.stat_result) -> str | None:
    """_check, remembered for a moment: a replaced file is checked again at once. An edit in place, which can keep
    the same size and time stamp within one clock tick, keeps the owner the check is about."""
    key = (start, path, st.st_ino, st.st_mtime_ns, st.st_size)
    now = time.monotonic()
    hit = _verdicts.get(key)
    if hit and now < hit[0]:
        return hit[1]
    try:
        why = _check(start, folder, path)
    except OSError as exc:
        why = f"it cannot be checked ({exc.strerror or exc})"
    if len(_verdicts) > 64:
        _verdicts.clear()
    _verdicts[key] = (now + VERDICT_SECONDS, why)
    return why


def _walk(start: Path, report: bool) -> tuple[Path | None, list[tuple[Path, str]]]:
    """(the project file, the files passed over on the way to it, each with why). With report the walk goes on past
    where it stops, to name files someone may have planted there; without, it reads nothing above. One stat per
    folder; the slower checks run only for a file found."""
    try:
        start, home = start.resolve(), _home(str(Path.home()))
    except (OSError, RuntimeError):
        return None, []
    own, skipped, above, names = settings_path(), [], False, project_files()
    for folder in (start, *start.parents):
        root = folder.parent == folder
        if (root or above) and not report:
            break
        for path in (folder / name for name in names):
            try:
                st = os.lstat(path)
            except (OSError, ValueError):
                continue
            if stat.S_ISLNK(st.st_mode) and report:
                skipped.append((path, LINKED))
            if stat.S_ISREG(st.st_mode) and not _same_file(path, own):
                why = AT_ROOT if root else ABOVE_HOME if above else _verdict(start, folder, path, st)
                if why is None:
                    return path, skipped
                skipped.append((path, why))
                if why == PAST_MOUNT and not report:
                    return None, skipped   # every folder further up is past it too
        above = above or folder == home
    return None, skipped


def find_project(start: Path) -> Path | None:
    """The nearest project file at or above start that is not the user's own settings file. Anyone may create files
    in a shared folder above a project (C:\\, /tmp, a network mount), so, as for a .git folder, the walk stops at
    the home folder (whose own file applies), and never uses a file at a drive, file system or share root or past a
    mount point (one at the mount point itself applies). A file counts only when this user owns it and its folder,
    or it is in a folder the user's own settings list in trusted_projects."""
    return _walk(start, report=False)[0]


def skipped_projects(start: Path) -> list[tuple[Path, str]]:
    """The project files find_project passes over from start, nearest first, each with why. For people only:
    it also looks above where find_project stops."""
    return _walk(start, report=True)[1]


def file_in(folder: Path) -> Path:
    """The project file of this folder, whether it exists or not."""
    return next((path for name in project_files() if os.path.lexists(path := folder / name)), folder / product.PROJECT)


def _notes_rel(value) -> str | None:
    """memory.notes as a plain relative folder ("docs/notes"), or None for anything that could name a place outside
    the project: an absolute or drive path, `..`, a colon (drives, NTFS streams), a control character."""
    if not isinstance(value, str) or len(value) > 255 or not value.isprintable() or ":" in value:
        return None
    text = value.replace("\\", "/")
    parts = [p for p in text.split("/") if p not in ("", ".")]
    if text.startswith("/") or not parts or ".." in parts:
        return None
    return "/".join(parts)


def _memory(data: dict) -> tuple[str | None, list[str]]:
    table = data.get("memory")
    if table is None:
        return None, []
    if not isinstance(table, dict):
        return None, ["memory (not a table)"]
    dropped = [f"memory.{k}" for k in list(table)[:MAX_IDS] if k != "notes"]
    rel = _notes_rel(table.get("notes"))
    if "notes" in table and rel is None:
        dropped.append("memory.notes (not a relative folder inside the project)")
    return rel, dropped


def parse(data: bytes) -> dict:
    """The project file's tables. ValueError when it is not one worth reading."""
    text = data.decode("utf-8-sig")
    if len(data) > MAX_BYTES:
        raise ValueError("it is too large")
    if any(line.count(".") > MAX_DOTS for line in text.splitlines()):
        raise ValueError("a line has too many dots")
    return tomllib.loads(text)


def notes_setting(path: Path) -> str | None:
    """The project's team notes folder as written (relative); None when the file names none
    or is not valid TOML. Raises OSError when it cannot be read, which may pass (a checkout, a scanner, a share)."""
    if path.stat().st_size > MAX_BYTES:
        return None
    try:
        return _memory(parse(path.read_bytes()))[0]
    except (ValueError, RecursionError):   # UnicodeDecodeError is a ValueError
        return None


def read_notes(path: Path) -> str | None:
    """notes_setting, None when the file cannot be read. Never raises; touches no folder, so it is safe on the hook's
    path."""
    try:
        return notes_setting(path)
    except OSError:
        return None


def _is_link(st: os.stat_result) -> bool:
    # a Windows junction or symlink is a name surrogate; OneDrive's placeholders are reparse points too, but not that
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_reparse_tag", 0) & 0x20000000)


def notes_folder(root: Path, rel: str) -> Path:
    """root/rel, the team notes folder, when no part of it is a link or a file; parts may be missing yet, since a team
    writes its first note there. Raises ProjectError otherwise. Never follows a link, so a cloned repository cannot
    point it anywhere else, nor make it wait on a network path."""
    path = root
    for part in rel.split("/"):
        path = path / part
        try:
            st = os.lstat(path)
        except FileNotFoundError:
            break
        except OSError as exc:
            raise ProjectError(f"memory.notes {rel!r} cannot be read ({exc.strerror or exc})") from exc
        if _is_link(st):
            raise ProjectError(f"memory.notes {rel!r} goes through a link, so it will not be read")
        if not stat.S_ISDIR(st.st_mode):
            raise ProjectError(f"memory.notes {rel!r} is not a folder")
    return root / rel
