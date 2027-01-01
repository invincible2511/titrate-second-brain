"""Connect the second brain to AI tools, and take it out again.

Rules every change follows:
- Only tools that are already installed are touched; no settings are created for tools the user does not have.
- A settings file is backed up, parsed, given or relieved of our entry only, and written back. Everything else in it is
  kept. A file that is not plain JSON, or not shaped as expected, is never rewritten: the user gets the exact snippet to
  paste instead.
- An existing `second-brain` entry that was not written here is left alone.
- Every change is recorded as soon as it is made, so uninstall removes exactly what connect added, keeps any edits made
  since, and keeps a record of anything it could not remove so a later uninstall can try again.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import tomllib
from pathlib import Path

from . import config
from .files import cache_dir, display_path, notes_text, which, write_atomic

NAME = "second-brain"   # the command, and the MCP server's name in each tool's settings
# Never the other name in settings: Titrate takes a command that starts with "titrate" for its own and removes it.
COMMANDS = {NAME, "titrate-second-brain"}
INSTALL_COMMAND = "uv tool install titrate-second-brain"
PROMPT = "UserPromptSubmit"
HOOK_ARGS = ["hook", "claude-code"]
HOOK_TIMEOUT = 10   # seconds; the hook answers in well under one
DONE = {"removed", "nothing to remove", "file is gone"}
WORKS = ("added", "already there")
ONCE = ", so it cannot save or search notes yet. Once it is, run: second-brain setup"


def app_config_dir(home: Path) -> Path:
    """Where desktop apps keep settings: AppData/Roaming, Library/Application Support or ~/.config."""
    if os.name == "nt":
        return Path(os.environ.get("APPDATA") or home / "AppData" / "Roaming")
    if sys.platform == "darwin":
        return home / "Library" / "Application Support"
    return Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config")


def claude_dir(home: Path) -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or home / ".claude")


def claude_state(home: Path) -> Path:
    """The file where Claude Code's own CLI keeps its MCP servers."""
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or home) / ".claude.json"


def codex_dir(home: Path) -> Path:
    return Path(os.environ.get("CODEX_HOME") or home / ".codex")


def mcp_targets(home: Path, exe: str) -> list[dict]:
    """Tools configured through a JSON file: where the file is, where servers live in it, and our entry."""
    app = app_config_dir(home)
    plain = {"command": exe, "args": ["mcp"]}
    opencode = home / ".config" / "opencode"
    return [
        {"tool": "Claude Desktop", "folder": app / "Claude", "file": app / "Claude" / "claude_desktop_config.json",
         "keys": ["mcpServers"], "entry": plain},
        {"tool": "Cursor", "folder": home / ".cursor", "file": home / ".cursor" / "mcp.json",
         "keys": ["mcpServers"], "entry": plain},
        {"tool": "Windsurf", "folder": home / ".codeium" / "windsurf",
         "file": home / ".codeium" / "windsurf" / "mcp_config.json", "keys": ["mcpServers"], "entry": plain},
        {"tool": "Gemini CLI", "folder": home / ".gemini", "file": home / ".gemini" / "settings.json",
         "keys": ["mcpServers"], "entry": plain},
        {"tool": "VS Code (Copilot)", "folder": home / ".copilot", "file": home / ".copilot" / "mcp-config.json",
         "keys": ["mcpServers"], "entry": {"type": "stdio", "command": exe, "args": ["mcp"], "tools": ["*"]}},
        {"tool": "OpenCode", "folder": opencode, "file": opencode / "opencode.json", "keys": ["mcp", "servers"],
         "entry": {"type": "local", "command": [exe, "mcp"]}, "unless": opencode / "opencode.jsonc"},
    ]


def find_executable() -> tuple[str | None, str]:
    """An absolute path to a lasting `second-brain` command, or None with the reason."""
    found = _on_path()
    lasting = lasting_command(found) or _uv_command()
    if lasting:
        # absolute(), not resolve(): a package manager's symlink keeps working after upgrades, its target may not.
        return str(Path(lasting).absolute()), ""
    if found:
        return None, (f"{NAME} is running from a temporary uvx environment; install it for good with: "
                      f"{INSTALL_COMMAND}")
    return None, f"the {NAME} command is not on PATH; install it with: {INSTALL_COMMAND}"


def _on_path() -> list[str]:
    """Every folder on PATH, not the first match: uvx and npx put their own short-lived copy in front of an installed one."""
    return [exe for folder in os.environ.get("PATH", "").split(os.pathsep) for exe in [which(NAME, path=folder)] if exe]


def lasting_command(found: list[str] | None = None) -> str | None:
    """The command a new request in this terminal would find, unless it is a short-lived one."""
    return next((exe for exe in (_on_path() if found is None else found) if not _temporary(exe)), None)


def _temporary(exe: str) -> bool:
    path = exe.replace(os.sep, "/").lower()
    return any(part in path for part in ("/archive-v0/", "/uv/cache/", "/.cache/uv/", "/_npx/"))


def _uv_command() -> str | None:
    """The command `uv tool install` made, also while its folder is not on PATH yet, as right after installing uv."""
    uv = which("uv")
    if not uv:
        return None
    try:
        folder = subprocess.run([uv, "tool", "dir", "--bin"], capture_output=True, encoding="utf-8", errors="replace",
                                timeout=30).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return None
    return which(NAME, path=folder) if folder else None


def _read_json(path: Path) -> tuple[dict | None, str]:
    """(data, problem). Missing file gives an empty dict; anything not a plain JSON object is a problem, not data."""
    if not path.exists():
        return {}, ""
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, ValueError):
        return None, "is not plain JSON (it may have comments), so it will not be rewritten"
    return (data, "") if isinstance(data, dict) else (None, "does not hold a JSON object")


def _backup(path: Path, tool: str) -> str | None:
    if not path.exists():
        return None
    folder = config.backups_dir()
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)   # copies of tool settings may hold tokens
    slug = re.sub(r"[^a-z0-9]+", "-", tool.lower()).strip("-")
    stem = f"{time.strftime('%Y%m%d-%H%M%S')}-{slug}-{path.name}"
    target, n = folder / stem, 1
    while target.exists():
        n += 1
        target = folder / f"{n}-{stem}"
    shutil.copy2(path, target)
    return str(target)


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    write_atomic(path, json.dumps(data, indent=2) + "\n")


def _is_ours(command) -> bool:
    return Path(str(command)).stem.lower() in COMMANDS


def _is_our_hook(handler) -> bool:
    return isinstance(handler, dict) and handler.get("args") == HOOK_ARGS and _is_ours(handler.get("command", ""))


def _is_our_entry(entry) -> bool:
    """An MCP entry written here, possibly for an older path of the command."""
    if not isinstance(entry, dict):
        return False
    command = entry.get("command")
    parts = command if isinstance(command, list) else [command, *(entry.get("args") or [])]
    return bool(parts) and _is_ours(parts[0]) and list(parts[1:]) == ["mcp"]


def _prompt_groups(data: dict) -> list | None:
    """The prompt event's list of handler groups, created if absent; None when the file has an unexpected shape."""
    hooks = data.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        return None
    groups = hooks.setdefault(PROMPT, [])
    if not isinstance(groups, list) or not all(isinstance(g, dict) and isinstance(g.get("hooks", []), list) for g in groups):
        return None
    return groups


def add_claude_hook(home: Path, exe: str) -> dict:
    path = claude_dir(home) / "settings.json"
    record = {"tool": "Claude Code", "kind": "hook", "file": str(path)}
    data, problem = _read_json(path)
    groups = _prompt_groups(data) if data is not None else None
    if groups is None:
        return {**record, "status": "skipped", "reason": problem or "has hooks in an unexpected shape"}
    ours = [h for g in groups for h in g.get("hooks", []) if _is_our_hook(h)]
    if ours and all(h["command"] == exe for h in ours):
        return {**record, "status": "already there"}
    backup = _backup(path, "Claude Code")
    for handler in ours:   # the command moved, after a reinstall for example
        handler["command"] = exe
    if not ours:
        groups.append({"hooks": [{"type": "command", "command": exe, "args": HOOK_ARGS, "timeout": HOOK_TIMEOUT}]})
    _write_json(path, data)
    return {**record, "status": "added", "backup": backup}


def remove_claude_hook(path: Path) -> str:
    if not path.exists():
        return "file is gone"
    data, problem = _read_json(path)
    if data is None:
        return problem
    hooks = data.get("hooks")
    groups = hooks.get(PROMPT) if isinstance(hooks, dict) else None
    if not isinstance(groups, list):
        return "nothing to remove"
    kept, changed = [], False
    for group in groups:
        handlers = group.get("hooks") if isinstance(group, dict) else None
        if isinstance(handlers, list):
            rest = [h for h in handlers if not _is_our_hook(h)]
            if len(rest) < len(handlers):
                changed = True
                if not rest:
                    continue
                group = {**group, "hooks": rest}
        kept.append(group)
    if not changed:
        return "nothing to remove"
    if kept:
        hooks[PROMPT] = kept
    else:
        del hooks[PROMPT]
        if not hooks:
            del data["hooks"]
    _write_json(path, data)
    return "removed"


def _container(data: dict, keys: list[str], create: bool) -> dict | None:
    node = data
    for key in keys:
        if key not in node and create:
            node[key] = {}
        node = node.get(key)
        if not isinstance(node, dict):
            return None
    return node


def add_json_mcp(target: dict) -> dict:
    record = {"tool": target["tool"], "kind": "mcp", "file": str(target["file"]), "keys": target["keys"],
              "entry": target["entry"]}
    snippet_body: dict = {NAME: target["entry"]}
    for key in reversed(target["keys"]):
        snippet_body = {key: snippet_body}
    snippet = json.dumps(snippet_body)
    if target.get("unless") and target["unless"].exists():
        return {**record, "status": "skipped", "paste": snippet,
                "reason": f"uses {target['unless'].name}, which may hold comments, so it will not be edited"}
    data, problem = _read_json(target["file"])
    node = _container(data, target["keys"], create=True) if data is not None else None
    if node is None:
        return {**record, "status": "skipped", "paste": snippet, "reason": problem or "has servers in an unexpected shape"}
    if node.get(NAME) == target["entry"]:
        return {**record, "status": "already there"}
    if NAME in node and not _is_our_entry(node[NAME]):
        return {**record, "status": "skipped", "reason": f"already has a different entry named {NAME}; left as it is"}
    backup = _backup(target["file"], target["tool"])
    node[NAME] = target["entry"]
    _write_json(target["file"], data)
    return {**record, "status": "added", "backup": backup}


def remove_json_mcp(path: Path, keys: list[str], entry: dict | None = None) -> str:
    if not path.exists():
        return "file is gone"
    data, problem = _read_json(path)
    if data is None:
        return problem
    node = _container(data, keys, create=False)
    if node is None or NAME not in node:
        return "nothing to remove"
    if entry is not None and node[NAME] != entry and not _is_our_entry(node[NAME]):
        return "nothing to remove"   # someone changed it since; it is theirs now
    del node[NAME]
    parents = [(data, keys[0])]
    for i in range(1, len(keys)):
        parents.append((_container(data, keys[:i], create=False), keys[i]))
    for parent, key in reversed(parents):   # drop containers that only held our entry
        if parent[key]:
            break
        del parent[key]
    _write_json(path, data)
    return "removed"


def _run_mcp_cli(record: dict, action: str, cmd: list[str], env: dict | None = None) -> dict:
    try:
        result = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace", timeout=60, env=env)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {**record, "status": "skipped", "reason": str(exc)}
    if result.returncode == 0:
        return {**record, "status": "added" if action == "add" else "removed"}
    message = (result.stderr or result.stdout).strip()
    return {**record, "status": "skipped", "reason": message[:200]}


def claude_mcp(action: str, state: Path, exe: str = "") -> dict:
    """Claude Code keeps MCP servers in its own state file, so its CLI does the edit; that file is only read here."""
    record = {"tool": "Claude Code", "kind": "mcp-cli", "file": str(state)}
    data, problem = _read_json(state)
    if data is None:
        return {**record, "status": "skipped", "reason": f"{state} {problem}"}
    entry = (_container(data, ["mcpServers"], create=False) or {}).get(NAME)
    if action == "remove" and not _is_our_entry(entry):   # gone, or someone changed it since; it is theirs now
        return {**record, "status": "nothing to remove"}
    claude = which("claude")
    if not claude:   # a removal stays on record, so an uninstall from a shell that has the command can finish it
        return {**record, "status": "skipped", "reason": "the claude command is not on PATH" + (ONCE if action == "add" else "")}
    if action == "add":
        if entry is not None and not _is_our_entry(entry):
            return {**record, "status": "skipped", "reason": f"already has a different entry named {NAME}; left as it is"}
        if entry is not None and entry["command"] == exe:
            return {**record, "status": "already there"}
        if entry is not None:   # the command moved, and the CLI refuses to replace an entry
            gone = claude_mcp("remove", state)
            if gone["status"] not in DONE:
                return gone
        cmd = [claude, "mcp", "add", "--transport", "stdio", "--scope", "user", NAME, "--", exe, "mcp"]
    else:
        cmd = [claude, "mcp", "remove", NAME, "--scope", "user"]
    # the CLI must change the file checked above, also when CLAUDE_CONFIG_DIR has changed since
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CONFIG_DIR"}
    if state.parent != Path.home():
        env["CLAUDE_CONFIG_DIR"] = str(state.parent)
    return _run_mcp_cli(record, action, cmd, env=env)


def _codex_servers(path: Path) -> dict | None:
    """The mcp_servers table of Codex's config.toml, empty when there is none; None when it cannot be read."""
    if not path.exists():
        return {}
    try:
        servers = tomllib.loads(path.read_text(encoding="utf-8-sig")).get("mcp_servers", {})
    except (OSError, UnicodeDecodeError, ValueError):
        return None
    return servers if isinstance(servers, dict) else None


def codex_mcp(action: str, path: Path, exe: str = "") -> dict:
    """Codex's CLI edits its config.toml, so that file is never rewritten here; path is that config.toml."""
    record = {"tool": "Codex", "kind": "mcp-cli", "file": str(path)}
    codex = which("codex")
    if not codex:
        if action == "remove" and not _is_our_entry((_codex_servers(path) or {}).get(NAME)):
            return {**record, "status": "nothing to remove"}
        # Kept on record, so a later uninstall from a shell where codex is on PATH can still remove the entry.
        return {**record, "status": "skipped", "reason": "the codex command is not on PATH" + (ONCE if action == "add" else "")}
    servers = _codex_servers(path)
    if servers is None:
        return {**record, "status": "skipped", "reason": f"{path} is not valid TOML; fix it and try again"}
    entry = servers.get(NAME)
    if action == "add":
        # Codex's CLI replaces an entry of the same name without asking, so a user's own entry is checked for first.
        if entry is not None and not _is_our_entry(entry):
            return {**record, "status": "skipped",
                    "reason": f"already has a different entry named {NAME}; left as it is"}
        if entry is not None and entry.get("command") == exe:
            return {**record, "status": "already there"}
        cmd = [codex, "mcp", "add", NAME, "--", exe, "mcp"]
    else:
        if not _is_our_entry(entry):   # gone, or someone changed it since; it is theirs now
            return {**record, "status": "nothing to remove"}
        cmd = [codex, "mcp", "remove", NAME]
    # CODEX_HOME pins the CLI to the config.toml checked above, which is also the one uninstall finds recorded.
    return _run_mcp_cli(record, action, cmd, env={**os.environ, "CODEX_HOME": str(path.parent)})


def plugin_enabled(home: Path) -> bool:
    """Our Claude Code plugin brings the hook and the MCP server itself."""
    data, _ = _read_json(claude_dir(home) / "settings.json")
    plugins = (data or {}).get("enabledPlugins")
    return isinstance(plugins, dict) and any(on is True and name.startswith(f"{NAME}@") for name, on in plugins.items())


def uses_claude_hook(home: Path) -> bool:
    return claude_dir(home).exists() and not plugin_enabled(home)


def _uses_claude_mcp(home: Path) -> bool:
    return uses_claude_hook(home) and bool(which("claude"))


def _uses_codex_mcp(home: Path) -> bool:
    return codex_dir(home).exists() and bool(which("codex"))


def detect_tools(home: Path) -> list[str]:
    """The AI tools on this machine, as far as their command or settings folder tells."""
    app = app_config_dir(home)
    known = [("Claude Code", "claude", [claude_dir(home)]), ("Claude Desktop", "", [app / "Claude"]),
             ("Codex", "codex", [codex_dir(home)]), ("Cursor", "cursor", [home / ".cursor"]),
             ("VS Code", "code", [app / "Code" / "User"]), ("Windsurf", "windsurf", [home / ".codeium" / "windsurf"]),
             ("Gemini CLI", "gemini", [home / ".gemini"]),
             ("OpenCode", "opencode", [home / ".config" / "opencode", app / "opencode"])]
    return [name for name, command, folders in known
            if (command and which(command)) or any(f.exists() for f in folders)]


def connections(home: Path) -> dict[str, bool]:
    """Where a hook or MCP entry of ours is found. Read only."""
    def has(path: Path, look) -> bool:
        data, _ = _read_json(path)
        if data is not None:
            return look(data)
        with contextlib.suppress(OSError):   # not plain JSON, perhaps with comments: look for the name in the text
            return f'"{NAME}' in path.read_text(encoding="utf-8", errors="replace")
        return False

    def hooked(data: dict) -> bool:
        return any(_is_our_hook(h) for g in _prompt_groups(data) or [] for h in g.get("hooks", []))

    def listed(keys: list[str]):
        return lambda data: NAME in (_container(data, keys, create=False) or {})

    found = {"Claude Code plugin": plugin_enabled(home),
             "Claude Code hook": has(claude_dir(home) / "settings.json", hooked),
             "Claude Code MCP": has(claude_state(home), listed(["mcpServers"])),
             "Codex MCP": NAME in (_codex_servers(codex_dir(home) / "config.toml") or {})}
    for target in mcp_targets(home, NAME):
        files = [target["file"], *([target["unless"]] if target.get("unless") else [])]
        found[f"{target['tool']} MCP"] = any(has(f, listed(target["keys"])) for f in files)
    return found


def plan(home: Path, hook: bool, mcp: bool) -> list[str]:
    """What connect would do, in plain words, without changing anything."""
    steps = []
    if hook and uses_claude_hook(home):
        steps.append(f"Claude Code: point it to a note when one fits (a hook in {claude_dir(home) / 'settings.json'})")
    if mcp:
        if _uses_claude_mcp(home):
            steps.append("Claude Code: let it save and search notes (claude mcp add --scope user)")
        if _uses_codex_mcp(home):
            steps.append(f"Codex: let it save and search notes (codex mcp add, in {codex_dir(home) / 'config.toml'})")
        steps += [f"{t['tool']}: let it save and search notes (MCP server in {t['file']})"
                  for t in mcp_targets(home, NAME) if t["folder"].exists()]
    return steps


def _record(change: dict) -> None:
    """Save an added change straight away, so a later failure can never leave it untracked."""
    # one that was there already is ours too, perhaps from a run that could not record it
    if change.get("status") not in ("added", "already there"):
        return
    manifest = config.load_manifest()
    entry = {k: v for k, v in change.items() if k != "status"}
    key = (change["tool"], change["kind"], change.get("file"))
    for i, c in enumerate(manifest["changes"]):
        if (c.get("tool"), c.get("kind"), c.get("file")) == key:
            manifest["changes"][i] = {**c, **entry}
            break
    else:
        manifest["changes"].append(entry)
    config.save_manifest(manifest)


def connect(home: Path, exe: str, hook: bool, mcp: bool) -> list[dict]:
    """Connect the installed tools; each change is recorded as it is made."""
    steps = []
    if hook and uses_claude_hook(home):
        steps.append(("Claude Code", lambda: add_claude_hook(home, exe)))
    if mcp:
        if uses_claude_hook(home):   # without its command this says so, and so does the next one
            steps.append(("Claude Code", lambda: claude_mcp("add", claude_state(home), exe)))
        if codex_dir(home).exists():
            steps.append(("Codex", lambda: codex_mcp("add", codex_dir(home) / "config.toml", exe)))
        steps += [(t["tool"], lambda t=t: add_json_mcp(t)) for t in mcp_targets(home, exe) if t["folder"].exists()]
    return _apply(steps)


def _apply(steps: list[tuple]) -> list[dict]:
    changes = []
    for tool, step in steps:
        try:
            change = step()
        except Exception as exc:   # one tool's odd settings must not stop the others or lose the record
            change = {"tool": tool, "kind": "error", "status": "skipped", "reason": f"{type(exc).__name__}: {exc}"}
        try:
            _record(change)
        except OSError as exc:
            change = {**change, "reason": f"but uninstall will not know of it ({exc}); run connect again"}
        changes.append(change)
    return changes


def connected(changes: list[dict]) -> list[str]:
    """The AI tools that these changes left connected."""
    return list(dict.fromkeys(c["tool"] for c in changes if c["status"] in WORKS))


def report_lines(changes: list[dict]) -> list[str]:
    """What connect did: one line for each AI tool, and in full whatever did not go as planned."""
    lines = []
    for tool in connected(changes):
        new = any(c["tool"] == tool and c["status"] == "added" for c in changes)
        lines.append(f"{tool}: {'connected' if new else 'connected already'}")
    for change in changes:
        if change["status"] in WORKS and not change.get("reason") and not change.get("paste"):
            continue
        kind = {"hook": "recall hook", "error": "error"}.get(change["kind"], "MCP server")
        lines.append(f"{change['tool']} ({kind}): {change['status']}" + (f", {change['reason']}" if change.get("reason") else ""))
        if change.get("paste"):
            lines += [f"  Add this to {change['file']} yourself:", f"    {change['paste']}"]
    return lines


def titrate_memory() -> dict | None:
    """Notes Titrate already keeps here: its settings file, its [memory] table, the notes folder, how many notes, and
    whether its memory is on. None when there are none, or its settings cannot be read."""
    from .settings import load

    path = config.config_dir().parent / "titrate" / "titrate.toml"
    try:
        table = tomllib.loads(path.read_text(encoding="utf-8-sig")).get("memory", {})
        folder = load({"memory": table}).data_dir if table.get("data_dir") else (path.parent / "memory").resolve()
        count = _count(folder)
    except (OSError, ValueError, AttributeError):
        return None
    return {"file": path, "table": table, "folder": folder, "notes": count, "on": table.get("enabled") is True} if count else None


def notes_to_reuse() -> dict | None:
    """titrate_memory() when it is worth offering: not once this second brain has a folder or notes of its own."""
    own = config.load_settings(strict=True).get("memory", {})
    if (isinstance(own, dict) and own.get("data_dir")) or any(count for _, count, _ in memory_folders()):
        return None
    return titrate_memory()


def use_titrate_notes(found: dict) -> None:
    """Point our settings at the notes Titrate keeps, with its project and backup settings. Moves and copies no note."""
    settings = config.load_settings(strict=True)
    config.save_settings({**settings, "memory": {**found["table"], "data_dir": str(found["folder"]), "enabled": True}})


def turn_titrate_off(found: dict) -> None:
    text = config.set_flag(found["file"].read_bytes().decode("utf-8"), "memory", "enabled", False)
    write_atomic(found["file"], text, newline="")


def _count(folder: Path) -> int:
    return sum(1 for p in (folder / "notes").rglob("*.md") if not p.name.startswith("."))


def memory_folders() -> list[tuple[Path, int, bool]]:
    """Existing folders that hold memory notes: (folder, how many notes, forgotten ones too, inside our own folder)."""
    from .settings import default_data_dir, load
    from .trash import FOLDER

    try:
        folders = [load(config.load_settings()).data_dir]
    except Exception:   # unreadable memory settings must never stop an uninstall
        folders = []
    default = default_data_dir().resolve()
    folders += [default] if default not in folders else []
    own = config.config_dir().resolve()
    found = []
    for folder in folders:
        if folder.is_dir():
            try:
                count = _count(folder) + sum(1 for _ in (folder / FOLDER).rglob("*.md"))
            except OSError:
                count = 0
            found.append((folder, count, folder.is_relative_to(own)))
    return found


def _remove_tree(folder: Path) -> list[str]:
    """Delete a folder; the paths that could not be deleted."""
    failed: list[str] = []

    def record(_func, path, _exc) -> None:
        failed.append(path)

    shutil.rmtree(folder, **({"onexc": record} if sys.version_info >= (3, 12) else {"onerror": record}))
    return failed


def _delete_data(delete_notes: bool) -> list[str]:
    """Delete our own folder, except the notes unless delete_notes. Notes outside it are never deleted, and neither are
    backups or a folder of the user's that the settings name."""
    from .settings import load

    own = config.config_dir()
    try:
        cfg = load(config.load_settings(strict=True))
    except (config.SettingsError, ValueError) as exc:
        return [f"Did not delete your settings, because they say which folders hold your notes and cannot be read: {exc}",
                *(f"Kept your {notes_text(count)} in {display_path(folder)}" for folder, count, _ in memory_folders())]
    folders = memory_folders()
    notes = [f for f, _, inside in folders if inside]
    named = [cfg.backup_dir, *(d for p in cfg.projects.values() for d in (p.write_dir, *p.sources))]
    theirs = [d.resolve() for d in named if d and d.resolve().is_relative_to(own.resolve()) and d.exists()]

    def touches(folder: Path, others: list[Path]) -> bool:
        return any(folder.is_relative_to(o) or o.is_relative_to(folder) for o in others)

    def holds_notes(child: Path) -> bool:
        r = child.resolve()
        return touches(r, notes + theirs) or (child.is_dir() and _count(child) > 0)

    kept = [c for c in (sorted(own.iterdir()) if own.is_dir() else []) if holds_notes(c)]
    for child in list(own.iterdir()) if own.is_dir() else []:
        if child in kept:
            continue
        if child.is_dir() and not child.is_symlink():
            shutil.rmtree(child, ignore_errors=True)
        else:
            with contextlib.suppress(OSError):
                child.unlink()
    left = [c for c in (own.iterdir() if own.is_dir() else []) if c not in kept]
    report = [f"Could not delete {', '.join(display_path(c) for c in left)}" if left else "Deleted your settings"]
    for folder, count, inside in folders:
        what = f"your {notes_text(count)} in {display_path(folder)}"
        if not delete_notes:
            report.append(f"Kept {what}; delete that folder yourself if you no longer want them")
        elif not inside:
            report.append(f"Did not delete {what}: it is outside the second brain's own folder, so delete it yourself if you no longer"
                          " want them")
        elif touches(folder, theirs):
            report.append(f"Did not delete {what}: a folder your settings name is in the same place, so delete it yourself")
        else:
            failed = _remove_tree(folder)
            report.append(f"Could not delete {len(failed)} files or folders in {display_path(folder)}, such as "
                          f"{display_path(failed[0])}" if failed else f"Deleted {what}")
    report += [f"Kept {display_path(c)}: it holds notes, or copies of them" for c in kept if not touches(c.resolve(), notes)]
    with contextlib.suppress(OSError):
        own.rmdir()   # only once nothing is left in it
    return report


def _undo(change: dict) -> str:
    kind = change.get("kind")
    if kind == "hook":
        return remove_claude_hook(Path(change["file"]))
    if kind == "mcp":
        return remove_json_mcp(Path(change["file"]), change["keys"], change.get("entry"))
    if kind == "mcp-cli":
        remove = codex_mcp if change.get("tool") == "Codex" else claude_mcp
        result = remove("remove", Path(change["file"]))
        return result["status"] if result["status"] in DONE else result.get("reason") or "not removed"
    return f"this version cannot remove a {kind}"


def uninstall(delete_data: bool, delete_notes: bool = False) -> list[str]:
    """Undo every recorded change, keeping a record of any that could not be undone.

    delete_data deletes the settings too, but notes only with delete_notes, and never outside our own folder.
    """
    report, left = [], []
    for change in config.load_manifest()["changes"]:
        try:
            outcome = _undo(change)
        except Exception as exc:
            outcome = f"{type(exc).__name__}: {exc}"
        report.append(f"{change.get('tool')} ({'recall hook' if change.get('kind') == 'hook' else 'MCP server'}): {outcome}")
        if outcome not in DONE:
            left.append(change)
    if cache_dir().exists() and _remove_tree(cache_dir()) and cache_dir().exists():
        report.append(f"Some files in {display_path(cache_dir())} are still in use. Close your AI tools, then delete that folder")
    if left:
        config.save_manifest({"changes": left})
        report.append(f"Could not remove {len(left)} of {len(report)} connections; see the reason above, then run uninstall again")
    else:
        config.manifest_path().unlink(missing_ok=True)
        shutil.rmtree(config.backups_dir(), ignore_errors=True)
    if delete_data and left:
        report.append(f"Did not delete your settings yet, so a later uninstall can finish: {config.settings_path()}")
    elif delete_data:
        report += _delete_data(delete_notes)
    else:
        report += [f"Kept your {notes_text(count)} in {display_path(folder)}" for folder, count, _ in memory_folders()]
    return report
