"""Forgetting a note and taking that back. A forgotten note moves to the trash folder beside the notes; nothing here
deletes one for good, and no AI tool can reach this: only the command line does."""

from __future__ import annotations

import contextlib
import datetime as dt
import json
import os
from pathlib import Path

from . import notes, team
from .settings import Config, safe_name, shown

FOLDER = "trash"
RECORD = "from.json"


def _root(cfg: Config) -> Path:
    return cfg.data_dir / FOLDER


def move(cfg: Config, note: dict) -> dict:
    """Move one note, as relations.find gives it, to the trash."""
    path, ns = Path(note["path"]), note["namespace"]
    if team.is_team(ns):
        raise ValueError(f"{shown(path)} is a shared note of its project: delete the file there and commit that")
    if not any(path.is_relative_to(d) for d in (cfg.write_dir(ns), cfg.data_dir / "notes" / safe_name(ns))):
        raise ValueError(f"{shown(path)} is in a folder of yours that is only searched here: delete the file there")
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
    try:
        # the record first: a note in the trash without one could not be taken back
        os.replace(notes._durable_tmp(folder, json.dumps(entry, indent=1).encode()), folder / RECORD)
        notes.copy_durable(source, copy)
        source.unlink()
    except OSError:   # the note is still in its place, so no second copy may stay behind
        if source.exists():
            _drop(folder, copy)
        raise
    return {**entry, "trash": str(copy)}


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
            entry["trash"] = str(record.parent / Path(entry["path"]).name)
            if Path(entry["trash"]).is_file():
                out.append(entry)
    return sorted(out, key=lambda e: (e["forgotten"], e["trash"]), reverse=True)


def put_back(cfg: Config, name: str | None = None) -> dict:
    """Return the latest forgotten note, or the latest one with this id, title or file name, to where it was."""
    found = entries(cfg)
    if name:
        want = name.strip().casefold()
        found = [e for e in found if want in {e["id"].casefold(), e["title"].casefold(), Path(e["path"]).name.casefold(),
                                              Path(e["path"]).stem.casefold()}]
    if not found:
        raise LookupError(f"no forgotten note is called {name!r}" if name else "no note has been forgotten")
    entry = found[0]
    copy, path = Path(entry["trash"]), cfg.data_dir / entry["path"]   # an absolute path stays as it is
    allowed = [cfg.data_dir / "notes", *(p.write_dir for p in cfg.projects.values() if p.write_dir)]
    if not any(Path(os.path.normpath(path)).is_relative_to(d) for d in allowed):   # a trash folder may come from elsewhere
        raise ValueError(f"not put back: {shown(path)} is not in a notes folder; the note is at {shown(copy)}")
    if Path(entry["path"]).is_absolute() and not path.parent.is_dir():   # a missing mount must not be made up
        raise ValueError(f"not put back: the folder {shown(path.parent)} is not there")
    if not notes.copy_new(copy.read_bytes(), path, copy.stat().st_mtime_ns):
        raise ValueError(f"not put back: {shown(path)} exists again; the forgotten note is still at {shown(copy)}")
    _drop(copy.parent, copy)
    return {**entry, "path": str(path)}
