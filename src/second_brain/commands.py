"""What the commands about your notes do: add, forget, turn on or off, check, rebuild, back up, drill, read, review and
import.

Kept apart from cli.py, so the recall hook, which starts there on every request, never loads the store or SQLite.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import sqlite3
import sys
from pathlib import Path

from . import namespaces as nsmod
from . import notes, product
from .config import SettingsError, load_settings, set_flag, settings_path
from .files import display_path, printable, write_atomic
from .settings import Config, MemoryOff, load
from .store import DiskFullError, LockedError, Store, drill, exposed, file_lock

READ_TEXT_LIMIT = 1_000_000
LIST_LIMIT = 200
SEARCH_LIMIT = 50
TITLE_LIMIT = 80   # characters of the first line that `add` takes as the title


def _fail(message: str, code: int = 1) -> int:
    print(f"{product.NAME}: {message}", file=sys.stderr)
    return code


def _config(need_on: bool = True) -> Config:
    """Raises MemoryOff, SettingsError or ValueError; the callers turn those into one line for the user."""
    cfg = load()
    if need_on and not cfg.enabled:
        raise MemoryOff(f"memory is off; turn it on with: {product.COMMAND} on")
    return cfg


def _bad_settings(exc: Exception) -> str:
    return f"bad memory settings in {settings_path()}: {exc}"


def run(args: argparse.Namespace) -> int:
    action = args.command
    if action in ("on", "off"):
        return turn(action == "on")
    if action == "recall":
        return recall(args.state == "on")
    if action == "meaning":
        from .cli import _ask_yes

        return meaning(args.state == "on", lambda: args.yes or _ask_yes("Download it now?"))
    if action == "read":
        return read(args)
    try:
        cfg = _config(need_on=action != "where")
    except MemoryOff as exc:
        return _fail(str(exc))
    except (SettingsError, ValueError) as exc:
        return _fail(_bad_settings(exc), 2)
    try:
        if action == "where":
            d = os.path.abspath(args.dir)
            out = {"key": nsmod.project_key(d), "namespace": nsmod.resolve(cfg, d), "visible": nsmod.visible(cfg, d)}
            print(json.dumps(out))
            return 0
        if action == "import":
            return import_(cfg, args.path)
        if action == "review":
            return review(cfg, args)
        if action == "add":
            return add(cfg, args)
        if action == "forget":
            return forget(cfg, args)
        if action == "drill":  # never opens the live index
            out = drill(cfg)
        else:
            out = _with_store(cfg, action)
    except (LockedError, DiskFullError, RuntimeError, LookupError, ValueError, OSError) as exc:
        return _fail(str(exc))
    print(json.dumps(out, indent=2))
    return 0 if out.get("ok", True) else 1


def _line(text: str) -> str:
    """Text from a note as one harmless line in a terminal."""
    return " ".join(printable(text).split())


def _title(text: str) -> str:
    first = next((line.strip() for line in text.splitlines() if line.strip()), "")
    return first if len(first) <= TITLE_LIMIT else first[:TITLE_LIMIT].rsplit(" ", 1)[0].rstrip(" ,;:.") + " ..."


def add(cfg: Config, a: argparse.Namespace) -> int:
    from .api import ServerMemory

    text = " ".join(a.text)
    if a.file:
        if text:
            return _fail("give the text or --file, not both", 2)
        with open(a.file, encoding="utf-8-sig") as f:
            try:
                text = f.read(READ_TEXT_LIMIT + 1)
            except UnicodeDecodeError:
                return _fail(f"{a.file} is not UTF-8 text")
    elif not text:
        if sys.stdin.isatty():
            return _fail(f'say what to save: {product.COMMAND} add "Pin Kafka clients to 3.7"', 2)
        text = sys.stdin.read(READ_TEXT_LIMIT + 1)
    if len(text) > READ_TEXT_LIMIT:
        return _fail("that is over one million characters, too long for one note")
    text = text.removeprefix("\ufeff")
    n = notes.parse(text, "")   # piped Markdown may bring its own front matter
    body = n.body.strip()
    if not body:
        return _fail("nothing to save: the text is empty", 2)
    if not a.team and not a.globally and not nsmod.in_project(cfg, os.getcwd()):
        a.globally = True
    mem = ServerMemory(cfg)
    try:
        out = mem.write(a.title or n.title or _title(body), body, None if a.globally else os.getcwd(),
                        global_note=a.globally, team=a.team, type=a.type or n.meta.get("type"), owner=n.meta.get("owner"),
                        supersedes=n.supersedes, tags=notes.split_list(a.tags or n.meta.get("tags", "")),
                        description=n.meta.get("description"), copy_ok=a.anyway)
    finally:
        mem.close()
    if not out.get("saved", True):
        old = out["existing"]
        print(f"Not saved, this note already says the same: {_line(old['title'])}\n  {_line(old['id'])}\n"
              "To save it as well, add --anyway.")
        return 1
    where = "your notes for every project" if a.globally else "the project's shared notes, for you to commit" if a.team \
        else "your notes for this project"
    print(f"Saved in {where}: {printable(display_path(out['path']))}")
    if not a.team:
        print(f"To take it back: {product.COMMAND} forget {Path(out['path']).stem}")
    _warn(out["warnings"])
    return 0


def _warn(warnings: list[str]) -> None:
    for w in warnings:
        print(f"{product.NAME}: {w}", file=sys.stderr)


def forget(cfg: Config, a: argparse.Namespace) -> int:
    from . import trash
    from .api import ServerMemory

    name = " ".join(a.note)
    if a.list:
        gone = trash.entries(cfg)
        for e in gone:
            print(f"{e['forgotten'][:10]}  {_line(e['title'])}  ({_line(Path(e['path']).stem)})")
        print(f"To put one back: {product.COMMAND} forget --undo <name>" if gone else "No note has been forgotten.")
        return 0
    if not name and not a.undo:
        return _fail(f"say which note, by its title, file name or id: {product.COMMAND} forget <note>", 2)
    mem = ServerMemory(cfg)
    try:
        out = mem.put_back(name or None) if a.undo else mem.forget(name)
    finally:
        mem.close()
    if "several" in out:
        print(f"{len(out['several'])} notes are called that. Name one by its id:", file=sys.stderr)
        for n in out["several"]:
            print(f"  {_line(n['id'])}", file=sys.stderr)
        return 1
    if a.undo:
        print(f"Put back: {_line(out['title'])}\n  {printable(display_path(out['path']))}")
    else:
        print(f"Forgotten: {_line(out['title'])}\n  It is now at {printable(display_path(out['trash']))}\n"
              f"To put it back: {product.COMMAND} forget --undo")
        if out["replaced"]:
            print("It had replaced an older note, which search can show again.")
        if cfg.backup_dir:
            print(f"A copy may stay in your backups: {display_path(cfg.backup_dir)}")
    _warn(out["warnings"])
    return 0


def _with_store(cfg: Config, action: str) -> dict:
    try:
        store = Store(cfg)
    except LockedError:
        if action == "rebuild":
            raise
        store = Store(cfg, take_lock=False)  # a server is running: read its index as it stands, read only
    try:
        if action == "rebuild":
            return store.rebuild()
        if action == "backup":
            with file_lock(cfg.data_dir / "backup.lock") as mine:
                if not mine:
                    raise RuntimeError("another process is backing up these notes right now; try again when it is done")
                return store.backup()
        store.refresh(force=True)
        free, warnings = store.disk_check()
        warnings += [w for w in [exposed(cfg.data_dir)] if w]
        return {"read_only": not store.locked, "counts": store.counts(), "free_gb": round(free, 1),
                "warnings": warnings, "recovered": store.recovered, **store.health()}
    finally:
        store.close()


def turn(on: bool) -> int:
    path = settings_path()
    try:
        settings = load_settings(strict=True)
        memory = settings.get("memory", {})
        if not isinstance(memory, dict):
            raise ValueError("memory must be a table: [memory]")
        wanted = {**settings, "memory": {**memory, "enabled": on}}
        cfg = load(wanted) if on else None  # turning off must work even when other memory settings are wrong
        if memory.get("enabled", product.ON) is not on:
            text = path.read_bytes().decode("utf-8") if path.exists() else None
            try:
                new = set_flag(text, "memory", "enabled", on)
            except ValueError as exc:
                return _fail(f"{path}: {exc}", 2)
            path.parent.mkdir(parents=True, exist_ok=True)
            write_atomic(path, new, newline="")
        elif not on:
            print("Memory is already off.")
            return 0
    except (SettingsError, ValueError, OSError) as exc:
        return _fail(_bad_settings(exc), 2)
    if not on:
        with contextlib.suppress(Exception):
            cfg = load(wanted)
        where = display_path(cfg.data_dir) if cfg else "their folder"
        print(f"Memory is off. Your notes stay in {where}; turn it back on with: {product.COMMAND} on")
        return 0
    count = None
    try:
        store = Store(cfg)
        try:
            store.refresh(force=True)
            count = sum(store.counts().values())
        finally:
            store.close()
    except LockedError:
        pass  # a running server keeps the index
    except Exception as exc:
        print(f"{product.NAME}: memory is on, but its folder could not be opened: {exc}", file=sys.stderr)
    print(f"Memory is on: {'' if count is None else f'{count} notes '}in {display_path(cfg.data_dir)}.")
    print("Notes are Markdown files on this machine; nothing is sent anywhere.")
    print(f"To bring in another memory folder, such as an old computer's: {product.COMMAND} import <folder>")
    if cfg.recall:
        print(f"Once connected, Claude Code is pointed to notes that match a prompt; to stop that: {product.COMMAND} recall off")
    return 0


def _switch(key: str, on: bool, default: bool) -> dict:
    """Change only this line of the settings, and return the [memory] table as it was."""
    path = settings_path()
    memory = load_settings(strict=True).get("memory", {})
    if not isinstance(memory, dict):
        raise ValueError("memory must be a table: [memory]")
    if memory.get(key, default) is not on:
        text = path.read_bytes().decode("utf-8") if path.exists() else None
        new = set_flag(text, "memory", key, on)
        path.parent.mkdir(parents=True, exist_ok=True)
        write_atomic(path, new, newline="")
    return memory


def recall(on: bool) -> int:
    """Note pointers in the Claude Code hook."""
    try:
        memory = _switch("recall", on, True)
    except (SettingsError, ValueError, OSError) as exc:
        return _fail(_bad_settings(exc), 2)
    if not on:
        print("Recall is off: the Claude Code hook no longer points to your notes. Back on with: "
              f"{product.COMMAND} recall on")
    elif memory.get("enabled", product.ON) is not True:
        print(f"Recall is on; it starts when memory does: {product.COMMAND} on")
    else:
        print("Recall is on: the Claude Code hook points to at most 3 notes that clearly match a prompt.")
    return 0


def meaning(on: bool, agree) -> int:
    """agree: asks the person whether to download."""
    from . import meaning as by_meaning
    from .look import mark, say

    try:
        if not on:
            _switch("meaning", False, False)
            gone = by_meaning.remove()
            say("Search by meaning is off. Searches look for words again, as before.")
            if not gone:
                say("Some of its files are still in use. Close your AI tools and run this again to delete them too.")
            return 0
        cfg = _config()
        if why := by_meaning.unfit():
            return _fail(f"search by meaning is not on: {why}")
        if not by_meaning.ready():
            say("Search by meaning also finds notes that share no words with your question. It works best with notes in English.")
            say("A small language model does this on your computer, so your notes and questions stay here.")
            say(f"It is a download of {by_meaning.DOWNLOAD} from PyPI and Hugging Face, and takes 160 MB on disk and 150 MB of memory while you search.")
            if not agree():
                print("Nothing changed.")
                return 1
        by_meaning.install(say)
        with contextlib.suppress(LockedError):   # a running server keeps the index up to date
            store = Store(cfg)
            try:
                store.refresh(force=True)
            finally:
                store.close()
        store = Store(cfg, take_lock=False)   # reading takes a while, and AI tools may want to save a note meanwhile
        try:
            count = by_meaning.read_all(store, lambda done, all_: print(f"\rReading your notes: {done} of {all_}", end="", flush=True) if sys.stdout.isatty() else None)
        finally:
            store.close()
        _switch("meaning", True, False)
    except MemoryOff as exc:
        return _fail(str(exc))
    except (SettingsError, ValueError) as exc:
        return _fail(_bad_settings(exc), 2)
    except (OSError, RuntimeError, sqlite3.Error) as exc:
        return _fail(f"search by meaning is not on: {exc}")
    print("\r" + " " * 50 + "\r" if sys.stdout.isatty() else "", end="")
    say(f"{mark('good')} Search by meaning is on for {count} note{'s' * (count != 1)}. Restart your AI tools.")
    return 0


def import_(cfg: Config, path: str) -> int:
    from .api import import_notes

    out = import_notes(cfg, path)
    print(f"Imported from {display_path(out['source'])} into {display_path(cfg.data_dir)}")
    print(f"  copied        {out['copied']}")
    print(f"  already here  {out['unchanged']}")
    if out["conflicts"]:
        print(f"  not copied, a different note already has the name: {len(out['conflicts'])}")
        print("".join(f"    {c}\n" for c in out["conflicts"]), end="")
    for s in out["skipped"]:
        print(f"  skipped {s}")
    if out["unmatched"]:
        print(f"  no folder maps to these namespaces yet, so search will not find their notes: "
              f"{', '.join(out['unmatched'])}")
        print(f"  copy their [memory.projects.<name>] tables from the other settings file into "
              f"{display_path(settings_path())}")
    indexed = out["indexed"]
    if "error" in indexed:
        print(f"Index not updated now ({indexed['error']}); it catches up the next time memory opens.")
    else:
        print(f"Index: {indexed.get('added', 0)} added, {indexed.get('changed', 0)} changed")
    return 1 if out["conflicts"] or out["skipped"] else 0


def review(cfg: Config, a: argparse.Namespace) -> int:
    """Read only: the index as it stands (never locked, refreshed or swept) and usage. Exit 0 whatever it finds."""
    from . import review as rv
    from .files import cache_dir

    days = a.days or cfg.fade_days or 180
    notes, warnings = [], []
    try:
        if not cfg.db_path.exists():
            warnings.append(f"the index is not built yet: {product.COMMAND} check")
        store = Store(cfg, take_lock=False)
        try:
            with store._mu:
                notes = rv.read_notes(store.db)
        finally:
            store.close()
    except Exception as e:
        warnings.append(f"index unreadable ({type(e).__name__}: {e}); try: {product.COMMAND} check")
    out = rv.review(cfg, notes, rv.snapshot(cfg, cache_dir()), days)
    out["warnings"] = warnings + out["warnings"]
    print(json.dumps(out, indent=2) if a.json else rv.render(out))
    return 0


def _read_error(message: str) -> int:
    print(json.dumps({"ok": False, "error": message}))
    return 1


def read(a: argparse.Namespace) -> int:
    """One JSON object on stdout, errors included. Refreshes the index first unless another process holds the store,
    then reads it as it stands, so it works beside a running server."""
    store = None
    try:
        try:
            cfg = _config()
        except MemoryOff:
            raise
        except Exception as e:
            raise RuntimeError(f"bad settings: {e}") from e
        if getattr(a, "limit", 0) < 0 or getattr(a, "offset", 0) < 0:
            return _read_error("limit and offset must be non-negative")
        if a.op == "search" and sum(not ch.isspace() for ch in a.q) < 2:
            return _read_error("query too short")
        try:
            store = Store(cfg)
            store._safe_refresh(force=True)  # notes added or edited by hand since
        except LockedError:
            if not cfg.db_path.exists():
                return _read_error(f"index missing: {cfg.db_path}; build it with: {product.COMMAND} rebuild")
            store = Store(cfg, take_lock=False)
        if a.op == "meta":
            counts = store.counts(None)
            out = {"namespaces": counts, "types": store.types(None), "total": sum(counts.values())}
        else:
            namespaces = a.ns or list(store.counts(None))
            if a.op == "list":
                out = {**store.list(namespaces, a.type, a.limit, a.offset, a.superseded),
                       "limit": max(1, min(int(a.limit), LIST_LIMIT))}
            elif a.op == "search":
                out = {"items": store.search(a.q, namespaces, a.limit, a.type, a.superseded, with_modified=True),
                       "limit": max(1, min(int(a.limit), SEARCH_LIMIT))}
            else:
                note = store.get(a.id, namespaces, max_chars=READ_TEXT_LIMIT, with_modified=True)
                text = note["text"]
                truncated = len(text) > READ_TEXT_LIMIT
                out = {"note": {**note, "text": text[:READ_TEXT_LIMIT]} if truncated else note,
                       "truncated": truncated}
                with contextlib.suppress(Exception):   # an open, like memory_get's; never fails the read
                    from .usage import record

                    record(cfg, "opened", [note["id"]])
        print(json.dumps({"ok": True, **out}))
        return 0
    except Exception as e:
        return _read_error(str(e).strip() or type(e).__name__)
    finally:
        if store is not None:
            with contextlib.suppress(Exception):
                store.close()
