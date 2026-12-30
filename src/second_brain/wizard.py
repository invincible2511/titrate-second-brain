"""The guided setup: `second-brain setup`, or `second-brain` with no command in a terminal.

Questions go through an Asker, so tests can answer them without a terminal. The real Asker uses questionary, which is
imported only here: the recall hook never pays for it.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from . import connect
from .config import SettingsError
from .doctor import mcp_tokens
from .files import display_path, notes_text, which


class Cancelled(KeyboardInterrupt):
    """The user left at a question."""


class Asker:
    """Arrow-key questions in a terminal."""

    def __init__(self) -> None:
        import questionary

        self.q = questionary

    @staticmethod
    def _answer(question):
        answer = question.ask()
        if answer is None:
            raise Cancelled
        return answer

    def confirm(self, message: str, default: bool = True) -> bool:
        return self._answer(self.q.confirm(message, default=default))

    def select(self, message: str, choices: list[tuple[str, str]], default: str | None = None) -> str:
        options = [self.q.Choice(title, value=value) for title, value in choices]
        return self._answer(self.q.select(message, choices=options, default=default))

    def text(self, message: str) -> str:
        return self._answer(self.q.text(message))

    def checkbox(self, message: str, choices: list[tuple[str, str, bool]]) -> list[str]:
        options = [self.q.Choice(title, value=value, checked=checked) for title, value, checked in choices]
        return self._answer(self.q.checkbox(message, choices=options))


def install_command(out) -> str | None:
    """Install a lasting `second-brain` command with uv. Only called after the user confirmed the plan."""
    uv = which("uv")
    result = subprocess.run([uv, *connect.INSTALL_COMMAND.split()[1:]], text=True) if uv else None
    if result is None or result.returncode != 0:
        out(f"Could not install the command. Run this yourself, then `second-brain setup`: {connect.INSTALL_COMMAND}")
        return None
    exe, reason = connect.find_executable()
    if not exe:
        out(f"Installed, but {reason}. Open a new terminal, then run `second-brain setup`.")
    elif Path(exe).parent not in [Path(p) for p in os.environ.get("PATH", "").split(os.pathsep) if p]:
        out("Tip: run `uv tool update-shell` and open a new terminal, so the second-brain command is found there.")
    return exe


def run(ask=None, out=print, home: Path | None = None) -> int:
    home = home or Path.home()
    ask = ask or Asker()
    out("Titrate Second Brain: notes on this computer that your AI tools can find again.")
    out("")
    tools = connect.detect_tools(home)
    out("AI tools found: " + (", ".join(tools) if tools else "none"))
    out("")

    found = connect.notes_to_reuse()
    if found and not ask.confirm(f"Titrate already keeps {notes_text(found['notes'])} in {display_path(found['folder'])}. "
                                 "Use the same folder?"):
        found = None
    turn_off = bool(found and found["on"]) and ask.confirm(
        "Turn the memory in Titrate off, so your AI tools do not get the same notes twice? The notes stay.")

    choices = [(f"Let your AI tools search and save notes (MCP server, about {mcp_tokens() or 670} tokens per session)",
                "mcp", True)]
    if connect.uses_claude_hook(home):
        choices.insert(0, ("Point Claude Code to a note when one fits your request (0 tokens until one does)", "hook", True))
    chosen = ask.checkbox("How should it connect? (space to tick, enter to go on)", choices)
    hook, mcp = "hook" in chosen, "mcp" in chosen

    exe, reason = connect.find_executable() if chosen else ("", "")
    out("")
    out("This will:")
    if exe is None:
        out(f"  - install a lasting second-brain command ({reason})")
    for step in connect.plan(home, hook=hook, mcp=mcp) or ["connect nothing yet (no supported tools chosen)"]:
        out(f"  - {step}")
    if found:
        out(f"  - use the notes in {display_path(found['folder'])}")
    if turn_off:
        out(f"  - turn memory off in {display_path(found['file'])}")
    if not ask.confirm("Go ahead?"):
        out("Nothing changed.")
        return 1
    if found:
        connect.use_titrate_notes(found)
    if exe is None:
        exe = install_command(out)
        if exe is None:
            out("Your AI tools are not connected yet.")
            return 2
    for line in connect.report_lines(connect.connect(home, exe, hook=hook, mcp=mcp)):
        out(f"  {line}")
    if turn_off:
        try:
            connect.turn_titrate_off(found)
            out("  Titrate: memory off (back on with: titrate memory on)")
        except (OSError, ValueError, SettingsError) as exc:
            out(f"  Titrate: its memory is still on ({exc}); turn it off with: titrate memory off")
    out("")
    out("Done. Restart your AI tools, then ask one to remember something.")
    out("Check any time with: second-brain doctor")
    return 0


def choose_uninstall(ask=None, notes: tuple[int, str] | None = None) -> str | None:
    """'keep', 'delete' (confirmed) or 'delete-notes', or None when the user backs out.

    notes: (count, folder) of the notes uninstall could delete; they get their own question, kept by default.
    """
    ask = ask or Asker()
    choice = ask.select("Uninstall the second brain. What about your settings?",
                        [("Keep my settings and notes, only disconnect my AI tools", "keep"),
                         ("Delete my settings", "delete")], default="keep")
    if choice == "delete" and not ask.confirm("Delete your settings? This cannot be undone.", default=False):
        return None
    if choice == "delete" and notes and ask.confirm(
            f"Also delete your {notes_text(notes[0])} in {notes[1]}? This cannot be undone.", default=False):
        return "delete-notes"
    return choice


def interactive() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()
