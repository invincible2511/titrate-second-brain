"""Changing a note in place: nothing is lost, nothing else in the file changes, and no memory tool can do it."""

import os
import random
from pathlib import Path

import pytest

from second_brain import edits, notes
from second_brain.api import Memory, ServerMemory
from second_brain.settings import GLOBAL


@pytest.fixture
def memory(make_cfg):
    mem = Memory(make_cfg())
    yield mem
    mem.close()


@pytest.fixture
def note(memory):
    """Saves a note and returns its id, or puts exactly this text in a file of its own."""
    def make(text=None, title="Deploy", body="On Tuesdays.", name="deploy.md"):
        if text is None:
            return memory.write(title, body, global_note=True, copy_ok=True)["id"]
        path = memory.cfg.write_dir(GLOBAL) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode() if isinstance(text, str) else text)
        memory.store.refresh(force=True)
        [found] = memory.store.find(path.stem)
        return found["id"]
    return make


def path_of(memory, nid):
    return Path(memory.open(nid)["path"])


def test_an_edit_changes_the_note_and_the_search(memory, note):
    nid = note()
    seen = memory.open(nid)
    assert (seen["title"], seen["body"], seen["fixed"], seen["versions"]) == ("Deploy", "On Tuesdays.", "", [])
    out = memory.edit(nid, seen["seen"], "Deploy day", "On Fridays.\n\nAsk first.")
    after = memory.open(nid)
    assert (after["title"], after["body"], after["seen"]) == ("Deploy day", "On Fridays.\n\nAsk first.", out["seen"])
    assert [r["id"] for r in memory.search("fridays")["results"]] == [nid]
    assert memory.search("tuesdays")["results"] == []


def test_a_note_changed_elsewhere_is_never_overwritten(memory, note):
    nid = note()
    seen, path = memory.open(nid)["seen"], path_of(memory, nid)
    path.write_text("From my editor.\n", encoding="utf-8")
    with pytest.raises(edits.Changed):
        memory.edit(nid, seen, "Deploy", "From the window.")
    assert path.read_text(encoding="utf-8") == "From my editor.\n"


def test_a_change_in_the_last_moment_is_noticed_too(memory, note, monkeypatch):
    nid = note()
    seen, path = memory.open(nid)["seen"], path_of(memory, nid)
    real = edits.shutil.copymode

    def meanwhile(*args):
        path.write_text("From my editor.\n", encoding="utf-8")
        return real(*args)

    monkeypatch.setattr(edits.shutil, "copymode", meanwhile)
    with pytest.raises(edits.Changed):
        memory.edit(nid, seen, "Deploy", "From the window.")
    assert path.read_text(encoding="utf-8") == "From my editor.\n"
    assert [p.name for p in path.parent.iterdir()] == [path.name]


def test_every_edit_can_be_undone_byte_for_byte(memory, note):
    nid = note("---\r\ntitle: Deploy\r\nmood: calm\r\n---\r\nOn Tuesdays.   \r\n")
    path = path_of(memory, nid)
    first = path.read_bytes()
    seen = memory.edit(nid, memory.open(nid)["seen"], "Deploy", "On Fridays.")["seen"]
    second = path.read_bytes()
    [version] = memory.open(nid)["versions"]
    assert memory.open(nid, version)["body"].strip() == "On Tuesdays." and memory.open(nid, version)["seen"] == seen
    memory.restore(nid, seen, version)
    assert path.read_bytes() == first
    newest = memory.open(nid)["versions"][0]
    memory.restore(nid, memory.open(nid)["seen"], newest)
    assert path.read_bytes() == second
    with pytest.raises(LookupError):
        memory.restore(nid, memory.open(nid)["seen"], "../../secret")


@pytest.mark.parametrize(("text", "title", "body", "want"), [
    # what this program does not know stays, in its place
    ("---\nmood: calm\ntitle: A\nmeta:\n  type: decision\ntags: [x, \"y, z\"]\n---\n\nOld.\n", "B: c", "New.",
     "---\nmood: calm\ntitle: \"B: c\"\nmeta:\n  type: decision\ntags: [x, \"y, z\"]\n---\n\nNew.\n"),
    ("---\r\ntitle: A\r\n---\r\nOld.\r\n", "A", "One\ntwo", "---\r\ntitle: A\r\n---\r\nOne\r\ntwo\r\n"),
    ("---\nname: a-b\n---\nOld.\n", "A b", "Old.", "---\ntitle: A b\nname: a-b\n---\nOld.\n"),
    ("Old.\n", "New title", "Old.", "---\ntitle: New title\n---\n\nOld.\n"),
    ("# Head\n\nOld.\n", "Head", "# Other head\n\nOld.", "# Other head\n\nOld.\n"),
    ("---\ntitle: A\n---\n\nSame.  \n\n\n", "A", "Same.  ", "---\ntitle: A\n---\n\nSame.  \n\n\n"),
    ("---\ntitle: A\n---\n", "A", "Now there is text.", "---\ntitle: A\n---\nNow there is text.\n"),
])
def test_only_the_title_and_the_text_change(text, title, body, want):
    assert edits.revise(text, "deploy", title, body) == want


@pytest.mark.parametrize(("text", "title", "body"), [
    ("Old.\n", "deploy", "---\ntitle: Sneaky\n---\nText"),   # would become front matter
    ("---\ntitle: >-\n  A long\n  title\n---\nOld.\n", "B", "Old."),
    ("---\ntitle: A\n---\nOld.\n", "  ", "Old."),
])
def test_what_cannot_be_changed_safely_is_refused(text, title, body):
    with pytest.raises(ValueError):
        edits.revise(text, "deploy", title, body)


def test_random_notes_keep_their_fields_and_take_the_new_text():
    rng = random.Random(7)
    words = ["a", "b: c", "#x", "é", "[[link]]", "- item", "\"q\"", "'", "---", "  indented", "", "title: no", "\u2028", "\U0001f389"]
    changed = 0
    for _ in range(3000):
        eol = rng.choice(["\n", "\r\n"])
        meta = [f"{k}: {rng.choice(['x', '[a, b]', 'y z'])}" for k in rng.sample(["mood", "type", "tags", "name", "title"], rng.randint(0, 4))]
        text = (eol.join(["---", *meta, "---", ""]) if meta else "") + eol.join(rng.choices(words, k=rng.randint(0, 5))) + eol
        title, body = " ".join(rng.choices(words, k=2)), "\n".join(rng.choices(words, k=rng.randint(0, 5)))
        try:
            new = edits.revise(text, "stem", title, body)
        except ValueError:
            continue
        changed += 1
        old, now = notes.parse(text, "stem"), notes.parse(new, "stem")
        assert now.title == notes._one_line(title)
        assert edits.text_of(now.body).rstrip() == edits.text_of(body).rstrip()
        assert {k: v for k, v in now.meta.items() if k != "title"} == {k: v for k, v in old.meta.items() if k != "title"}
    assert changed > 2500


def test_links_by_the_old_title_are_told(memory, note):
    nid = note()
    other = note(title="Runbook", body="See [[Deploy]].")
    out = memory.edit(nid, memory.open(nid)["seen"], "Release", "On Tuesdays.")
    assert [n["id"] for n in out["unlinked"]] == [other]


def test_only_your_own_notes_can_be_changed(make_cfg, tmp_path):
    vault = tmp_path / "vault"
    vault.mkdir()
    (vault / "idea.md").write_text("An idea.\n", encoding="utf-8")
    mem = Memory(make_cfg(f"[memory.projects.global]\nsources = ['{vault}']\n"))
    try:
        [found] = mem.store.find("idea")
        opened = mem.open(found["id"])
        assert "only searched here" in opened["fixed"] and opened["body"] == "An idea."
        with pytest.raises(ValueError, match="only searched here"):
            mem.edit(found["id"], opened["seen"], "Idea", "Mine now.")
        assert (vault / "idea.md").read_text(encoding="utf-8") == "An idea.\n"
    finally:
        mem.close()


def test_a_link_and_a_file_that_is_not_utf8_are_left_alone(memory, note, tmp_path):
    latin = note(b"caf\xe9\n", name="latin.md")
    with pytest.raises(ValueError, match="UTF-8"):
        memory.edit(latin, memory.open(latin)["seen"], "latin", "coffee")
    nid = note()
    path, target = path_of(memory, nid), tmp_path / "target.md"
    os.replace(path, target)
    try:
        path.symlink_to(target)
    except OSError:
        pytest.skip("this account cannot make links")
    with pytest.raises(ValueError, match="link to another file"):
        memory.edit(nid, edits.digest(target.read_bytes()), "Deploy", "x")


def test_a_failed_save_leaves_the_note_as_it_was(memory, note, monkeypatch):
    nid = note()
    opened = memory.open(nid)
    path, before = Path(opened["path"]), Path(opened["path"]).read_bytes()

    def full(*_):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(edits.shutil, "copymode", full)
    with pytest.raises(OSError):
        memory.edit(nid, opened["seen"], "Deploy", "x")
    assert path.read_bytes() == before and [p.name for p in path.parent.iterdir()] == [path.name]


def test_only_so_many_versions_are_kept(memory, note, monkeypatch):
    monkeypatch.setattr(edits, "KEEP", 3)
    nid = note()
    seen = memory.open(nid)["seen"]
    for i in range(5):
        seen = memory.edit(nid, seen, "Deploy", f"Take {i}")["seen"]
    kept = memory.open(nid)["versions"]
    assert [memory.open(nid, v)["body"] for v in kept] == ["Take 3", "Take 2", "Take 1"]


def test_an_edit_works_beside_an_open_server(make_cfg):
    cfg = make_cfg()
    window, tool = ServerMemory(cfg), ServerMemory(cfg)
    try:
        nid = tool.write("Deploy", "On Tuesdays.", global_note=True)["id"]
        window.edit(nid, window.open(nid)["seen"], "Deploy", "On Fridays.")
        assert "On Fridays." in tool.get(nid)["text"]
    finally:
        window.close()
        tool.close()
