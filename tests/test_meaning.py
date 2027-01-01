"""Search by meaning, with a stand-in for the model that knows a few words; the real one is checked on clean computers by
tools/first_run.py and measured by tools/eval_memory.py --meaning."""

import hashlib
import threading

import numpy
import pytest

from second_brain import cli, config, meaning
from second_brain.api import Memory, ServerMemory

SAME = [{"car", "automobile", "vehicle"}, {"pay", "salary", "wages"}, {"cat", "kitten"}]


class Stand:
    np = numpy

    def vectors(self, texts):
        rows = [[0.1] + [float(any(w in text.lower() for w in words)) for words in SAME] for text in texts]
        out = numpy.array(rows, dtype=numpy.float32)
        return out / numpy.linalg.norm(out, axis=1, keepdims=True)


@pytest.fixture
def model(tmp_path, monkeypatch):
    folder = tmp_path / "download"
    folder.mkdir()
    monkeypatch.setattr(meaning, "folder", lambda: folder)
    monkeypatch.setattr(meaning, "ready", lambda: folder.exists())
    monkeypatch.setattr(meaning, "_loaded", Stand)
    monkeypatch.setattr(meaning, "_said", "")
    return folder


@pytest.fixture
def memory(make_cfg, model):
    cfg = make_cfg()
    cfg.meaning = True
    with_notes = Memory(cfg)
    for title, body in (("Winter tyres", "The automobile needs them by November."), ("Payroll", "Wages are sent on the 25th."),
                        ("Parking", "Two places behind the house, question by question.")):
        with_notes.write(title, body, global_note=True)
    yield with_notes
    with_notes.close()


def titles(found):
    return [hit["title"] for hit in found["results"]]


def test_a_note_is_found_without_a_shared_word(memory):
    assert titles(memory.search("vehicle"))[0] == "Winter tyres"
    hit = memory.search("vehicle")["results"][0]
    assert hit["snippet"] == "The automobile needs them by November." and "modified" not in hit
    memory.cfg.meaning = False
    assert titles(memory.search("vehicle")) == []


def test_both_kinds_take_turns_and_no_note_comes_twice(memory):
    found = memory.search("salary question", limit=2)
    assert titles(found) == ["Payroll", "Parking"]
    assert "[question]" in found["results"][1]["snippet"]   # the word search says which words fit
    assert len({hit["id"] for hit in memory.search("salary question")["results"]}) == 3


def test_it_keeps_to_what_a_search_may_see(memory, tmp_path, git_repo):
    other = git_repo(tmp_path / "other", "https://github.com/you/other.git")
    memory.write("Kitten", "It sleeps in the barn.", project_dir=str(other), type="animal")
    assert "Kitten" not in titles(memory.search("cat"))
    assert titles(memory.search("cat", str(other)))[0] == "Kitten"
    assert titles(memory.search("cat", str(other), type="animal")) == ["Kitten"]
    old = memory.search("vehicle")["results"][0]["id"]
    memory.write("Tyres", "The automobile needs them by December.", global_note=True, supersedes=[old])
    assert "Winter tyres" not in titles(memory.search("vehicle"))


def test_a_changed_note_is_read_again_and_gone_ones_are_forgotten(memory):
    memory.search("vehicle")
    assert meaning.read_all(memory.store) == 3
    note = memory.store.find("Payroll")[0]
    path = next((memory.cfg.data_dir / "notes").rglob("*payroll*.md"))
    path.write_text("# Payroll\n\nThe kitten ate the list.\n", encoding="utf-8")
    memory.store.refresh(force=True)
    assert memory.search("cat")["results"][0]["id"] == note["id"]
    meaning.read_all(memory.store)
    with meaning._vectors(memory.cfg.data_dir) as db:
        assert db.execute("SELECT count(*) FROM vectors").fetchone() == (3,)


def test_many_new_notes_are_read_beside_the_search(memory, monkeypatch):
    monkeypatch.setattr(meaning, "NOW", 1)
    monkeypatch.setattr(meaning, "AT_ONCE", 1)
    assert len(titles(memory.search("vehicle"))) == 1
    for thread in threading.enumerate():
        if thread.name == "meaning-read":
            thread.join(10)
    assert len(titles(memory.search("vehicle"))) == 3


def test_when_it_cannot_run_the_words_still_work_and_it_says_so_once(memory, model, monkeypatch, capsys):
    monkeypatch.setattr(meaning, "_loaded", lambda: 1 / 0)
    assert titles(memory.search("wages")) == titles(memory.search("wages")) == ["Payroll"]
    assert capsys.readouterr().err.count("search by meaning did not run") == 1
    monkeypatch.setattr(meaning, "ready", lambda: False)
    assert titles(memory.search("wages")) == ["Payroll"] and "second-brain meaning on" in capsys.readouterr().err


def test_an_ai_tool_gets_it_through_the_server(memory):
    memory.close()
    server = ServerMemory(memory.cfg)
    try:
        assert titles(server.search("vehicle"))[0] == "Winter tyres"
    finally:
        server.close()


def test_on_asks_first_then_downloads_and_off_deletes(make_cfg, model, monkeypatch, capsys):
    make_cfg()
    ready, got = [False], []
    monkeypatch.setattr(meaning, "ready", lambda: ready[0])
    monkeypatch.setattr(meaning, "install", lambda out: got.append(1))
    monkeypatch.setattr(cli, "_ask_yes", lambda question: False)
    assert cli.main(["meaning", "on"]) == 1 and not got
    assert "115 MB" in capsys.readouterr().out and "meaning" not in config.settings_path().read_text(encoding="utf-8")
    assert cli.main(["add", "The automobile is red"]) == 0
    assert cli.main(["meaning", "on", "--yes"]) == 0 and got
    assert "meaning = true" in config.settings_path().read_text(encoding="utf-8") and "on for 1 note." in capsys.readouterr().out
    assert cli.main(["meaning", "off"]) == 0
    assert "meaning = false" in config.settings_path().read_text(encoding="utf-8") and not model.exists()


def test_a_failed_download_leaves_it_off(make_cfg, model, monkeypatch, capsys):
    def fail(out):
        raise OSError("no connection")

    make_cfg()
    monkeypatch.setattr(meaning, "ready", lambda: False)
    monkeypatch.setattr(meaning, "install", fail)
    assert cli.main(["meaning", "on", "--yes"]) == 1
    assert "no connection" in capsys.readouterr().err and "meaning" not in config.settings_path().read_text(encoding="utf-8")


def test_a_file_that_is_not_the_expected_one_is_refused(tmp_path):
    source, target = tmp_path / "there", tmp_path / "here"
    source.write_bytes(b"model")
    with pytest.raises(RuntimeError, match="did not arrive as expected"):
        meaning._download(source.as_uri(), target, "0" * 64)
    assert list(tmp_path.iterdir()) == [source]
    meaning._download(source.as_uri(), target, hashlib.sha256(b"model").hexdigest())
    assert target.read_bytes() == b"model"
