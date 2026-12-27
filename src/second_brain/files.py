"""Paths and safe file writes. Cheap to import, since the recall hook uses it on every request."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

from . import product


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


def notes_text(count: int) -> str:
    return f"{count:,} note{'s' * (count != 1)}"


def cache_dir() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        return base / product.FOLDER / "Cache"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / product.FOLDER
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / product.FOLDER


def write_atomic(path: Path, text: str, newline: str | None = None, private: bool = False) -> None:
    """Write via a temporary file and a rename, so a concurrent reader never sees half a file.

    A symlinked file (dotfile managers) is written through to its target, and the file's permissions are kept.
    newline="" writes the line endings in text exactly as they are. private: a new file is readable by this user
    only (POSIX mode 0600, set as the file is created, before any content is in it); Windows ignores it.
    """
    path = path.resolve() if path.is_symlink() else path
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0)
        with open(os.open(tmp, flags, 0o600 if private else 0o666), "w", encoding="utf-8", newline=newline) as f:
            f.write(text)
        if path.exists():
            os.chmod(tmp, path.stat().st_mode)
        for wait in (0.01, 0.02, 0.05, 0.1, 0.2, 0.5, None):
            try:
                os.replace(tmp, path)
                break
            except PermissionError:   # Windows, while another program reads the file, which takes a moment
                if os.name != "nt" or wait is None:
                    raise
                time.sleep(wait)
    finally:
        tmp.unlink(missing_ok=True)
