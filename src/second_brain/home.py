"""What `second-brain` shows on its own once it is set up: how things stand in plain words, and a short menu."""

from __future__ import annotations

from pathlib import Path

from . import product
from .files import notes_text
from .look import mark, paint


def is_set_up() -> bool:
    """Whether setup has run here, or an AI tool is connected in another way, such as the Claude Code plugin."""
    from .config import load_manifest
    from .connect import connections

    return bool(load_manifest()["changes"]) or any(connections(Path.home()).values())


def _tools() -> list[str]:
    from .connect import connections

    names = [name.rsplit(" ", 1)[0].replace(" (Copilot)", "") for name, on in connections(Path.home()).items() if on]
    return list(dict.fromkeys(names))


def show(out=print) -> None:
    import second_brain

    from .doctor import memory_report

    tools, memory = _tools(), memory_report()
    out("")
    out(f"  {paint(product.TITLE, 'bold', 'brand')} {paint(second_brain.__version__, 'soft')}")
    out(f"  {mark('good')} Connected to {', '.join(tools)}" if tools else
        f"  {mark('warn')} Not connected to an AI tool yet. Choose Change setup.")
    out("")
    if "error" in memory:
        out(f"  {mark('bad')} Your settings cannot be read: {memory['error']}")
    elif not memory["enabled"]:
        out(f"  {mark('off')} Notes    {paint('off', 'soft')}. Turn them on with: {product.COMMAND} on")
    else:
        off = paint("off", "soft")
        recall, backup = memory.get("recall"), memory.get("backup")
        out(f"  {mark('on')} Notes    {notes_text(memory.get('notes') or 0)}")
        out(f"  {mark('on' if recall else 'off')} Recall   {'on' if recall else off}")
        out(f"  {mark('on' if backup else 'off')} Backup   {'on' if backup else off}")
    out("")


def run(commands: dict, ask=None, out=print) -> int:
    """commands: what each choice runs, by name; the command line owns them."""
    from .wizard import Asker

    ask = ask or Asker()
    show(out)
    choices = [("Open my notes", "open"), ("Save a note", "add"), ("Change setup", "setup"), ("Check for problems", "doctor"),
               ("Update the second brain", "update"), ("Quit", "quit")]
    last = None
    while True:
        try:
            choice = ask.select("What would you like to do?", choices, default=last)
            if choice == "quit":
                return 0
            if choice == "add":
                text = ask.text("What should your AI tools remember?")
                if text.strip():
                    commands["add"](text)
            else:
                commands[choice]()
        except KeyboardInterrupt:
            out("")
            return 0
        if choice in ("open", "update"):   # a program that was just replaced should not go on
            return 0
        last = choice
        out("")
