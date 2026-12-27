import json

import pytest

from second_brain import cli, config, connect, wizard

EXE = "/opt/second-brain/bin/second-brain"


class ScriptedAsker:
    """Answers questions from a script, and records what was asked."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.asked = []

    def _next(self, kind, message, options=None):
        self.asked.append((kind, message, options))
        return self.answers.pop(0)

    def confirm(self, message, default=True):
        return self._next("confirm", message)

    def select(self, message, choices, default=None):
        return self._next("select", message, [v for _, v in choices])

    def checkbox(self, message, choices):
        return self._next("checkbox", message, [(v, ticked) for _, v, ticked in choices])


@pytest.fixture
def home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("PATH", "")
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.setattr(connect.Path, "home", lambda: home)
    monkeypatch.setattr(connect, "find_executable", lambda: (EXE, ""))
    monkeypatch.setattr(wizard, "mcp_tokens", lambda: 673)
    return home


@pytest.fixture
def titrate(home):
    base = config.config_dir().parent / "titrate"
    note = base / "memory" / "notes" / "global" / "a.md"
    note.parent.mkdir(parents=True)
    note.write_text("# A\nb\n", encoding="utf-8")
    (base / "titrate.toml").write_text("[memory]\nenabled = true\n", encoding="utf-8")
    return base


def test_full_setup_connects_claude_code(home):
    (home / ".claude").mkdir()
    ask, lines = ScriptedAsker(["hook", "mcp"], True), []
    assert wizard.run(ask, out=lines.append, home=home) == 0
    settings = json.loads((home / ".claude" / "settings.json").read_text(encoding="utf-8"))
    assert settings["hooks"]["UserPromptSubmit"][0]["hooks"][0]["command"] == EXE
    assert any("Claude Code (recall hook): added" in line for line in lines)
    assert ask.asked[0][2] == [("hook", True), ("mcp", True)]


def test_the_hook_is_offered_only_with_claude_code(home):
    ask = ScriptedAsker(["mcp"], True)
    assert wizard.run(ask, out=lambda _: None, home=home) == 0
    assert ask.asked[0][2] == [("mcp", True)]


def test_saying_no_changes_nothing(home, titrate):
    (home / ".claude").mkdir()
    before = (titrate / "titrate.toml").read_bytes()
    lines = []
    assert wizard.run(ScriptedAsker(True, True, ["hook"], False), out=lines.append, home=home) == 1
    assert lines[-1] == "Nothing changed." and not (home / ".claude" / "settings.json").exists()
    assert not config.settings_path().exists() and (titrate / "titrate.toml").read_bytes() == before


def test_titrates_notes_are_offered_and_its_memory_turned_off(home, titrate):
    ask, lines = ScriptedAsker(True, True, ["mcp"], True), []
    assert wizard.run(ask, out=lines.append, home=home) == 0
    assert "Titrate already keeps 1 note in" in ask.asked[0][1]
    assert config.load_settings()["memory"]["data_dir"] == str((titrate / "memory").resolve())
    assert "enabled = false" in (titrate / "titrate.toml").read_text(encoding="utf-8")
    assert any("back on with: titrate memory on" in line for line in lines)


def test_titrates_notes_can_be_left_alone(home, titrate):
    ask = ScriptedAsker(False, ["mcp"], True)
    assert wizard.run(ask, out=lambda _: None, home=home) == 0
    assert not config.settings_path().exists()
    assert "enabled = true" in (titrate / "titrate.toml").read_text(encoding="utf-8")


def test_a_missing_command_is_part_of_the_plan_and_a_failed_install_connects_nothing(home, monkeypatch):
    (home / ".claude").mkdir()
    monkeypatch.setattr(connect, "find_executable", lambda: (None, "not on PATH"))
    lines = []
    assert wizard.run(ScriptedAsker(["hook"], True), out=lines.append, home=home) == 2   # no uv on PATH here
    assert any("install a lasting second-brain command (not on PATH)" in line for line in lines)
    assert any("uv tool install titrate-second-brain" in line for line in lines)
    assert not (home / ".claude" / "settings.json").exists()


def test_setup_reports_a_broken_settings_file_cleanly(home, monkeypatch, capsys):
    config.settings_path().parent.mkdir(parents=True, exist_ok=True)
    config.settings_path().write_text("memory = [", encoding="utf-8")
    monkeypatch.setattr(wizard, "interactive", lambda: True)
    assert cli.main([]) == 2
    assert "could not be read" in capsys.readouterr().err


def test_setup_without_a_terminal_points_to_connect(monkeypatch, capsys):
    monkeypatch.setattr(wizard, "interactive", lambda: False)
    assert cli.main(["setup"]) == 2
    assert "second-brain connect --yes" in capsys.readouterr().err


@pytest.mark.parametrize(("answers", "expected"), [(["keep"], "keep"), (["delete", True], "delete"), (["delete", False], None)])
def test_uninstall_choice(answers, expected):
    assert wizard.choose_uninstall(ScriptedAsker(*answers)) == expected


@pytest.mark.parametrize("stop, says", [(wizard.Cancelled, "Nothing changed."), (KeyboardInterrupt, "second-brain doctor")])
def test_stopping_setup_says_what_is_true(monkeypatch, capsys, stop, says):
    def run():
        raise stop

    monkeypatch.setattr(wizard, "interactive", lambda: True)
    monkeypatch.setattr(wizard, "run", run)
    assert cli.main(["setup"]) == 1
    out = capsys.readouterr().out
    assert says in out and ("Nothing changed" in out) == (stop is wizard.Cancelled)
