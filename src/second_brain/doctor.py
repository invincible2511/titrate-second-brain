"""What the second brain costs your AI tools and whether it is healthy. Read only."""

from __future__ import annotations

import json
from pathlib import Path

import second_brain

from . import product
from .files import cache_dir, display_path, notes_text, printable

CHARS_PER_TOKEN = 4
# a typical note pointer: a project note (their ids are the longest) with a 24-character title
MEMORY_SAMPLE = ("github%2Ecom%2Fyou%2Fapp:github2Ecom2Fyou2Fapp-227701d59d/kafka-client-version.md",
                 "Pin Kafka clients to 3.7", "2026-01-01")


def mcp_tokens() -> int | None:
    """Standing cost of the MCP tool definitions and the server's instructions, or None when the server cannot load. Measuring opens no notes."""
    try:
        import asyncio

        from .mcp_server import build_server

        server = build_server(memory=object())
        tools = asyncio.run(server.list_tools())
    except Exception:   # reported rather than failing
        return None
    given = {"name", "description", "inputSchema"}   # the rest is for the program around the AI, not for the AI
    return tokens(json.dumps([t.model_dump(include=given, exclude_none=True) for t in tools]) + (server.instructions or ""))


def tokens(text: str) -> int:
    return -(-len(text) // CHARS_PER_TOKEN)


def team_report(root: Path, rel: str) -> dict:
    """The team notes folder with its note count, as a refresh would index it, or the reason it is not read."""
    out: dict = {"folder": rel}
    try:
        from . import team
        from .project import notes_folder
        from .settings import load
        from .store import SkippedName, iter_team, team_exclude

        shared = team.Team("", root, rel, notes_folder(root, rel))   # only the folder is walked here
        errors: list[OSError] = []
        out["notes"] = sum(1 for _ in iter_team(shared, errors, team_exclude(load(), shared)))
        out["left_out"] = sum(isinstance(e, SkippedName) for e in errors)
    except Exception as exc:   # doctor only reports
        out["problem"] = str(exc) or type(exc).__name__
    return out


def memory_report() -> dict:
    """Off, or on with its note count, folder, index health and recall's ledger. Read only; a problem is reported,
    never raised."""
    try:
        from .api import overview
        from .settings import load

        cfg = load()
        out = overview(cfg)
    except Exception as exc:
        return {"enabled": None, "error": str(exc) or type(exc).__name__}
    if out.get("recall"):
        try:
            from .review import ledger, snapshot

            out["ledger"] = ledger(cfg, snapshot(cfg, cache_dir()))
        except Exception:   # the ledger is a nicety; the Memory line stands without it
            pass
    return out


def render_memory(m: dict) -> str:
    line = _memory_state(m)
    line += f"\n  Warning: {m['exposed']}" if m.get("exposed") else ""
    if m.get("ledger", {}).get("pointers"):
        from .review import ledger_line

        line += f"\n  {ledger_line(m['ledger'])} (details: {product.COMMAND} review)"
    return line


def _memory_state(m: dict) -> str:
    if "error" in m:
        return f"Memory: settings not readable ({m['error']})"
    if not m["enabled"]:
        return f"Memory: off (turn it on with: {product.COMMAND} on)"
    where = display_path(m["data_dir"])
    if m["index"] == "ok":
        return f"Memory: on, {notes_text(m['notes'])} in {where}, index ok, {_recall(m)}"
    if m["index"] == "missing" and not (Path(m["data_dir"]) / "notes").is_dir():
        return f"Memory: on, no notes yet; they will be kept in {where}, {_recall(m)}"
    if m["index"] == "missing":
        return f"Memory: on, in {where}, index not built yet ({product.COMMAND} rebuild), {_recall(m)}"
    return (f"Memory: on, in {where}, index {m['index']}; it is rebuilt from the notes when memory next opens,"
            f" {_recall(m)}")


def _recall(m: dict) -> str:
    from . import meaning

    lost = m.get("meaning") and not meaning.ready()
    return (("recall on" if m.get("recall") else f"recall off ({product.COMMAND} recall on)")
            + (", search by meaning on" if m.get("meaning") else "")
            + (f", but its files are missing ({product.COMMAND} meaning on)" if lost else ""))


def _team_line(n: dict) -> str:
    if "problem" in n:
        return f"{n['folder']}, not read: {n['problem']}"
    if "notes" not in n:
        return f"{n['folder']}, not read while memory is off"
    left = f", {n['left_out']} left out (see memory_status)" if n.get("left_out") else ""
    return f"{n['folder']}, {n['notes']:,} team note{'s' * (n['notes'] != 1)}{left}"


def project_report(start: Path, memory_on: bool) -> dict | None:
    """The project file found from start and its team notes folder, counted when the second brain is on; None when no
    project file names one or has a [memory] key that is not used."""
    from .project import MAX_BYTES, _memory, find_project, parse

    path = find_project(start)
    if path is None:
        return None
    out: dict = {"file": display_path(path)}
    try:
        if path.stat().st_size > MAX_BYTES:
            return {**out, "error": "it is too large"}
        rel, out["ignored"] = _memory(parse(path.read_bytes()))
    except (OSError, ValueError, RecursionError) as exc:
        return {**out, "error": str(exc)}
    if rel:
        out["notes"] = team_report(path.parent, rel) if memory_on else {"folder": rel}
    return out if rel or out["ignored"] else None


def report(start: Path | None = None, home: Path | None = None) -> dict:
    from .config import trusted_projects
    from .connect import connections, detect_tools, titrate_memory
    from .hooks import MEMORY_NOTICE, memory_line
    from .project import skipped_projects

    memory = memory_report()
    on, costs = bool(memory.get("enabled")), {}
    mcp = mcp_tokens()
    if on and mcp is not None:
        costs["MCP tools (every session)"] = mcp
    if memory.get("recall"):
        costs["recall (per note)"] = tokens(memory_line(*MEMORY_SAMPLE))
        costs["recall (notice)"] = tokens(MEMORY_NOTICE)
    start, home, titrate = start or Path.cwd(), home or Path.home(), titrate_memory()
    return {"version": second_brain.__version__, "memory": memory, "tools": detect_tools(home), "connections": connections(home),
            "token_costs": costs, "project": project_report(start, on),
            "project_files_not_used": [{"file": str(path), "reason": why} for path, why in skipped_projects(start)],
            "settings_ignored": trusted_projects()[1], "titrate_memory_on": on and bool(titrate and titrate["on"])}


def render(data: dict) -> str:
    lines = [f"{product.TITLE} {data['version']}"]
    if data["token_costs"]:
        lines += ["", "Token cost", *(f"  {label:<28} ~{value:,} tokens" for label, value in data["token_costs"].items())]
    linked = [name for name, on in data["connections"].items() if on]
    lines += ["", f"AI tools found: {', '.join(data['tools']) or 'none'}",
              f"Connected: {', '.join(linked) or f'none yet (run: {product.COMMAND} setup)'}"]
    if data["connections"].get("Claude Code plugin") and (data["connections"].get("Claude Code hook")
                                                          or data["connections"].get("Claude Code MCP")):
        lines.append(f"The plugin and `{product.COMMAND} connect` both connect Claude Code, so notes and tools come twice;"
                     f" keep one ({product.COMMAND} uninstall --keep-data leaves only the plugin)")
    if data["titrate_memory_on"]:
        lines.append("Titrate's memory is on too, so a tool connected to both gets notes twice; to stop that: titrate memory off")
    project = data["project"]
    if project:
        lines += ["", f"Project file: {project['file']}"]
        lines += [f"  not read: {project['error']}"] if "error" in project else []
        lines += [f"  notes  {_team_line(project['notes'])}"] if "notes" in project else []
        lines += [f"  ignored  {key}" for key in project.get("ignored", [])]
    lines += [f"Not using {skipped['file']}: {skipped['reason']}" for skipped in data["project_files_not_used"]]
    lines += [f"Settings: ignoring {problem}" for problem in data["settings_ignored"]]
    # file names and keys from a cloned repository are in some of these
    return "\n".join([lines[0], render_memory(data["memory"]), *map(printable, lines[1:])])
