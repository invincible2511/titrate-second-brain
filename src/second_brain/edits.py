"""Changing a note in place, for its owner's own window. No memory tool can reach this: AI tools only ever add notes.

What was there before is kept, a note that changed since it was opened is never overwritten, and everything else in the file,
such as fields this program does not know, stays as it was.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import hashlib
import json
import os
import re
import shutil
from pathlib import Path

from . import notes, team
from .files import move
from .settings import Config, safe_name, shown

FOLDER = "history"
RECORD = "note.json"
KEEP = 50   # earlier versions of one note
UNSAFE = "this note is written in a way that cannot be changed safely here: open the file in an editor"


class Changed(Exception):
    """The note is no longer the one that was opened."""


def fixed(cfg: Config, ns: str, path: Path) -> str:
    """Why this program does not change or move a note, or nothing when it may."""
    if team.is_team(ns):
        return f"{shown(path)} is a shared note of its project"
    if not any(path.is_relative_to(d) for d in (cfg.write_dir(ns), cfg.data_dir / "notes" / safe_name(ns))):
        return f"{shown(path)} is in a folder of yours that is only searched here"
    return ""


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def text_of(body: str) -> str:
    """The part of a note a person edits: without the blank lines around it, and with plain line ends."""
    return body.replace("\r\n", "\n").strip("\n")


def revise(text: str, stem: str, title: str, body: str) -> str:
    """The text of a note file with another title and body. ValueError when that would change anything else."""
    mark = "\ufeff" if text.startswith("\ufeff") else ""
    text = text[len(mark):]
    old = notes.parse(text, stem)
    title, body = notes._one_line(title), text_of(body).rstrip()
    if not title:
        raise ValueError("a note needs a title")
    eol = "\r\n" if text.count("\r\n") * 2 > text.count("\n") else "\n"
    head, rest = text[:len(text) - len(old.body)], old.body
    if body != text_of(rest).rstrip():
        blank = re.match(r"(?:\r?\n)*", rest)[0]
        rest = blank + body.replace("\n", eol) + eol
        if head and not head.endswith("\n"):   # the file ended at its closing line
            head += eol
    if title != old.title:
        if re.search(r"^title[ \t]*:.*\n[ \t]+\S", head, re.M | re.I):   # its title goes on in the next line
            raise ValueError(UNSAFE)
        line = f"title: {notes._yaml_str(title)}"
        if not head:
            head = f"---{eol}{line}{eol}---{eol}{eol}"
        elif re.search(r"^title[ \t]*:", head, re.M | re.I):
            head = re.sub(r"^title[ \t]*:.*?(?=\r?$)", lambda _: line, head, count=1, flags=re.M | re.I)
        else:
            head = re.sub(r"^---\r?\n", lambda m: f"{m[0]}{line}{eol}", head, count=1)
    new = head + rest
    now = notes.parse(new, stem)

    def others(note: notes.Note) -> dict:
        return {k: v for k, v in note.meta.items() if k != "title"}

    kept_title = now.title == title or (title == old.title and "title" not in old.meta and "name" not in old.meta)
    if not kept_title or others(now) != others(old) or text_of(now.body).rstrip() != body:
        raise ValueError(UNSAFE)
    return mark + new


def folder_of(cfg: Config, path: Path) -> Path:
    """Where the earlier versions of the note in this file are, also after the whole data folder moved elsewhere."""
    with contextlib.suppress(ValueError):
        path = path.relative_to(cfg.data_dir)
    return cfg.data_dir / FOLDER / f"{notes.slug(path.stem)}-{digest(path.as_posix().encode())[:16]}"


def replace(cfg: Config, note: dict, seen: str, new: bytes) -> str | None:
    """Put new in the place of a note, as relations.find gives it, if the file is still the one whose digest is seen.
    Returns the name of the version that keeps the old text, or None when nothing had to change."""
    path = Path(note["path"])
    if why := fixed(cfg, note["namespace"], path):
        raise ValueError(f"{why}: change the file there")
    if path.is_symlink():
        raise ValueError(f"{shown(path)} is a link to another file: change that file")
    old = path.read_bytes()
    if digest(old) != seen:
        raise Changed(f"{shown(path)} was changed since you opened it")
    if new == old:
        return None
    folder = folder_of(cfg, path)
    if not (folder / RECORD).exists():
        record = json.dumps({"id": note["id"], "path": str(path)}, indent=1).encode()
        os.replace(notes._durable_tmp(folder, record), folder / RECORD)
    at = dt.datetime.now(dt.timezone.utc)
    while not notes.copy_new(old, kept := folder / f"{at:%Y%m%d-%H%M%S-%f}.md", path.stat().st_mtime_ns):
        at += dt.timedelta(microseconds=1)

    def same() -> None:   # another program does not know our lock, so look once more
        if digest(path.read_bytes()) != seen:
            raise Changed(f"{shown(path)} was changed since you opened it")

    tmp = None
    try:
        tmp = notes._durable_tmp(path.parent, new)
        shutil.copymode(path, tmp)
        move(tmp, path, same)
    except BaseException:   # the note is as it was, so this would be a version of nothing
        with contextlib.suppress(OSError):
            kept.unlink()
        raise
    finally:
        if tmp:
            tmp.unlink(missing_ok=True)
    notes.fsync_dir(path.parent)
    for name in versions(cfg, note)[KEEP:]:
        (folder / f"{name}.md").unlink(missing_ok=True)
    return kept.stem


def versions(cfg: Config, note: dict) -> list[str]:
    """The names of a note's earlier versions, latest first. A name says when that version was replaced, in UTC."""
    return sorted((p.stem for p in folder_of(cfg, Path(note["path"])).glob("*.md")), reverse=True)


def version(cfg: Config, note: dict, name: str) -> bytes:
    if name not in versions(cfg, note):
        raise LookupError("there is no such earlier version")
    return (folder_of(cfg, Path(note["path"])) / f"{name}.md").read_bytes()
