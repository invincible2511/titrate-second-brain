"""Quick capture, near copies, links between notes, and forgetting with a way back."""

import io
import json
import os
import subprocess
import sys

import pytest

from second_brain import cli, commands, connect, notes, relations, trash
from second_brain import namespaces as nsmod
from second_brain.api import Memory, ServerMemory
from second_brain.files import TITLE_SHOWN
from second_brain.settings import GLOBAL

KAFKA = "Billing breaks on newer Kafka clients, so every service stays on the pinned version until the fix ships."


@pytest.fixture
def memory(make_cfg):
    mem = Memory(make_cfg())
    yield mem
    mem.close()


@pytest.fixture
def piped(monkeypatch):
    class Pipe(io.StringIO):
        def reconfigure(self, **_):
            pass

    return lambda text: monkeypatch.setattr(sys, "stdin", Pipe(text))


def note_files(cfg):
    return sorted((cfg.data_dir / "notes").rglob("*.md"))


# Quick capture

def test_add_saves_words_from_the_command_line(make_cfg, tmp_path, monkeypatch, capsys):
    cfg = make_cfg()
    monkeypatch.chdir(tmp_path)
    assert cli.main(["add", "Wombats", "dig", "burrows", "--type", "fact", "--tags", "animals, digging"]) == 0
    out = capsys.readouterr().out
    [path] = note_files(cfg)
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\ntitle: Wombats dig burrows\ntype: fact\n") and 'tags: ["animals", "digging"]' in text
    assert text.endswith("\n\nWombats dig burrows\n") and path.parent.name == GLOBAL
    assert "every project" in out and f"forget {path.stem}" in out


def test_add_in_a_repository_saves_for_that_project(make_cfg, tmp_path, git_repo, monkeypatch, capsys):
    cfg = make_cfg()
    repo = git_repo(tmp_path / "app", "https://github.com/you/app.git")
    (repo / "src").mkdir()
    monkeypatch.chdir(repo / "src")
    assert cli.main(["add", "Deploy on Tuesdays"]) == 0
    assert "for this project" in capsys.readouterr().out
    assert cli.main(["add", "--global", "Wombats dig"]) == 0
    assert {p.parent.name for p in note_files(cfg)} == {GLOBAL, "github%2Ecom%2Fyou%2Fapp"}
    monkeypatch.chdir(tmp_path)
    assert not nsmod.in_project(cfg, tmp_path)
    assert nsmod.in_project(cfg, git_repo(tmp_path / "no-remote", None))


@pytest.mark.skipif(os.name != "nt", reason="only Windows limits the length of a path")
def test_a_path_too_long_for_windows_says_what_to_do(memory, tmp_path):
    deep = tmp_path / ("a" * 60)
    deep.mkdir()
    ns = f"path:{deep}"
    if len(str(memory.cfg.write_dir(ns))) < 260:
        pytest.skip("the temporary folder is short here")
    try:
        memory.write("Deploy", "On Tuesdays.", project_dir=str(deep))
    except ValueError as exc:
        assert "short name" in str(exc) and "memory.projects" in str(exc)
    else:
        assert note_files(memory.cfg)   # long paths are switched on in this Windows


def test_add_reads_piped_markdown_with_its_front_matter(make_cfg, piped, capsys):
    cfg = make_cfg()
    piped("\ufeff---\ntype: runbook\ntags: [ops]\ndescription: When the queue is stuck\n---\n# Drain the queue\n\nStop, drain, start. \u00fcber\n")
    assert cli.main(["add"]) == 0
    text = note_files(cfg)[0].read_text(encoding="utf-8")
    assert "title: Drain the queue\n" in text and "type: runbook\n" in text and 'tags: ["ops"]' in text
    assert "description: When the queue is stuck\n" in text and "\u00fcber" in text and text.count("---") == 2


@pytest.mark.parametrize("text, title", [
    ("Short line\nMore below.", "Short line"),
    ("word " * 40, " ".join(["word"] * 16) + " ..."),
    ("x" * 200, "x" * 80 + " ..."),
])
def test_the_first_line_becomes_the_title(text, title):
    assert commands._title(text) == title


def test_add_without_anything_to_save(make_cfg, piped, capsys):
    cfg = make_cfg()
    piped("  \n")
    assert cli.main(["add"]) == 2 and "nothing to save" in capsys.readouterr().err
    piped("y" * (commands.READ_TEXT_LIMIT + 1))
    assert cli.main(["add"]) == 1 and "too long" in capsys.readouterr().err
    assert not cfg.data_dir.exists()


def test_add_says_when_the_second_brain_is_off_or_busy(make_cfg, monkeypatch, capsys):
    cfg = make_cfg(enabled=False)
    assert cli.main(["add", "Wombats dig"]) == 1 and "second-brain on" in capsys.readouterr().err
    cfg = make_cfg()
    monkeypatch.setattr("second_brain.api.WRITE_WAIT", 0.1)
    holder = ServerMemory(cfg, hold=True)
    try:
        assert cli.main(["add", "Wombats dig"]) == 1
        assert "The note was not saved" in capsys.readouterr().err and not note_files(cfg)
    finally:
        holder.close()


def test_add_to_the_team_folder(make_cfg, tmp_path, git_repo, monkeypatch, capsys):
    make_cfg()
    repo = git_repo(tmp_path / "app", "https://github.com/you/app.git")
    (repo / "second-brain.toml").write_text('[memory]\nnotes = "docs/notes"\n', encoding="utf-8")
    monkeypatch.chdir(repo)
    assert cli.main(["add", "--team", "Deploy on Tuesdays"]) == 0
    assert "for you to commit" in capsys.readouterr().out and len(list((repo / "docs" / "notes").glob("*.md"))) == 1
    assert cli.main(["forget", "deploy on tuesdays"]) == 1   # the repository's file, so git is the way
    assert "shared note" in capsys.readouterr().err and len(list((repo / "docs" / "notes").glob("*.md"))) == 1


# Near copies

def test_a_near_copy_is_not_saved_and_the_note_there_is_named(memory):
    first = memory.write("Pin Kafka clients to 3.7", KAFKA, global_note=True)
    again = memory.write("Pin the Kafka clients to 3.7", KAFKA.upper().replace(",", ""), global_note=True)
    assert again["saved"] is False and again["existing"] == {"id": first["id"], "title": "Pin Kafka clients to 3.7"}
    assert len(note_files(memory.cfg)) == 1
    newer = memory.write("Pin Kafka clients to 3.7", KAFKA, global_note=True, supersedes=[first["id"]])
    assert "id" in newer
    assert "id" in memory.write("Pin Kafka clients to 3.7", KAFKA, global_note=True, copy_ok=True)


@pytest.mark.parametrize("title, body", [
    ("Pin Kafka clients to 3.8", KAFKA),                                              # another version
    ("Pin Kafka clients to 3.7", KAFKA.replace("stays", "never stays")),              # the opposite
    ("Pin Kafka clients to 3.7", KAFKA + " Orders and payments moved already, see their own runbooks."),   # more in it
    ("Kafka broker sizing", "Three brokers with fast disks hold a week of events for every service we run."),
])
def test_a_different_statement_is_saved(memory, title, body):
    memory.write("Pin Kafka clients to 3.7", KAFKA, global_note=True)
    assert "id" in memory.write(title, body, global_note=True)


def test_word_order_counts():
    a = relations._words("Use tabs and not spaces in Go files, spaces and not tabs in Python files")
    b = relations._words("Use spaces and not tabs in Go files, tabs and not spaces in Python files")
    assert relations._same(a, a) and not relations._same(a, b)


def test_a_title_repeated_in_the_body_counts_once(memory):
    memory.write("Pin Kafka clients to 3.7", "Billing breaks on newer Kafka clients.", global_note=True)
    line = "Pin Kafka clients to 3.7. Billing breaks on newer Kafka clients."
    assert memory.write(line, line, global_note=True)["saved"] is False
    assert memory.write("Pin Kafka clients to 3.7", f"# {line}", global_note=True)["saved"] is False


def test_only_notes_in_view_count_as_copies(memory, tmp_path, git_repo):
    app = git_repo(tmp_path / "app", "https://github.com/you/app.git")
    web = git_repo(tmp_path / "web", "https://github.com/you/web.git")
    assert "id" in memory.write("Pin Kafka clients to 3.7", KAFKA, project_dir=str(app))
    assert "id" in memory.write("Pin Kafka clients to 3.7", KAFKA, project_dir=str(web))   # never names another project's note
    assert "id" in memory.write("Pin Kafka clients to 3.7", KAFKA, global_note=True)
    assert memory.write("Pin Kafka clients to 3.7", KAFKA, project_dir=str(app))["saved"] is False


def test_a_replaced_note_is_no_copy_to_point_to(memory):
    first = memory.write("Pin Kafka clients to 3.7", KAFKA, global_note=True)
    memory.write("Kafka clients are free again", "The fix has shipped.", global_note=True, supersedes=[first["id"]])
    assert "id" in memory.write("Pin Kafka clients to 3.7", KAFKA, global_note=True)


def test_add_names_the_copy_and_can_save_it_anyway(make_cfg, tmp_path, monkeypatch, capsys):
    cfg = make_cfg()
    monkeypatch.chdir(tmp_path)
    assert cli.main(["add", KAFKA]) == 0
    assert cli.main(["add", KAFKA]) == 1
    assert "already says the same" in capsys.readouterr().out and len(note_files(cfg)) == 1
    assert cli.main(["add", "--anyway", KAFKA]) == 0 and len(note_files(cfg)) == 2


def test_a_broken_index_never_stops_a_note_from_being_saved(memory, monkeypatch):
    import sqlite3

    def broken(*_):
        raise sqlite3.DatabaseError("malformed")

    monkeypatch.setattr(relations, "near_copy", broken)
    assert "id" in memory.write("Wombats", "They dig.", global_note=True)


def test_odd_titles_and_long_notes_are_compared_quickly(memory):
    assert "id" in memory.write('"C#" AND (NEAR', '* " OR', global_note=True)
    assert memory.write('"C#" AND (NEAR', '* " OR', global_note=True)["saved"] is False
    long = " ".join(f"w{chr(97 + i % 26)}{chr(97 + i // 26 % 26)}" for i in range(30_000))
    assert "id" in memory.write("Long", long, global_note=True)
    assert memory.write("Long", long, global_note=True)["saved"] is False


# Links

def test_links_are_listed_in_both_directions(memory):
    kafka = memory.write("Pin Kafka clients", "Stay on the old one.", global_note=True)["id"]
    runbook = memory.write("Deploy runbook", "First read [[Pin Kafka clients]] and [[nowhere]].", global_note=True)["id"]
    assert memory.get(runbook)["links"] == [{"id": kafka, "title": "Pin Kafka clients"}]
    assert "linked_from" not in memory.get(runbook)   # keys only when there is something to say
    got = memory.get(kafka)
    assert got["linked_from"] == [{"id": runbook, "title": "Deploy runbook"}] and "links" not in got


@pytest.mark.parametrize("link", ["pin kafka CLIENTS", "Pin Kafka clients|the pin", "Pin Kafka clients#Why", "{stem}",
                                  "{stem}.md", "folder/{stem}", "{id}"])
def test_every_way_to_write_a_link(memory, link):
    kafka = memory.write("Pin Kafka clients", "Stay.", global_note=True)
    stem = kafka["id"].rsplit("/", 1)[1].removesuffix(".md")
    other = memory.write("Runbook", f"See [[{link.format(stem=stem, id=kafka['id'])}]].", global_note=True)["id"]
    assert [n["id"] for n in memory.get(other)["links"]] == [kafka["id"]]
    assert [n["id"] for n in memory.get(kafka["id"])["linked_from"]] == [other]


def test_links_stay_within_what_the_project_may_see(memory, tmp_path, git_repo):
    app = str(git_repo(tmp_path / "app", "https://github.com/you/app.git"))
    web = str(git_repo(tmp_path / "web", "https://github.com/you/web.git"))
    secret = memory.write("App secret plan", "See [[Shared]].", project_dir=app)["id"]
    shared = memory.write("Shared", "See [[App secret plan]].", global_note=True)["id"]
    assert not {"links", "linked_from"} & set(memory.get(shared, web))
    got = memory.get(shared, app)
    assert got["links"][0]["id"] == secret and got["linked_from"][0]["id"] == secret


def test_a_link_prefers_the_note_of_its_own_project(memory, tmp_path, git_repo):
    app = str(git_repo(tmp_path / "app", "https://github.com/you/app.git"))
    own = memory.write("Deploy", "On Tuesdays.", project_dir=app)["id"]
    everywhere = memory.write("Deploy", "Read the checklist.", global_note=True)["id"]
    linking = memory.write("Runbook", "See [[Deploy]].", project_dir=app)["id"]
    assert [n["id"] for n in memory.get(linking, app)["links"]] == [own]
    assert "linked_from" in memory.get(own, app) and "linked_from" not in memory.get(everywhere, app)


def test_a_replaced_note_no_longer_counts_as_linking(memory):
    kafka = memory.write("Pin Kafka clients", "Stay.", global_note=True)["id"]
    old = memory.write("Runbook", "See [[Pin Kafka clients]].", global_note=True)["id"]
    memory.write("Runbook two", "Nothing to pin.", global_note=True, supersedes=[old])
    assert "linked_from" not in memory.get(kafka)


def test_an_obsidian_style_folder_is_linked_too(make_cfg, tmp_path):
    vault = tmp_path / "vault"
    (vault / "People").mkdir(parents=True)
    (vault / "Kafka.md").write_text("Owned by [[People/Ada|Ada]]. ![[diagram.png]]\n", encoding="utf-8")
    (vault / "People" / "Ada.md").write_text("Knows queues.\n", encoding="utf-8")
    mem = Memory(make_cfg(f"\n[memory.projects.global]\nsources = ['{vault}']\n"))
    try:
        by_title = {r["title"]: r["id"] for r in mem.recent()["results"]}
        assert [n["title"] for n in mem.get(by_title["Kafka"])["links"]] == ["Ada"]
        assert [n["title"] for n in mem.get(by_title["Ada"])["linked_from"]] == ["Kafka"]
        with pytest.raises(ValueError, match="folder of yours"):   # a vault is only read, never tidied
            mem.forget("Kafka")
        assert (vault / "Kafka.md").exists()
    finally:
        mem.close()


def test_a_long_title_is_cut_wherever_notes_are_listed(memory):
    title = "Wombat " + "very " * 100 + "long"
    mine = memory.write("Pin Kafka", "See the burrow.", global_note=True)["id"]
    other = memory.write(title, "They dig. [[Pin Kafka]]", global_note=True)["id"]
    link = memory.write("Index", f"[[{other}]]", global_note=True)["id"]
    shown = [memory.get(mine)["linked_from"][0], memory.get(link)["links"][0], memory.search("wombat")["results"][0],
             next(n for n in memory.recent()["results"] if n["id"] == other)]
    assert all(n["id"] == other and TITLE_SHOWN - 5 < len(n["title"]) <= TITLE_SHOWN and n["title"].endswith("...") for n in shown)
    assert memory.get(other)["title"] == title


# Forget

def test_forget_moves_the_note_and_undo_puts_it_back_unchanged(make_cfg, tmp_path, monkeypatch, capsys):
    cfg = make_cfg()
    monkeypatch.chdir(tmp_path)
    cli.main(["add", "--title", "Wombat facts", "They dig."])
    [path] = note_files(cfg)
    before, stamp = path.read_bytes(), path.stat().st_mtime_ns
    capsys.readouterr()
    assert cli.main(["forget", "wombat", "facts"]) == 0
    out = capsys.readouterr().out
    assert "Forgotten: Wombat facts" in out and "forget --undo" in out and "backups" in out
    assert not path.exists() and Memory(cfg, take_lock=False).search("wombat")["results"] == []
    assert cli.main(["forget", "--list"]) == 0 and "Wombat facts" in capsys.readouterr().out
    assert cli.main(["forget", "--undo"]) == 0 and "Put back: Wombat facts" in capsys.readouterr().out
    assert path.read_bytes() == before and path.stat().st_mtime_ns == stamp
    assert list((cfg.data_dir / trash.FOLDER).iterdir()) == []
    assert cli.main(["forget", "--undo"]) == 1 and "no note has been forgotten" in capsys.readouterr().err


def test_uninstall_counts_forgotten_notes_too(memory):
    memory.write("One", "Body of one.", global_note=True)
    memory.write("Two", "Another thing.", global_note=True)
    memory.forget("One")
    assert [count for _, count, _ in connect.memory_folders()] == [2]


def test_undo_takes_the_latest_or_the_one_named(memory):
    for title in ("One", "Two", "Three"):
        memory.write(title, f"Body of {title}.", global_note=True)
        memory.forget(title)
    assert memory.put_back()["title"] == "Three"
    assert memory.put_back("one")["title"] == "One"
    assert [e["title"] for e in trash.entries(memory.cfg)] == ["Two"]
    with pytest.raises(LookupError):
        memory.put_back("Four")


def test_forget_asks_which_when_several_have_the_name(make_cfg, tmp_path, monkeypatch, capsys):
    cfg = make_cfg()
    monkeypatch.chdir(tmp_path)
    cli.main(["add", "--title", "Deploy", "On Tuesdays."])
    cli.main(["add", "--title", "Deploy", "Read the checklist first."])
    capsys.readouterr()
    assert cli.main(["forget", "Deploy"]) == 1
    ids = [line.strip() for line in capsys.readouterr().err.splitlines()[1:]]
    assert len(ids) == 2 and len(note_files(cfg)) == 2
    assert cli.main(["forget", ids[0]]) == 0 and len(note_files(cfg)) == 1
    assert cli.main(["forget", "no such note"]) == 1 and cli.main(["forget"]) == 2


def test_undo_never_overwrites_a_newer_note(memory):
    memory.write("Deploy", "On Tuesdays.", global_note=True)
    memory.forget("Deploy")
    memory.write("Deploy", "On Fridays now.", global_note=True)
    with pytest.raises(ValueError, match="exists again"):
        memory.put_back()
    assert "Fridays" in note_files(memory.cfg)[0].read_text(encoding="utf-8")
    assert len(trash.entries(memory.cfg)) == 1


def test_forgetting_a_newer_note_says_the_older_one_shows_again(make_cfg, tmp_path, monkeypatch, capsys):
    cfg = make_cfg()
    mem = Memory(cfg)
    old = mem.write("Deploy", "On Tuesdays.", global_note=True)["id"]
    mem.write("Deploy day", "On Fridays.", global_note=True, supersedes=[old])
    mem.close()
    assert cli.main(["forget", "deploy day"]) == 0
    assert "older note" in capsys.readouterr().out
    assert [r["id"] for r in Memory(cfg, take_lock=False).search("deploy")["results"]] == [old]


def test_a_note_that_cannot_be_moved_stays_and_leaves_no_second_copy(memory, monkeypatch):
    memory.write("Deploy", "On Tuesdays.", global_note=True)
    [path] = note_files(memory.cfg)

    def held(self, *_, **__):
        raise PermissionError(13, "in use", str(self))

    real = trash.Path.unlink
    monkeypatch.setattr(trash.Path, "unlink", lambda self, *a, **k: held(self) if self == path else real(self, *a, **k))
    with pytest.raises(PermissionError):
        memory.forget("Deploy")
    assert path.exists() and trash.entries(memory.cfg) == [] and not list((memory.cfg.data_dir / trash.FOLDER).iterdir())


def test_undo_works_after_the_whole_folder_moved(make_cfg, tmp_path):
    cfg = make_cfg()
    mem = Memory(cfg)
    mem.write("Deploy", "On Tuesdays.", global_note=True)
    mem.forget("Deploy")
    mem.close()
    record = next((cfg.data_dir / trash.FOLDER).glob("*/from.json"))
    assert not os.path.isabs(json.loads(record.read_text(encoding="utf-8"))["path"])


def test_the_trash_ignores_what_it_did_not_put_there(memory):
    folder = memory.cfg.data_dir / trash.FOLDER / "mine"
    folder.mkdir(parents=True)
    (folder / "from.json").write_text('{"id": 1}', encoding="utf-8")
    assert trash.entries(memory.cfg) == []


def test_no_ai_tool_can_forget():
    pytest.importorskip("mcp")
    import asyncio

    from second_brain.mcp_server import build_server

    names = {t.name for t in asyncio.run(build_server(object()).list_tools())}
    assert names == {"memory_search", "memory_get", "memory_recent", "memory_write", "memory_status"}


def test_the_hook_still_starts_without_the_store():
    code = "import sys, second_brain.cli as c; c.build_parser(); print([m for m in ('sqlite3', 'second_brain.store') if m in sys.modules])"
    assert subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout.strip() == "[]"


@pytest.mark.parametrize("old, new", [
    ("Deploy the billing service to the staging cluster with the blue pipeline every Tuesday morning after standup",
     "Deploy the billing service to the production cluster with the blue pipeline every Tuesday morning after standup"),
    ("Use Redis as the session store for the web shop, since the team already runs it and knows how to back it up",
     "Use Postgres as the session store for the web shop, since the team already runs it and knows how to back it up"),
])
def test_one_word_in_place_of_another_is_a_new_fact(memory, old, new):
    assert "id" in memory.write("Decision", old, global_note=True)
    assert "id" in memory.write("Decision", new, global_note=True)


def test_add_reads_a_file(make_cfg, tmp_path, monkeypatch, capsys):
    cfg = make_cfg()
    monkeypatch.chdir(tmp_path)
    note = tmp_path / "caf\u00e9.md"
    note.write_text("# Caf\u00e9 hours\n\n9\u201317, ask Zo\u00eb\n", encoding="utf-8-sig")
    assert cli.main(["add", "--file", str(note)]) == 0
    [saved] = note_files(cfg)
    assert "title: Caf\u00e9 hours\n" in saved.read_text(encoding="utf-8") and "Zo\u00eb" in saved.read_text(encoding="utf-8")
    assert cli.main(["add", "words", "--file", str(note)]) == 2
    note.write_bytes(b"\xff\xfe\x00")
    assert cli.main(["add", "--file", str(note)]) == 1 and cli.main(["add", "--file", "missing.md"]) == 1
    assert "is not UTF-8 text" in capsys.readouterr().err


@pytest.mark.parametrize("path", ["../../planted.md", "notes/../../planted.md", "absolute"])
def test_a_record_in_the_trash_cannot_name_a_place_outside_the_notes(memory, tmp_path, path):
    folder = memory.cfg.data_dir / "trash" / "20990101-000000-x"
    folder.mkdir(parents=True)
    (folder / "planted.md").write_text("x", encoding="utf-8")
    path = str(tmp_path / "planted.md") if path == "absolute" else path
    (folder / "from.json").write_text(json.dumps({"id": "x", "title": "x", "path": path, "forgotten": "2099"}), "utf-8")
    with pytest.raises(ValueError, match="not in a notes folder"):
        memory.put_back()
    assert not (tmp_path / "planted.md").exists()


def test_the_many_links_of_a_hostile_note_are_not_all_followed(memory, monkeypatch):
    target = memory.write("Target", "wombat", global_note=True)["id"]
    memory.write("Many", " ".join(f"[[Target|{i}]]" for i in range(3000)) + " [[Other]]", global_note=True)
    memory.write("Plain", "see [[Target]]", global_note=True)
    tried = []
    real = relations.find
    monkeypatch.setattr(relations, "find", lambda *a: tried.append(a) or real(*a))
    assert {n["title"] for n in memory.get(target)["linked_from"]} == {"Many", "Plain"}
    assert len(tried) <= relations.MAX_LOOKED + 2


@pytest.mark.skipif(os.name == "nt", reason="Windows folders take their parent's rights")
def test_note_folders_are_for_this_user_only_and_team_folders_are_not(tmp_path):
    notes.create_new(tmp_path / "a" / "b", "T", "x")
    notes.create_new(tmp_path / "team" / "b", "T", "x", private=False)
    assert (tmp_path / "a").stat().st_mode & 0o777 == 0o700 == (tmp_path / "a" / "b").stat().st_mode & 0o777
    assert (tmp_path / "team" / "b").stat().st_mode & 0o777 == 0o777 & ~UMASK


UMASK = os.umask(0)
os.umask(UMASK)
