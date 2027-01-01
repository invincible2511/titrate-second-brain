"""Paths and safe file writes. Cheap to import, since the recall hook uses it on every request."""

from __future__ import annotations

import os
import sys
import time
from collections.abc import Callable
from pathlib import Path

from . import product

TITLE_SHOWN = 200


def plain_path(path: Path | str) -> str:
    """The absolute path without the Windows extended-length prefix, as tools and people expect it."""
    text = str(path)
    prefix = chr(92) * 2 + "?" + chr(92)
    return text[len(prefix):] if text.startswith(prefix) else text


def display_path(path: Path | str) -> str:
    """A shorter path for people to read: the home folder shown as ~. Not for tools, which need absolute paths."""
    text = plain_path(path)
    home = str(Path.home())
    if len(home) <= 3 or len(text) < len(home):     # a root home such as / or C: would shorten every path
        return text
    head = text[: len(home)]
    at_boundary = len(text) == len(home) or text[len(home)] in ("/", chr(92))
    return "~" + text[len(home):] if at_boundary and os.path.normcase(head) == os.path.normcase(home) else text


def which(name: str, path: str | None = None) -> str | None:
    """The command called name in the folders of PATH. shutil.which and Windows itself look in the current folder first,
    where a cloned repository may have put a program of that name; folders that are not absolute are the same trap."""
    endings = [""]
    if os.name == "nt" and not os.path.splitext(name)[1]:
        endings = [e for e in os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").split(";") if e]
    for folder in (os.environ.get("PATH", "") if path is None else path).split(os.pathsep):
        folder = folder.strip('"')
        if os.path.isabs(folder):
            here = _names(folder) if len(endings) > 1 else None
            for ending in endings:
                full = os.path.join(folder, name + ending)
                if (here is None or (name + ending).lower() in here) and os.path.isfile(full) and os.access(full, os.X_OK):
                    return full
    return None


_listed: dict[str, tuple[int, set[str]]] = {}


def _names(folder: str) -> set[str] | None:
    """What a folder on PATH holds, in lower case, or None when only asking for each file can tell. Windows needs a
    check for every ending, on a long PATH thousands of them, so each folder is listed once, and again when it changed."""
    try:
        changed = os.stat(folder).st_mtime_ns
        if folder not in _listed or _listed[folder][0] != changed:
            _listed[folder] = changed, {name.lower() for name in os.listdir(folder)}
        return _listed[folder][1]
    except PermissionError:
        return None
    except OSError:
        return set()


def network_path(path: Path | str) -> bool:
    """A path to another computer (\\\\server\\share). On Windows only asking whether it exists connects there and may send
    the user's sign-in. Folders of WSL on this computer look the same but are local."""
    text = str(path).replace("/", chr(92)).lower()
    if text.startswith("\\??\\"):   # the system's own spelling of the prefix below
        text = "\\\\?\\" + text[4:]
    local = ("\\\\wsl.localhost\\", "\\\\wsl$\\")
    drive = text.startswith("\\\\?\\") and text[5:6] == ":"
    return os.name == "nt" and text.startswith("\\\\") and not text.startswith(local) and not drive


def printable(text: str) -> str:
    """Text from a file or a file name, safe to show in a terminal: no escape codes or line breaks."""
    return "".join(c if c.isprintable() else " " for c in text)


def short_title(text: str) -> str:
    """A note's title for a list: anyone may have written it, and each one costs the reader tokens."""
    text = text or ""
    return text if len(text) <= TITLE_SHOWN else text[:TITLE_SHOWN - 3].rstrip() + "..."


def notes_text(count: int) -> str:
    return f"{count:,} note{'s' * (count != 1)}"


def cache_dir() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        return base / product.FOLDER / "Cache"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / product.FOLDER
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / product.FOLDER


def write_atomic(path: Path, text: str, newline: str | None = None) -> None:
    """Write via a temporary file and a rename, so a concurrent reader never sees half a file.

    A symlinked file (dotfile managers) is written through to its target, and the file's permissions are kept.
    newline="" writes the line endings in text exactly as they are. A new file is readable by this user only (POSIX mode
    0600), and so is the temporary one from the moment it exists: settings may hold keys. Windows ignores the mode.
    """
    path = path.resolve() if path.is_symlink() else path
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0)
        with open(os.open(tmp, flags, 0o600), "w", encoding="utf-8", newline=newline) as f:
            f.write(text)
        if path.exists():
            os.chmod(tmp, path.stat().st_mode)
        move(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def move(source: Path, target: Path, check: Callable[[], None] = lambda: None) -> None:
    """os.replace, tried for a second: Windows refuses it while another program reads the file, which takes a moment.
    check runs before each try and may raise."""
    for wait in (0.01, 0.02, 0.05, 0.1, 0.2, 0.5, None):
        check()
        try:
            return os.replace(source, target)
        except PermissionError:
            if os.name != "nt" or wait is None:
                raise
            time.sleep(wait)
