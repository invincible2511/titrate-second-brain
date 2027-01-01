import json
import subprocess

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
    monkeypatch.setattr(connect, "lasting_command", lambda found=None: EXE)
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
    ask, lines = ScriptedAsker("recommended", True), []
    assert wizard.run(ask, out=lines.append, home=home) == 0
    settings = json.loads((home / ".claude" / "settings.json").read_text(encoding="utf-8"))
    assert settings["hooks"]["UserPromptSubmit"][0]["hooks"][0]["command"] == EXE
    assert "  Claude Code: connected" in lines and "Restart Claude Code." in lines
    assert ask.asked[0][2] == ["recommended", "custom"]


def test_each_part_can_be_chosen(home):
    (home / ".claude").mkdir()
    (home / ".cursor").mkdir()
    ask, lines = ScriptedAsker("custom", ["mcp"], True), []
    assert wizard.run(ask, out=lines.append, home=home) == 0
    assert ask.asked[1][2] == [("hook", True), ("mcp", True)]
    assert not (home / ".claude" / "settings.json").exists() and (home / ".cursor" / "mcp.json").exists()
    assert "  Cursor: connected" in lines and any(line.startswith("Try it: tell Cursor") for line in lines)


def test_the_hook_is_offered_only_with_claude_code(home):
    (home / ".cursor").mkdir()
    ask = ScriptedAsker(True)
    assert wizard.run(ask, out=lambda _: None, home=home) == 0
    assert [kind for kind, *_ in ask.asked] == ["confirm"]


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
    assert wizard.run(ScriptedAsker("recommended", True), out=lines.append, home=home) == 2   # no uv on PATH here
    assert any("install the second-brain command" in line for line in lines)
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


def test_leaving_at_a_question_changes_nothing(home):
    class Leaves(ScriptedAsker):
        def confirm(self, message, default=True):
            raise KeyboardInterrupt

    (home / ".cursor").mkdir()
    with pytest.raises(wizard.Cancelled):
        wizard.run(Leaves(), out=lambda _: None, home=home)
    assert not (home / ".cursor" / "mcp.json").exists()


@pytest.mark.parametrize("found, says", [([], "Install one"), (["VS Code"], "GitHub Copilot"), (["Cursor"], "Open Cursor once")])
def test_without_a_connected_tool_the_setup_says_what_is_missing(home, monkeypatch, found, says):
    monkeypatch.setattr(connect, "detect_tools", lambda home: found)
    lines = []
    assert wizard.run(ScriptedAsker(), out=lines.append, home=home) == 0   # and asks nothing, as there is nothing to agree to
    end = "\n".join(lines[lines.index("") + 1:])
    assert "No AI tool is connected yet" in end and says in end and "Done." not in end


def test_the_last_line_says_whether_a_new_terminal_is_needed(home, monkeypatch):
    (home / ".cursor").mkdir()
    for lasting, says in ((EXE, ", type second-brain."), (None, ", open a new terminal and type second-brain.")):
        monkeypatch.setattr(connect, "lasting_command", lambda found=None, lasting=lasting: lasting)
        monkeypatch.setattr(wizard, "put_on_path", lambda exe, out: None)
        lines = []
        wizard.run(ScriptedAsker(True), out=lines.append, home=home)
        assert lines[-1].endswith(says)


def test_a_tool_whose_command_is_missing_is_named_with_the_reason(home):
    (home / ".codex").mkdir()
    lines = []
    assert wizard.run(ScriptedAsker(), out=lines.append, home=home) == 0
    text = "\n".join(lines)
    assert "the codex command is not on PATH" in text and "No AI tool is connected yet" in text and "Open Codex once" not in text


def test_claude_code_without_its_command_is_not_called_complete(home):
    (home / ".claude").mkdir()
    lines = []
    assert wizard.run(ScriptedAsker("recommended", True), out=lines.append, home=home) == 0
    assert "  Claude Code: connected" in lines and any("cannot save or search notes yet" in line for line in lines)
    assert not any(line.startswith("Try it") for line in lines)


def test_the_plugin_counts_as_connected(home):
    (home / ".claude").mkdir()
    (home / ".claude" / "settings.json").write_text('{"enabledPlugins": {"second-brain@titrate-second-brain": true}}', encoding="utf-8")
    lines = []
    assert wizard.run(ScriptedAsker(), out=lines.append, home=home) == 0
    assert "Claude Code is connected already, through its plugin." in lines and any("Done." in line for line in lines)


def test_running_setup_again_asks_for_no_restart(home):
    (home / ".cursor").mkdir()
    wizard.run(ScriptedAsker(True), out=lambda _: None, home=home)
    lines = []
    wizard.run(ScriptedAsker(True), out=lines.append, home=home)
    assert "  Cursor: connected already" in lines and not any("Restart" in line for line in lines)


@pytest.mark.parametrize("code, said, adds", [(0, "", False), (1, "already up-to-date", False), (1, "no shell found", True)])
def test_the_command_is_put_on_path_when_only_uv_knows_it(home, monkeypatch, code, said, adds):
    ran = []
    monkeypatch.setattr(connect, "lasting_command", lambda found=None: None)
    monkeypatch.setattr(wizard, "which", lambda name: "/fake/uv")
    monkeypatch.setattr(wizard.subprocess, "run", lambda cmd, **kw: ran.append(cmd[1:]) or subprocess.CompletedProcess(cmd, code, "", said))
    (home / ".cursor").mkdir()
    lines = []
    assert wizard.run(ScriptedAsker(True), out=lines.append, home=home) == 0
    assert ran == [["tool", "update-shell"]] and "  - put the second-brain command on your PATH" in lines
    assert any("Add this folder to your PATH" in line for line in lines) is adds
