"""How notes relate: finding one by its name, [[links]] between them, and near copies. Read only.

Links are worked out from the search index when a note is opened, not stored: the index keeps the layout other versions
and programs share, and a link can never be out of date.
"""

from __future__ import annotations

import re
import sqlite3
from collections import Counter
from difflib import SequenceMatcher
from itertools import islice

from .files import short_title
from .query import STOP, hidden_rule, in_list

LINK = re.compile(r"\[\[([^\[\]\r\n]{1,300})\]\]")
MAX_LINKS = 20          # listed per note and direction: every one costs the reader tokens
MAX_LOOKED = 200        # link targets, or notes that mention a name, looked at for one note
# Near copies: the same words in the same order, up to this share. Reworded notes on one subject are for `review`.
SAME = 0.92
CANDIDATES = 10
QUERY_WORDS = 12
ORDER_LIMIT = 2000      # words; above this only the words are compared, not their order, which would take seconds
NEGATIONS = frozenset("cannot cant didnt doesnt dont isnt never no nor not shouldnt without wont".split())


def find(db: sqlite3.Connection, name: str, namespaces: list[str]) -> list[dict]:
    """The notes called name: by id, else by file name or title in any letter case, newest first."""
    name = name.strip()
    stem = name[:-3] if name.lower().endswith(".md") else name
    rows = db.execute(
        "SELECT id, ns, title, stem, path, supersedes FROM notes WHERE (id = ? OR stem = ? COLLATE NOCASE"
        f" OR title = ? COLLATE NOCASE) AND ns IN ({in_list(namespaces)}) ORDER BY mtime_ns DESC, id",
        (name, stem, name, *namespaces)).fetchall()
    found = [dict(zip(("id", "namespace", "title", "stem", "path", "supersedes"), r)) for r in rows]
    return [n for n in found if n["id"] == name] or found


def _names(link: str) -> list[str]:
    """What a link may be calling a note, best first: [[note]], [[note|shown text]], [[note#heading]], [[folder/note]]."""
    target = link.split("|")[0].strip()
    names = [target]
    for cut in (target.split("#")[0].strip(), target.split("#")[0].split("/")[-1].strip()):
        if cut and cut not in names:
            names.append(cut)
    return names


def _target(db: sqlite3.Connection, link: str, ns: str, namespaces: list[str]) -> dict | None:
    """The note a link in a note of namespace ns leads to: one in the same namespace before one elsewhere."""
    for name in _names(link):
        found = find(db, name, namespaces)
        if found:
            return next((n for n in found if n["namespace"] == ns), found[0])
    return None


def links(db: sqlite3.Connection, nid: str, ns: str, body: str, namespaces: list[str]) -> list[dict]:
    """The notes that body links to; a link that leads nowhere is left out."""
    out: dict[str, dict] = {}
    for link in list(dict.fromkeys(LINK.findall(body)))[:MAX_LOOKED]:
        note = _target(db, link, ns, namespaces)
        if note and note["id"] != nid:
            out.setdefault(note["id"], {"id": note["id"], "title": short_title(note["title"])})
            if len(out) == MAX_LINKS:
                break
    return list(out.values())


def linked_from(db: sqlite3.Connection, nid: str, title: str, stem: str, namespaces: list[str]) -> list[dict]:
    """The notes that link to this one, newest first, without those a newer note replaced."""
    names = {n for n in (nid, title, stem) if re.search(r"\w", n or "")}
    if not names:
        return []
    phrases = " OR ".join('"' + n.replace('"', '""') + '"' for n in sorted(names))
    rows = db.execute(
        "SELECT n.id, n.ns, n.title, n.stem, f.body FROM notes_fts f JOIN notes n ON n.rowid = f.rowid"
        f" WHERE notes_fts MATCH ? AND n.ns IN ({in_list(namespaces)}) AND instr(f.body, '[[') > 0 AND n.id != ?"
        " ORDER BY n.mtime_ns DESC, n.id LIMIT ?", (f"body : ({phrases})", *namespaces, nid, MAX_LOOKED))
    hidden, wanted, out = hidden_rule(db, namespaces), {n.casefold() for n in names}, []
    tried = 0
    for other, ns, other_title, other_stem, body in rows:
        if hidden(other, ns, other_stem, other_title):
            continue
        for link in dict.fromkeys(m[1] for m in islice(LINK.finditer(body), MAX_LOOKED)):
            if tried == MAX_LOOKED:   # each try reads the whole list of notes
                break
            if any(n.removesuffix(".md").casefold() in wanted or n == nid for n in _names(link)):
                tried += 1
                note = _target(db, link, ns, namespaces)
                if note and note["id"] == nid:
                    out.append({"id": other, "title": short_title(other_title)})
                    break
        if len(out) == MAX_LINKS:
            break
    return out


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", re.sub(r"['\u2018\u2019]", "", text).casefold())


def _said(title: str, body: str) -> list[str]:
    """The words of a note, once: a body often starts with its own title."""
    t, b = _words(title), _words(body)
    return b if b[:len(t)] == t else t + b


def _same(a: list[str], b: list[str]) -> bool:
    ca, cb = Counter(a), Counter(b)
    if 2 * (ca & cb).total() / (len(a) + len(b)) < SAME:
        return False
    only_a, only_b = ca - cb, cb - ca
    # another version, port, date or a "not" is another statement, however alike the rest is
    if any(w in NEGATIONS or any(c.isdigit() for c in w) for w in only_a + only_b):
        return False
    # and so is one word in place of another: staging for production, Redis for Postgres
    if not only_a.keys() <= STOP and not only_b.keys() <= STOP:
        return False
    return max(len(a), len(b)) > ORDER_LIMIT or SequenceMatcher(None, a, b, autojunk=False).ratio() >= SAME


def near_copy(db: sqlite3.Connection, namespaces: list[str], title: str, body: str) -> dict | None:
    """A current note that already says the same in nearly the same words, or None."""
    words = _said(title, body)
    # the longest words are the rarest as a rule, and nearly all of them are in a near copy
    asked = sorted(set(words), key=lambda w: (-len(w), w))[:QUERY_WORDS]
    if not asked:
        return None
    rows = db.execute(
        "SELECT n.id, n.ns, n.title, n.stem, f.body FROM notes_fts f JOIN notes n ON n.rowid = f.rowid"
        f" WHERE notes_fts MATCH ? AND n.ns IN ({in_list(namespaces)}) ORDER BY bm25(notes_fts) LIMIT ?",
        (" OR ".join(f'"{w}"' for w in asked), *namespaces, CANDIDATES)).fetchall()
    hidden = hidden_rule(db, namespaces)
    for nid, ns, old_title, stem, old_body in rows:
        if _same(words, _said(old_title, old_body)) and not hidden(nid, ns, stem, old_title):
            return {"id": nid, "title": short_title(old_title)}
    return None
