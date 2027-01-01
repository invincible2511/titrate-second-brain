"""Search by meaning, with a stand-in for the model that knows a few words; the real one is checked on clean computers by
tools/first_run.py and measured by tools/eval_memory.py --meaning."""

import hashlib
import os
import subprocess
import sys
import threading
from pathlib import Path

import numpy
import pytest

from second_brain import cli, config, meaning
from second_brain.api import Memory, ServerMemory

READY, INSTALL = meaning.ready, meaning.install

SAME = [{"car", "automobile", "vehicle"}, {"pay", "salary", "wages"}, {"cat", "kitten"}]


class Stand:
    np = numpy

    def vectors(self, texts):
        rows = [[0.1 * ("\n" in text), 0.1 * ("\n" not in text)] + [float(any(w in text.lower() for w in words)) for words in SAME] for text in texts]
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
    assert len(titles(memory.search("salary question"))) == 2   # the third note has nothing to do with it


def test_a_note_with_every_word_comes_first(memory):
    memory.write("Error list", "E1234 means that the door is open.", global_note=True)
    memory.write("Vehicle papers", "Car, automobile, all in the drawer.", global_note=True)
    assert titles(memory.search("E1234", limit=1)) == ["Error list"]
    assert titles(memory.search("drawer", limit=1)) == ["Vehicle papers"]


def test_a_question_that_nothing_is_near_to_finds_nothing(memory):
    assert titles(memory.search("qqqq")) == []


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


def kept(memory):
    with meaning._vectors(memory.cfg.data_dir) as db:
        return db.execute("SELECT count(*) FROM vectors").fetchone()[0]


def test_many_new_notes_are_read_beside_the_search(memory, monkeypatch):
    monkeypatch.setattr(meaning, "NOW", 1)
    monkeypatch.setattr(meaning, "AT_ONCE", 1)
    memory.search("vehicle")
    for thread in threading.enumerate():
        if thread.name == "meaning-read":
            thread.join(10)
    assert kept(memory) == 3


def test_what_was_made_of_a_forgotten_note_goes_with_it(memory):
    memory.search("vehicle")
    next((memory.cfg.data_dir / "notes").rglob("*payroll*.md")).unlink()
    memory.store.refresh(force=True)
    memory.search("vehicle")
    assert kept(memory) == 2


@pytest.mark.skipif(os.name == "nt", reason="Windows has no such modes")
def test_what_was_made_of_the_notes_is_private(memory):
    memory.search("vehicle")
    assert meaning._vectors_file(memory.cfg.data_dir).stat().st_mode & 0o077 == 0


def test_a_damaged_file_of_vectors_is_made_again(memory, capsys):
    memory.search("vehicle")
    meaning._vectors_file(memory.cfg.data_dir).write_bytes(b"not a database, and long enough to be read as one" * 40)
    assert titles(memory.search("vehicle")) == ["Winter tyres"] and not capsys.readouterr().err


def test_a_note_that_goes_away_during_a_search_shows_nothing_of_the_next_one(memory, monkeypatch):
    memory.search("vehicle")
    row, sha, _ = next(c for c in memory.store.candidates(None) if c[2]["title"] == "Winter tyres")

    class Slow(Stand):
        def vectors(self, texts):   # meanwhile its row in the index goes to a note of another project
            memory.store.db.execute("UPDATE notes SET sha = 'another' WHERE rowid = ?", (row,))
            return super().vectors(texts)

    monkeypatch.setattr(meaning, "_loaded", Slow)
    assert titles(memory.search("vehicle")) == []
    assert memory.store.text(row, sha, 100) is None and memory.store.opening(row, sha) is None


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
    monkeypatch.setattr(meaning, "unfit", lambda: "")
    monkeypatch.setattr(meaning, "install", lambda out: got.append(1))
    monkeypatch.setattr(cli, "_ask_yes", lambda question: False)
    assert cli.main(["meaning", "on"]) == 1 and not got
    assert "105 MB" in capsys.readouterr().out and "meaning" not in config.settings_path().read_text(encoding="utf-8")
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
    monkeypatch.setattr(meaning, "unfit", lambda: "")
    monkeypatch.setattr(meaning, "install", fail)
    assert cli.main(["meaning", "on", "--yes"]) == 1
    assert "no connection" in capsys.readouterr().err and "meaning" not in config.settings_path().read_text(encoding="utf-8")


def test_a_note_can_be_saved_while_the_notes_are_read(make_cfg, model, monkeypatch):
    cfg = make_cfg()
    monkeypatch.setattr(meaning, "unfit", lambda: "")
    monkeypatch.setattr(meaning, "install", lambda out: None)
    assert cli.main(["add", "The automobile is red"]) == 0

    class Slow(Stand):
        def vectors(self, texts):
            other = Memory(cfg)   # takes the lock of the one who writes
            other.close()
            return super().vectors(texts)

    monkeypatch.setattr(meaning, "_loaded", Slow)
    assert cli.main(["meaning", "on", "--yes"]) == 0


def test_a_python_without_the_program_parts_is_told_before_the_download(make_cfg, model, monkeypatch, capsys):
    make_cfg()
    monkeypatch.setattr(meaning, "NEWEST_PYTHON", (3, 10))
    monkeypatch.setattr(meaning, "install", lambda out: 1 / 0)
    assert cli.main(["meaning", "on", "--yes"]) == 1
    assert "uv tool install --python 3.10 --force titrate-second-brain" in capsys.readouterr().err


@pytest.fixture
def parts(model, monkeypatch):
    """The real way to install, with a stand-in for uv and the two files of the model."""
    runs = []

    def run(command, cwd, **_):
        runs.append((command, cwd))
        (Path(command[command.index("--target") + 1]) / "onnxruntime").mkdir()
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(meaning, "ready", READY)
    monkeypatch.setattr(meaning.subprocess, "run", run)
    monkeypatch.setattr(meaning, "FILES", {"model": hashlib.sha256(b"model").hexdigest()})
    monkeypatch.setattr(meaning, "_download", lambda address, path, digest: path.write_bytes(b"model"))
    return runs


def test_a_half_deleted_or_damaged_download_is_made_whole_again(model, parts):
    INSTALL(print)
    assert READY() and len(parts) == 1
    INSTALL(print)
    assert len(parts) == 1   # nothing twice
    (model / "model").write_bytes(b"broken")
    INSTALL(print)
    assert (model / "model").read_bytes() == b"model" and len(parts) == 1
    next(model.glob("*.txt")).unlink()   # all that is left when an AI tool still has the library open: its folder
    assert not READY()
    INSTALL(print)
    assert READY() and len(parts) == 2 and len(list(model.glob("packages-*"))) == 1


def test_the_project_someone_stands_in_has_no_say_in_what_is_installed(model, parts, monkeypatch):
    for uv in ("/tools/uv", None):
        monkeypatch.setattr(meaning, "which", lambda name, uv=uv: uv)
        for record in model.glob("*.txt"):
            record.unlink()
        INSTALL(print)
        command, cwd = parts[-1]
        assert Path(cwd).parent == model and "--require-hashes" in command
        assert command[0] == "/tools/uv" if uv else command[:4] == [sys.executable, "-P", "-m", "pip"]


def test_a_model_that_does_not_start_is_not_turned_on(make_cfg, model, parts, monkeypatch, capsys):
    def fail():
        raise ImportError("DLL load failed")

    make_cfg()
    monkeypatch.setattr(meaning, "_loaded", fail)
    monkeypatch.setattr(meaning, "unfit", lambda: "")
    assert cli.main(["meaning", "on", "--yes"]) == 1
    said = " ".join(capsys.readouterr().err.split())
    assert "does not start on this computer (ImportError: DLL load failed)" in said and ("vc_redist" in said) == (sys.platform == "win32")
    assert "meaning" not in config.settings_path().read_text(encoding="utf-8")


def test_the_packages_send_nothing_to_anyone():
    """From 1.29.0 on, onnxruntime for Linux and macOS sends usage data to Microsoft."""
    pinned = meaning.PACKAGES.read_text(encoding="utf-8")
    assert "onnxruntime==1.28.0 " in pinned and pinned.count("==") == 3


def test_a_file_that_is_not_the_expected_one_is_refused(tmp_path):
    source, target = tmp_path / "there", tmp_path / "here"
    source.write_bytes(b"model")
    with pytest.raises(RuntimeError, match="did not arrive as expected"):
        meaning._download(source.as_uri(), target, "0" * 64)
    assert list(tmp_path.iterdir()) == [source]
    meaning._download(source.as_uri(), target, hashlib.sha256(b"model").hexdigest())
    assert target.read_bytes() == b"model"
