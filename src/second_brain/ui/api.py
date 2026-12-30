"""What the notes window asks and changes. It is for the owner of the notes: the memory tools of AI tools have no part in it."""

from __future__ import annotations

import re
from pathlib import Path

from .. import __version__, edits, trash
from ..api import ServerMemory
from ..config import settings_path
from ..settings import GLOBAL, Config
from ..store import LockedError
from .server import Page, Refused, text

PAGE_SIZE = 60
LONG = 120_000   # characters; more would not fit into one request, whatever the script it is written in


def page(command: str = "second-brain open") -> Page:
    return Page("Titrate Second Brain", command, 8769, "notes-ui.json", (Path(__file__).with_name("window"),))


def project_name(ns: str) -> str:
    """How the window calls a namespace: the project's folder or repository."""
    if ns == GLOBAL:
        return "Every project"
    kind, _, rest = ns.partition(":")
    name = re.split(r"[\\/]", rest.rstrip("\\/") if kind in ("path", "team") else ns)[-1] or ns
    return f"{name} (shared)" if kind == "team" else name


def state(cfg: Config) -> str:
    """Differs when an open window works with other settings, or with another version of this program, than a new one would."""
    file = settings_path()
    used = [__version__, str(cfg.data_dir), file.read_text(encoding="utf-8", errors="replace") if file.is_file() else ""]
    return edits.digest("\0".join(used).encode())


class NotesApi:
    def __init__(self, cfg: Config) -> None:
        self.cfg, self.memory, self.state = cfg, ServerMemory(cfg), state(cfg)
        self.routes = {("GET", "/api/notes"): self.notes, ("GET", "/api/note"): self.note, ("GET", "/api/forgotten"): self.forgotten}
        for name in ("add", "edit", "restore", "forget", "put_back"):
            self.routes["POST", f"/api/note/{name}"] = self._saves(getattr(self, name))

    def warm(self) -> None:
        self.memory.projects()

    def _saves(self, work):
        """Says in words why something could not be saved, and that nothing was lost."""
        def words(exc: Exception) -> str:
            return str(exc)[:1].upper() + str(exc)[1:]

        def answer(data: dict) -> dict:
            try:
                return work(data)
            except (edits.Changed, LockedError) as exc:
                raise Refused(words(exc), 409 if isinstance(exc, edits.Changed) else 423) from None
            except LookupError as exc:
                raise Refused(words(exc), 404) from None
            except ValueError as exc:
                raise Refused(words(exc)) from None
            except OSError as exc:
                raise Refused(f"The file could not be written: {exc.strerror or type(exc).__name__}", 507) from None
        return answer

    def notes(self, data: dict) -> dict:
        """The projects with notes, and one page of the notes in one or all of them, newest first or best match first."""
        counts = self.memory.projects()
        project, words, start = text(data, "project", 1000), text(data, "q", 500).strip(), text(data, "from", 9)
        if project and project not in counts:
            project = ""
        found = self.memory.browse([project] if project else list(counts), words, PAGE_SIZE, int(start) if start.isdigit() else 0)
        for item in found["items"]:
            item["project"] = project_name(item["namespace"])
        projects = [{"id": ns, "name": project_name(ns), "notes": n} for ns, n in counts.items()]
        return {**found, "project": project, "forgotten": len(trash.entries(self.cfg)),
                "projects": sorted(projects, key=lambda p: (p["id"] != GLOBAL, p["name"].casefold()))}

    def note(self, data: dict) -> dict:
        try:
            note = self.memory.open(text(data, "id", 2000), text(data, "version", 40) or None)
        except (LookupError, FileNotFoundError):
            raise Refused("This note is no longer there.", 404) from None
        except OSError as exc:
            raise Refused(f"The file could not be read: {exc.strerror or type(exc).__name__}") from None
        if len(note["body"]) > LONG:
            note.update(body=note["body"][:LONG], fixed="It is too long to change here: open the file in an editor")
        return {**note, "project": project_name(note["namespace"])}

    def add(self, data: dict) -> dict:
        project = text(data, "project", 1000) or GLOBAL
        title, body = text(data, "title").strip(), text(data, "body", LONG).strip()
        if not title or not body:
            raise Refused("A note needs a title and some text.")
        return self.memory.add(project, title, body)

    def edit(self, data: dict) -> dict:
        return self.memory.edit(text(data, "id", 2000), text(data, "seen", 64), text(data, "title", 1000), text(data, "body", LONG))

    def restore(self, data: dict) -> dict:
        return self.memory.restore(text(data, "id", 2000), text(data, "seen", 64), text(data, "version", 40))

    def forget(self, data: dict) -> dict:
        name = text(data, "id", 2000)
        self.memory.open(name)   # an id and nothing else: a title could be another note's by now
        return {k: v for k, v in self.memory.forget(name).items() if k in ("id", "title", "entry", "replaced", "warnings")}

    def put_back(self, data: dict) -> dict:
        done = self.memory.put_back(entry=text(data, "entry", 300) or "?")   # never just the latest one
        return {k: v for k, v in done.items() if k in ("id", "title", "warnings")}

    def forgotten(self, data: dict) -> dict:
        return {"notes": [{"entry": e["entry"], "title": e["title"], "at": e["forgotten"]} for e in trash.entries(self.cfg)[:200]]}
