import os
import re
from pathlib import Path

import pytest

from second_brain import cli, config, connect, wizard
from second_brain.files import display_path
from second_brain.settings import GLOBAL, default_data_dir

no_modes = pytest.mark.skipif(os.name == "nt" or os.geteuid() == 0, reason="no POSIX file modes to enforce")


def notes_in(folder, count=2):
    for i in range(count):
        p = folder / "notes" / GLOBAL / f"n{i}.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(f"# Note {i}\n", encoding="utf-8")
    return folder


@pytest.fixture
def default_notes():
    config.save_settings({"memory": {"enabled": True}})
    return notes_in(default_data_dir())


def test_delete_data_keeps_the_notes_and_says_where(default_notes):
    report = connect.uninstall(delete_data=True)
    assert not config.settings_path().exists()
    assert len(list((default_notes / "notes" / GLOBAL).glob("*.md"))) == 2
    assert "Deleted your settings" in report
    assert (f"Kept your 2 notes in {display_path(default_notes.resolve())}; delete that folder yourself if you no"
            " longer want them") in report


def test_delete_notes_also_deletes_the_default_memory_folder(default_notes):
    report = connect.uninstall(delete_data=True, delete_notes=True)
    assert not default_notes.exists() and not config.config_dir().exists()
    assert f"Deleted your 2 notes in {display_path(default_notes.resolve())}" in report


def test_notes_outside_our_folder_are_never_deleted(tmp_path):
    custom = notes_in(tmp_path / "my-notes", 3)
    config.save_settings({"memory": {"enabled": True, "data_dir": str(custom)}})
    report = connect.uninstall(delete_data=True, delete_notes=True)
    assert len(list((custom / "notes" / GLOBAL).glob("*.md"))) == 3
    assert any(line.startswith(f"Did not delete your 3 notes in {display_path(custom.resolve())}: it is outside")
               for line in report)
    assert not config.settings_path().exists()


def test_unreadable_memory_settings_still_keep_the_default_folder(default_notes):
    config.settings_path().write_text("memory = [broken\n", encoding="utf-8")
    report = connect.uninstall(delete_data=True)
    assert default_notes.exists() and any(line.startswith("Kept your 2 notes") for line in report)


@no_modes
def test_notes_that_cannot_be_deleted_are_reported(default_notes):
    locked = default_notes / "notes" / GLOBAL
    locked.chmod(0o500)
    try:
        report = connect.uninstall(delete_data=True, delete_notes=True)
    finally:
        locked.chmod(0o755)
    # the files, then the folders that still hold them
    assert any(re.match(r"Could not delete [2-9] files or folders in .+, such as .+n[01]\.md$", line) for line in report)
    assert len(list(locked.glob("*.md"))) == 2


def test_cli_delete_data_with_yes_keeps_the_notes(default_notes, capsys):
    assert cli.main(["uninstall", "--delete-data", "--yes"]) == 0
    assert "Kept your 2 notes" in capsys.readouterr().out and default_notes.exists()
    assert cli.main(["uninstall", "--delete-data", "--delete-notes", "--yes"]) == 0
    assert "Deleted your 2 notes" in capsys.readouterr().out and not default_notes.exists()


def test_cli_delete_notes_needs_delete_data(default_notes, capsys):
    assert cli.main(["uninstall", "--keep-data", "--delete-notes"]) == 2
    assert "--delete-notes goes with --delete-data" in capsys.readouterr().err
    assert config.settings_path().exists() and default_notes.exists()


class Asker:
    def __init__(self, *answers):
        self.answers, self.asked = list(answers), []

    def select(self, message, choices, default=None):
        self.asked.append(message)
        return self.answers.pop(0)

    def confirm(self, message, default=True):
        self.asked.append((message, default))
        return self.answers.pop(0)


@pytest.mark.parametrize(("answers", "expected"), [(["delete", True, False], "delete"),
                                                   (["delete", True, True], "delete-notes"),
                                                   (["keep"], "keep")])
def test_the_wizard_asks_about_notes_separately_and_keeps_them_by_default(answers, expected):
    ask = Asker(*answers)
    assert wizard.choose_uninstall(ask, notes=(5, "~/notes")) == expected
    if expected != "keep":
        assert ask.asked[-1] == ("Also delete your 5 notes in ~/notes? This cannot be undone.", False)


def test_the_wizard_answer_reaches_uninstall(default_notes, monkeypatch, capsys):
    seen = {}

    def choose(ask=None, notes=None):
        seen["notes"] = notes
        return "delete"

    monkeypatch.setattr(wizard, "interactive", lambda: True)
    monkeypatch.setattr(wizard, "choose_uninstall", choose)
    assert cli.main(["uninstall"]) == 0
    assert seen["notes"] == (2, display_path(default_notes.resolve())) and default_notes.exists()


def test_unreadable_settings_delete_nothing_since_they_name_the_notes_folder():
    mine = notes_in(config.config_dir() / "my-notes")
    config.settings_path().write_text(f"[memory]\ndata_dir = '{mine}'\nbroken = [\n", encoding="utf-8")
    report = connect.uninstall(delete_data=True)
    assert len(list(mine.rglob("*.md"))) == 2 and report[0].startswith("Did not delete your settings, because")


def test_backups_your_own_folders_and_other_notes_inside_our_folder_stay(default_notes):
    own = config.config_dir()
    backup, vault, old = own / "note-backup", own / "vault", notes_in(own / "old-notes")
    for folder in (backup, vault):
        folder.mkdir()
        (folder / "x.md").write_text("# Kept\n", encoding="utf-8")
    (own / "other.txt").write_text("x", encoding="utf-8")
    config.save_settings({"memory": {"enabled": True, "backup_dir": str(backup),
                                     "projects": {"p": {"match": ["github.com/o/r"], "sources": [str(vault)]}}}})
    report = connect.uninstall(delete_data=True, delete_notes=True)
    assert sorted(p.name for p in own.iterdir()) == ["note-backup", "old-notes", "vault"]
    assert (backup / "x.md").exists() and (vault / "x.md").exists() and len(list(old.rglob("*.md"))) == 2
    assert not default_notes.exists() and sum("it holds notes, or copies of them" in line for line in report) == 3


def test_uninstall_names_what_it_could_not_know_about(capsys):
    settings = connect.claude_dir(Path.home()) / "settings.json"
    settings.parent.mkdir(parents=True)
    settings.write_text('{"enabledPlugins": {"second-brain@titrate-second-brain": true}}', encoding="utf-8")
    assert cli.main(["uninstall", "--keep-data"]) == 0
    out = capsys.readouterr().out
    assert "Still connected: Claude Code plugin" in out and "/plugin uninstall" in out and "no longer use" not in out
