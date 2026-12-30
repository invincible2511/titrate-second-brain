"""The home screen, and updating the program however it was installed."""

import dataclasses
import os
import shutil
import sys

import pytest

from second_brain import cli, config, home, program

HERE = program.Program("Titrate Second Brain", "titrate-second-brain", "second-brain", "1.0.0", __file__, lambda: "")


@pytest.fixture
def installed(monkeypatch, tmp_path):
    """The program as if a package manager had put it into this prefix."""
    def at(prefix, launcher="", **more):
        monkeypatch.setattr(program.sys, "prefix", str(prefix))
        return dataclasses.replace(HERE, file=str(tmp_path / "site-packages" / "x.py"), lasting=lambda: str(launcher), **more)

    return at


class Picks:
    def __init__(self, *answers):
        self.answers, self.defaults = list(answers), []

    def select(self, message, choices, default=None):
        self.defaults.append(default)
        answer = self.answers.pop(0)
        if answer is KeyboardInterrupt:
            raise answer
        assert answer in [value for _, value in choices]
        return answer

    def text(self, message):
        return self.answers.pop(0)


def shown():
    lines = []
    home.show(lines.append)
    return "\n".join(lines)


def test_the_screen_says_how_things_stand(monkeypatch):
    monkeypatch.setattr("second_brain.connect.connections", lambda _: {
        "Claude Code hook": True, "Claude Code MCP": True, "VS Code (Copilot) MCP": True, "Cursor MCP": False})
    assert cli.main(["add", "--global", "Two spaces, never tabs"]) == 0
    text = shown()
    assert "Connected to Claude Code, VS Code\n" in text and "1 note" in text
    assert [line.split()[-1] for line in text.splitlines() if "Recall" in line or "Backup" in line] == ["on", "off"]
    assert cli.main(["off"]) == 0
    assert "second-brain on" in shown()


def test_a_computer_that_is_not_connected_is_told_what_to_do():
    assert "Not connected to an AI tool yet. Choose Change setup." in shown()


def test_settings_that_cannot_be_read_do_not_stop_the_screen():
    config.settings_path().parent.mkdir(parents=True, exist_ok=True)
    config.settings_path().write_text("[memory", encoding="utf-8")
    assert "Your settings cannot be read" in shown()


def test_the_menu_comes_back_until_quit():
    done = []
    commands = {name: lambda *words, name=name: done.append((name, *words)) for name in ("open", "add", "setup", "doctor", "update")}
    picks = Picks("add", "Two spaces", "add", "  ", "doctor", "quit")
    assert home.run(commands, picks, out=lambda _: None) == 0
    assert done == [("add", "Two spaces"), ("doctor",)] and picks.defaults == [None, "add", "add", "doctor"]
    assert home.run(commands, Picks(KeyboardInterrupt), out=lambda _: None) == 0
    for last in ("open", "update"):
        assert home.run(commands, Picks(last), out=lambda _: None) == 0 and done[-1] == (last,)


def test_a_note_that_starts_with_a_dash_is_saved_from_the_menu(monkeypatch, capsys):
    monkeypatch.setattr("second_brain.wizard.Asker", lambda: Picks("add", "--no tabs", "quit"))
    assert cli.cmd_home(cli.build_parser()) == 0
    assert "Saved in" in capsys.readouterr().out


def test_second_brain_alone_opens_setup_once_and_then_the_home_screen(monkeypatch):
    opened = []
    monkeypatch.setattr("second_brain.wizard.interactive", lambda: True)
    monkeypatch.setattr(cli, "cmd_setup", lambda args: opened.append("setup") or 0)
    monkeypatch.setattr(cli, "cmd_home", lambda parser: opened.append("home") or 0)
    cli.main([])
    config.save_manifest({"changes": [{"kind": "hook"}]})
    cli.main([])
    assert opened == ["setup", "home"]


def test_help_names_every_command():
    parser = cli.build_parser()
    commands = next(a for a in parser._actions if a.dest == "command").choices
    grouped = [name for _, names in cli.GROUPS for name in names]
    assert sorted(grouped) == sorted(commands)
    text = parser.format_help()
    assert all(f"\n  {name}" in text for name in commands) and "\x1b" not in text


# how it was installed

@pytest.mark.parametrize("command, managers, kind", [
    ("D:\\scoop\\shims\\second-brain.cmd", ("scoop",), "scoop"), ("/opt/homebrew/bin/second-brain", ("homebrew",), "homebrew"),
    ("/opt/homebrew/bin/second-brain", ("npm",), "uvx"), ("D:\\Roaming\\npm\\second-brain.cmd", ("npm",), "npm"),
    ("/usr/lib/node_modules/.bin/second-brain", ("npm",), "npm"), ("", ("npm",), "uvx")])
def test_a_launcher_is_known_by_where_its_command_lies(installed, tmp_path, command, managers, kind):
    assert program.way(installed(tmp_path / "archive-v0" / "x", command, managers=managers))["kind"] == kind


@pytest.mark.parametrize("beside, kind", [("../apps/second-brain", "scoop"), ("node_modules/titrate-second-brain", "npm")])
def test_a_launcher_in_a_folder_of_any_name_is_known_by_what_lies_beside_it(installed, tmp_path, beside, kind):
    (tmp_path / "shims" / beside).resolve().mkdir(parents=True)
    p = installed(tmp_path / "archive-v0" / "x", tmp_path / "shims" / "second-brain.cmd", managers=("scoop", "npm"))
    assert program.way(p)["kind"] == kind


@pytest.mark.parametrize("receipt, kind", [("uv-receipt.toml", "uv"), ("pipx_metadata.json", "pipx"), ("", "pip")])
def test_an_environment_is_known_by_its_receipt(installed, tmp_path, receipt, kind):
    if receipt:
        (tmp_path / receipt).touch()
    found = program.way(installed(tmp_path))
    assert found["kind"] == kind and "titrate-second-brain" in found["update"] and "titrate-second-brain" in found["remove"]


@pytest.fixture
def updates(monkeypatch):
    def play(code: int, after: str):
        ran = []
        monkeypatch.setattr(program, "way", lambda p: {"kind": "uv", "update": "uv tool upgrade x", "remove": ""})
        monkeypatch.setattr(program, "_run", lambda p, command: ran.append(command) or code)
        monkeypatch.setattr(program, "_installed", lambda p: after)
        return ran

    return play


def test_update_asks_and_says_what_came_of_it(updates, capsys):
    ran = updates(0, "1.1.0")
    assert program.update(HERE, lambda: False) == 1 and ran == []
    assert program.update(HERE, lambda: True) == 0 and ran == ["uv tool upgrade x"]
    assert "updated to 1.1.0" in capsys.readouterr().out
    updates(0, "1.0.0")
    assert program.update(HERE, lambda: True) == 0 and "Nothing newer was installed: you have 1.0.0" in capsys.readouterr().out


def test_an_update_that_failed_is_never_called_done(updates, capsys):
    updates(2, "1.1.0")   # uv can fail to remove the old files after it has put the new ones in place
    assert program.update(HERE, lambda: True) == 2
    said = capsys.readouterr()
    assert "did not finish" in said.err and "Close your AI tools" in said.err and "updated to" not in said.out


@pytest.mark.skipif(os.name != "nt", reason="only Windows holds a program that runs in place")
@pytest.mark.parametrize("replaced", [True, False])
def test_the_running_program_makes_room_and_comes_back_if_nothing_replaced_it(monkeypatch, tmp_path, replaced):
    exe, gone = tmp_path / "second-brain.exe", tmp_path / "gone.exe"
    shutil.copy(sys._base_executable, exe)
    (tmp_path / "uv-receipt.toml").write_text(
        f"[tool]\nentrypoints = [{{ install-path = '{exe}' }}, {{ install-path = '{gone}' }}]\n", encoding="utf-8")
    monkeypatch.setattr(program.sys, "prefix", str(tmp_path))
    before = exe.stat().st_size
    with program._out_of_the_way("uv"):
        assert not exe.exists()
        if replaced:
            exe.write_text("new")
    assert exe.stat().st_size == (3 if replaced else before) and not gone.exists()


def test_an_unreadable_receipt_does_not_stop_an_update(monkeypatch, tmp_path):
    (tmp_path / "uv-receipt.toml").write_text("[tool", encoding="utf-8")
    monkeypatch.setattr(program.sys, "prefix", str(tmp_path))
    with program._out_of_the_way("uv"):
        pass


def test_from_source_there_is_nothing_to_run(capsys):
    assert cli.main(["update"]) == 0 and "git pull" in capsys.readouterr().out


def test_a_path_with_spaces_stays_in_one_piece(monkeypatch):
    ran = []
    monkeypatch.setattr(program, "which", lambda name: name)
    monkeypatch.setattr(program.subprocess, "run", lambda args, **_: ran.append(args) or type("Done", (), {"returncode": 0}))
    assert program._run(HERE, f'"{sys.executable}" -m pip --version') == 0
    assert ran == [[sys.executable, "-m", "pip", "--version"]]
