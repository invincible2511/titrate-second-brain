"""The guided setup: `second-brain setup`, or `second-brain` with no command in a terminal.

Questions go through an Asker, so tests can answer them without a terminal.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from . import connect
from .ask import Asker
from .config import SettingsError
from .doctor import mcp_tokens
from .files import display_path, notes_text, which
from .look import mark, paint, say


class Cancelled(KeyboardInterrupt):
    """The user left at a question, before anything was changed."""


def install_command(out) -> str | None:
    """Install a lasting `second-brain` command with uv. Only called after the user confirmed the plan."""
    uv = which("uv")
    result = subprocess.run([uv, *connect.INSTALL_COMMAND.split()[1:]], text=True) if uv else None
    if result is None or result.returncode != 0:
        out("Could not install the command. Run these yourself:")
        out(f"    {connect.INSTALL_COMMAND}")
        out("    second-brain setup")
        return None
    exe, reason = connect.find_executable()
    if not exe:
        out(f"Installed, but {reason}. Open a new terminal, then run `second-brain setup`.")
    return exe


def put_on_path(exe: str, out) -> None:
    """uv made the command, in a folder that this terminal does not look in. uv adds the folder for new terminals."""
    uv = which("uv")
    shell = subprocess.run([uv, "tool", "update-shell"], capture_output=True, encoding="utf-8", errors="replace") if uv else None
    if shell is None or shell.returncode and "up-to-date" not in shell.stderr:   # which it is when setup runs twice in one terminal
        out("Add this folder to your PATH, so that the second-brain command is found:")
        out(f"    {Path(exe).parent}")


def run(ask=None, out=say, home: Path | None = None) -> int:
    home = home or Path.home()
    ask = ask or Asker()
    try:
        plan = _questions(ask, out, home)
    except KeyboardInterrupt:
        raise Cancelled from None
    if plan is None:
        out("Nothing changed.")
        return 1
    tools, hook, mcp, exe, found, turn_off = plan
    if found:
        connect.use_titrate_notes(found)
    if exe is None:
        exe = install_command(out)
        if exe is None:
            out("Your AI tools are not connected yet.")
            return 2
    if exe and not connect.lasting_command():
        put_on_path(exe, out)
    changes = connect.connect(home, exe, hook=hook, mcp=mcp)
    for line in connect.report_lines(changes):
        out(f"  {line}")
    if turn_off:
        try:
            connect.turn_titrate_off(found)
            out("  Titrate: memory off (back on with: titrate memory on)")
        except (OSError, ValueError, SettingsError) as exc:
            out(f"  Titrate: its memory is still on ({exc}); turn it off with: titrate memory off")
    out("")
    for line in _next_steps(tools, changes, wanted=hook or mcp, home=home):
        out(line)
    return 0


def _questions(ask, out, home: Path) -> tuple | None:
    """What to do: (tools found, hook, mcp, command or None, notes to reuse, turn Titrate's memory off). None is a no."""
    out(paint("Welcome to Titrate Second Brain", "bold", "brand"))
    out("Your notes as files on this computer, saved and found again by all your AI tools. Free, and no account.")
    out("")
    tools = connect.detect_tools(home)
    out("AI tools found: " + (", ".join(tools) if tools else "none yet"))
    out("")

    found = connect.notes_to_reuse()
    if found and not ask.confirm(f"Titrate already keeps {notes_text(found['notes'])} in {display_path(found['folder'])}. "
                                 "Use the same folder?"):
        found = None
    turn_off = bool(found and found["on"]) and ask.confirm(
        "Turn the memory in Titrate off, so your AI tools do not get the same notes twice? The notes stay.")

    hook, mcp = connect.uses_claude_hook(home), True
    tokens = f"about {mcp_tokens() or 650} tokens per session"
    if hook:
        out(f"Recommended lets your AI tools save and search notes ({tokens}), and points Claude Code to a note when one fits.")
        out("")
        if ask.select("How would you like to set it up?", [("Recommended", "recommended"), ("Let me choose", "custom")]) == "custom":
            chosen = ask.checkbox("How should it connect?", [
                ("Point Claude Code to a note when one fits your request (0 tokens until one does)", "hook", True),
                (f"Let your AI tools save and search notes (MCP server, {tokens})", "mcp", True)])
            hook, mcp = "hook" in chosen, "mcp" in chosen
    else:
        out(f"It lets your AI tools save and search notes ({tokens}).")

    exe = connect.find_executable()[0] if hook or mcp else ""
    steps = connect.plan(home, hook=hook, mcp=mcp)
    if connect.plugin_enabled(home):
        out("Claude Code is connected already, through its plugin.")
    if not steps and exe is not None and not found:   # nothing to agree to; the end says why
        return tools, hook, mcp, exe, None, False
    out("")
    out("It will:")
    if exe is None:
        out(f"  - install the second-brain command, and put it on your PATH ({connect.INSTALL_COMMAND})")
    elif exe and not connect.lasting_command():
        out("  - put the second-brain command on your PATH")
    for step in steps or ["connect no AI tool"]:
        out(f"  - {step}")
    if found:
        out(f"  - use the notes in {display_path(found['folder'])}")
    if turn_off:
        out(f"  - turn memory off in {display_path(found['file'])}")
    out("  - back up each settings file it changes; second-brain uninstall undoes all of this")
    return (tools, hook, mcp, exe, found, turn_off) if ask.confirm("Go ahead?") else None


def _next_steps(found: list[str], changes: list[dict], wanted: bool, home: Path) -> list[str]:
    """The end of the setup: whether it worked, what to try first, and how to come back."""
    again = "type second-brain" if connect.lasting_command() else "open a new terminal and type second-brain"
    connected = connect.connected(changes)
    if wanted and not connected and not connect.plugin_enabled(home):
        lines = [f"{mark('warn')} No AI tool is connected yet."]
        if changes:
            return [*lines, f"The lines above say why. Then {again}."]
        opened = [tool for tool in found if tool != "VS Code"]
        if opened:
            lines.append(f"Open {' or '.join(opened)} once, so that its settings exist.")
        if "VS Code" in found:
            lines.append("VS Code needs GitHub Copilot.")
        if not found:
            lines.append("Install one, such as Claude Code or Cursor.")
        return [*lines, f"Then {again}."]
    lines = [f"{mark('good')} Done."]
    new = connect.connected([c for c in changes if c["status"] == "added"])
    if new:
        lines.append(f"Restart {' and '.join(filter(None, (', '.join(new[:-1]), new[-1])))}.")
    savers = connect.connected([c for c in changes if c["kind"] != "hook"])
    if savers:
        lines.append(f'Try it: tell {savers[0]} "Remember that our weekly report is due on Friday". In a new session, ask when it is due.')
    return [*lines, f"To see your notes and how things stand, {again}."]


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
