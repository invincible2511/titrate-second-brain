"""Forgetting a note and taking that back. A forgotten note moves to the trash folder beside the notes; nothing here
deletes one for good, and no memory tool can reach this: only the command line and the window do."""

from __future__ import annotations

import contextlib
import datetime as dt
import json
import os
from pathlib import Path

from . import edits, files, notes, team
from .settings import Config, shown

FOLDER = "trash"
RECORD = "from.json"


def _root(cfg: Config) -> Path:
    return cfg.data_dir / FOLDER


def move(cfg: Config, note: dict) -> dict:
    """Move one note, as relations.find gives it, to the trash."""
    path, ns = Path(note["path"]), note["namespace"]
    if why := edits.fixed(cfg, ns, path):
        raise ValueError(f"{why}: delete the file there" + (" and commit that" if team.is_team(ns) else ""))
    now = dt.datetime.now(dt.timezone.utc)
    with contextlib.suppress(ValueError):   # so an undo still works after the whole folder moved to another computer
        path = path.relative_to(cfg.data_dir)
    _root(cfg).mkdir(mode=0o700, parents=True, exist_ok=True)
    base = f"{now:%Y%m%d-%H%M%S}-{notes.slug(note['stem'])}"
    n = 1
    while True:
        folder = _root(cfg) / (base if n == 1 else f"{base}-{n}")
        try:
            folder.mkdir(mode=0o700)
            break
        except FileExistsError:
            n += 1
    entry = {"id": note["id"], "title": note["title"], "path": path.as_posix(), "forgotten": now.isoformat()}
    source, copy = cfg.data_dir / path, folder / path.name
    past, aside = edits.folder_of(cfg, source), folder / edits.FOLDER
    try:
        # the record first: a note in the trash without one could not be taken back
        os.replace(notes._durable_tmp(folder, json.dumps(entry, indent=1).encode()), folder / RECORD)
        notes.copy_durable(source, copy)
        if past.is_dir():   # along with the note: another one may get its file name
            files.move(past, aside)
        source.unlink()
    except OSError:   # the note is still in its place, so no second copy may stay behind
        if source.exists():
            if aside.is_dir():
                files.move(aside, past)
            _drop(folder, copy)
        raise
    return {**entry, "trash": str(copy), "entry": folder.name}


def _drop(folder: Path, note: Path) -> None:
    """Only the two files made here, so a folder that holds anything else stays."""
    with contextlib.suppress(OSError):
        note.unlink(missing_ok=True)
        (folder / RECORD).unlink(missing_ok=True)
        folder.rmdir()


def entries(cfg: Config) -> list[dict]:
    """What is in the trash, latest first; a folder without a readable record is not ours to show."""
    out = []
    for record in _root(cfg).glob(f"*/{RECORD}"):
        with contextlib.suppress(OSError, ValueError, KeyError, TypeError):
            entry = json.loads(record.read_text(encoding="utf-8"))
            entry = {k: str(entry[k]) for k in ("id", "title", "path", "forgotten")}
            entry["trash"], entry["entry"] = str(record.parent / Path(entry["path"]).name), record.parent.name
            if Path(entry["trash"]).is_file():
                out.append(entry)
    return sorted(out, key=lambda e: (e["forgotten"], e["trash"]), reverse=True)


def put_back(cfg: Config, name: str | None = None, entry: str | None = None) -> dict:
    """Return the latest forgotten note, or the latest one with this id, title or file name, to where it was. With entry,
    exactly that one, as `entries` names it: two forgotten notes may have the same id."""
    found = entries(cfg)
    if entry:
        found = [e for e in found if e["entry"] == entry]
        if not found:
            raise LookupError("this note is no longer in the trash")
    elif name:
        want = name.strip().casefold()
        found = [e for e in found if want in {e["id"].casefold(), e["title"].casefold(), Path(e["path"]).name.casefold(),
                                              Path(e["path"]).stem.casefold()}]
    if not found:
        raise LookupError(f"no forgotten note is called {name!r}" if name else "no note has been forgotten")
    chosen = found[0]
    copy, path = Path(chosen["trash"]), cfg.data_dir / chosen["path"]   # an absolute path stays as it is
    allowed = [cfg.data_dir / "notes", *(p.write_dir for p in cfg.projects.values() if p.write_dir)]
    if not any(Path(os.path.normpath(path)).is_relative_to(d) for d in allowed):   # a trash folder may come from elsewhere
        raise ValueError(f"not put back: {shown(path)} is not in a notes folder; the note is at {shown(copy)}")
    if Path(chosen["path"]).is_absolute() and not path.parent.is_dir():   # a missing mount must not be made up
        raise ValueError(f"not put back: the folder {shown(path.parent)} is not there")
    if not notes.copy_new(copy.read_bytes(), path, copy.stat().st_mtime_ns):
        raise ValueError(f"not put back: {shown(path)} exists again; the forgotten note is still at {shown(copy)}")
    aside, past = copy.parent / edits.FOLDER, edits.folder_of(cfg, path)
    if aside.is_dir():
        with contextlib.suppress(OSError):   # what cannot be moved stays in the trash folder
            past.mkdir(mode=0o700, parents=True, exist_ok=True)
            for old in aside.iterdir():
                files.move(old, past / old.name)
            aside.rmdir()
    _drop(copy.parent, copy)
    return {**chosen, "path": str(path)}
