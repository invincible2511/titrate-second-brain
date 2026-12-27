"""End-to-end scenarios for a built wheel, in a throwaway home folder: from install to an uninstall that leaves no trace.

    python tools/e2e.py <wheel> <workdir> [--titrate 0.8.0]

Run by CI for every built wheel. Nothing outside <workdir> is read or changed: HOME, USERPROFILE, APPDATA, LOCALAPPDATA
and the XDG folders point inside it, CLAUDE_CONFIG_DIR and CODEX_HOME are removed, and PATH holds only the new environment
and the system folder, so the real `claude` and `codex` commands cannot be reached. With --titrate that release is
installed next to it, to prove that each opens the notes the other wrote.
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

WIN = os.name == "nt"
wheel, work = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
titrate_version = sys.argv[sys.argv.index("--titrate") + 1] if "--titrate" in sys.argv else None
if work.exists():
    sys.exit(f"{work} exists already; name a new folder")
home = work / "home"
failures = []


def check(ok, what):
    print(("PASS " if ok else "FAIL ") + what)
    if not ok:
        failures.append(what)


uv = shutil.which("uv")


def environment(name, *packages):
    venv = work / name
    subprocess.run([uv, "venv", "--quiet", "--python", "3.12", str(venv)], check=True)
    subprocess.run([uv, "pip", "install", "--quiet", *packages], check=True, env={**os.environ, "VIRTUAL_ENV": str(venv)})
    return venv / ("Scripts" if WIN else "bin")


bindir = environment("venv", str(wheel))
suffix = ".exe" if WIN else ""
exe, py = bindir / f"second-brain{suffix}", bindir / f"python{suffix}"

env = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_CONFIG_DIR", "CODEX_HOME", "VIRTUAL_ENV", "PYTHONPATH")}
roaming, local = home / "AppData" / "Roaming", home / "AppData" / "Local"
system = os.environ.get("SystemRoot", r"C:\Windows") + r"\System32" if WIN else "/usr/bin:/bin"
env.update({"HOME": str(home), "USERPROFILE": str(home), "APPDATA": str(roaming), "LOCALAPPDATA": str(local),
            "XDG_CONFIG_HOME": str(home / ".config"), "XDG_CACHE_HOME": str(home / ".cache"),
            "PATH": str(bindir) + os.pathsep + system, "PYTHONUTF8": "1", "NO_COLOR": "1"})


def run(*args, stdin=None, command=exe):
    done = subprocess.run([str(command), *args], env=env, cwd=work, capture_output=True, text=True, input=stdin or "",
                          encoding="utf-8", timeout=180)
    return done.returncode, done.stdout + done.stderr


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def snapshot():
    return {str(p.relative_to(home)): hashlib.sha256(p.read_bytes()).hexdigest() for p in home.rglob("*") if p.is_file()}


SESSION = r'''
import asyncio, json, sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
async def main():
    params = StdioServerParameters(command=sys.argv[1], args=["mcp"], env=json.loads(sys.argv[2]))
    async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
        await s.initialize()
        out = [sorted(t.name for t in (await s.list_tools()).tools)]
        for name, args in json.loads(sys.argv[3]):
            out.append((await s.call_tool(name, args)).content[0].text)
        print(json.dumps(out))
asyncio.run(main())
'''


def session(*calls, command=exe):
    """One AI session: a new MCP server, these tool calls, the end of the server."""
    done = subprocess.run([str(py), "-c", SESSION, str(command), json.dumps(env), json.dumps(calls)], env=env,
                          capture_output=True, text=True, encoding="utf-8", timeout=180)
    try:
        return json.loads(done.stdout.strip().splitlines()[-1])
    except (IndexError, json.JSONDecodeError):
        print(done.stdout[-500:], done.stderr[-1500:])
        return [[]] + [""] * len(calls)


# Settings the user already had, which must stay.
claude = home / ".claude"
claude.mkdir(parents=True)
user_hook = {"matcher": "", "hooks": [{"type": "command", "command": "echo mine"}]}
(claude / "settings.json").write_text(json.dumps({"theme": "dark", "hooks": {"UserPromptSubmit": [user_hook]}}), encoding="utf-8")
(home / ".cursor").mkdir()
(home / ".cursor" / "mcp.json").write_text(json.dumps({"mcpServers": {"other": {"command": "other"}}}), encoding="utf-8")
original = snapshot()

code, out = run("--version")
check(code == 0 and wheel.name.split("-")[1] in out, f"--version reports {wheel.name.split('-')[1]}")
code, out = run("doctor")
check(code == 0 and "no notes yet" in out and "Claude Code" in out and "Cursor" in out, "doctor works before setup")
code, out = run("connect", "--dry-run")
check(code == 0 and snapshot() == original, "looking changes nothing")

code, out = run("connect", "--yes")
check(code == 0, "connect succeeds")
settings = load(claude / "settings.json")
groups = settings["hooks"]["UserPromptSubmit"]
check(settings["theme"] == "dark" and user_hook in groups and len(groups) == 2, "connect adds the hook and keeps the user's own settings")
servers = load(home / ".cursor" / "mcp.json")["mcpServers"]
check(set(servers) == {"other", "second-brain"}, "connect adds the Cursor entry and keeps the user's")

tools, wrote = session(["memory_write", {"title": "Pin Kafka clients to 3.7", "global_note": True, "type": "decision",
                                         "body": "Billing breaks on newer Kafka clients."}])
check(tools == ["memory_get", "memory_recent", "memory_search", "memory_status", "memory_write"], "the MCP server offers its five tools")
check('"id"' in wrote, "a note is saved")
_, found = session(["memory_search", {"query": "kafka clients"}])
check("Pin Kafka clients to 3.7" in found, "a new session finds it")
hook = groups[1]["hooks"][0]
prompt = json.dumps({"session_id": "s1", "cwd": str(work), "prompt": "which kafka clients version should billing use"})
code, out = run(*hook["args"], stdin=prompt, command=hook["command"])
check(code == 0 and "Pin Kafka clients to 3.7" in out, "the hook, as written into the settings, points to it")
code, out = run(*hook["args"], stdin=prompt, command=hook["command"])
check(code == 0 and not out, "once per session")
base = roaming if WIN else home / "Library" / "Application Support" if sys.platform == "darwin" else home / ".config"
data = base / "second-brain"
notes = list((data / "memory" / "notes").rglob("*.md"))
check(len(notes) == 1 and "Billing breaks" in notes[0].read_text(encoding="utf-8"), "the note is a Markdown file")

code, out = run("add", "--global", "Pin Kafka clients to 3.7. Billing breaks on newer Kafka clients.")
check(code == 1 and "already says the same" in out, "a near copy is not saved")
code, out = run("add", "--title", "Quokka release", stdin="Freeze first, see [[Pin Kafka clients to 3.7]].\n")
check(code == 0 and "Quokka release" in session(["memory_search", {"query": "quokka"}])[1], "a piped note is saved and found")
code, out = run("forget", "quokka release")
check(code == 0 and "Quokka release" not in session(["memory_search", {"query": "quokka"}])[1], "a forgotten note is not found")
code, out = run("forget", "--undo")
kafka = json.loads(found)["results"][0]["id"]
check(code == 0 and "Quokka release" in session(["memory_get", {"id": kafka}])[1], "put back, it is listed where it links to")

if titrate_version:
    titrate = environment("titrate", f"titrate-ai[mcp]=={titrate_version}") / f"titrate{suffix}"
    (base / "titrate").mkdir(parents=True)
    (base / "titrate" / "titrate.toml").write_text(f"[memory]\nenabled = true\ndata_dir = '{data / 'memory'}'\n", encoding="utf-8")
    _, found, _ = session(["memory_search", {"query": "kafka clients"}],
                          ["memory_write", {"title": "Wombat burrow", "body": "Dug by Titrate.", "global_note": True}], command=titrate)
    check("Pin Kafka clients to 3.7" in found, f"Titrate {titrate_version} finds the note written here")
    _, found = session(["memory_search", {"query": "wombat burrow"}])
    check("Wombat burrow" in found, f"a note written by Titrate {titrate_version} is found here")
    code, out = run("doctor")
    check("titrate memory off" in out, "doctor says that both are on")
    code, out = run("uninstall", "--delete-data", "--yes", command=titrate)
    left = [g for g in load(claude / "settings.json")["hooks"]["UserPromptSubmit"] if g != user_hook]
    check(code == 0 and len(left) == 1 and "second-brain" in load(home / ".cursor" / "mcp.json")["mcpServers"],
          "uninstalling Titrate leaves the second brain connected")
    shutil.rmtree(base / "titrate", ignore_errors=True)

# The first run most people see: `uvx titrate-second-brain`, or npx, with nothing installed yet.
uvbin, fresh = work / "uvbin", work / "fresh"
uvbin.mkdir()
(fresh / ".cursor").mkdir(parents=True)
for name in ("uv", "uvx"):
    shutil.copy2(shutil.which(name), uvbin)
cache = subprocess.run([uv, "cache", "dir"], capture_output=True, text=True, check=True).stdout.strip()
first = {**env, "HOME": str(fresh), "USERPROFILE": str(fresh), "APPDATA": str(fresh / "roaming"), "LOCALAPPDATA": str(fresh / "local"),
         "XDG_CONFIG_HOME": str(fresh / ".config"), "XDG_CACHE_HOME": str(fresh / ".cache"), "PATH": str(uvbin) + os.pathsep + system,
         "UV_CACHE_DIR": cache, "UV_TOOL_DIR": str(work / "tools"), "UV_TOOL_BIN_DIR": str(work / "toolbin"),
         "UV_PYTHON": str(py), "UV_FIND_LINKS": str(wheel.parent), "UV_PRERELEASE": "allow"}
YES = """
from second_brain import wizard
class Yes:
    def confirm(self, message, default=True): return True
    def checkbox(self, message, choices): return [value for _, value, _ in choices]
raise SystemExit(wizard.run(ask=Yes()))
"""
done = subprocess.run([str(uvbin / f"uvx{suffix}"), "--from", str(wheel), "python", "-c", YES], env=first, cwd=work,
                      capture_output=True, text=True, encoding="utf-8", timeout=300)
cursor = fresh / ".cursor" / "mcp.json"
command = load(cursor)["mcpServers"]["second-brain"]["command"] if cursor.exists() else ""
check(done.returncode == 0 and Path(command).parent == work / "toolbin" and Path(command).exists(),
      "a first run through uvx installs the command and connects it" + ("" if done.returncode == 0 else f"\n{done.stdout}{done.stderr}"))

count = len(list((data / "memory" / "notes").rglob("*.md")))
code, out = run("uninstall", "--keep-data")
check(code == 0 and f"Kept your {count} note" in out, "uninstall says the notes stay")
check(load(claude / "settings.json") == {"theme": "dark", "hooks": {"UserPromptSubmit": [user_hook]}}
      and load(home / ".cursor" / "mcp.json") == {"mcpServers": {"other": {"command": "other"}}},
      "uninstall removes every connection and nothing else")
check(len(list((data / "memory" / "notes").rglob("*.md"))) == count, "the notes are still there")
code, out = run("connect", "--yes")
_, found = session(["memory_search", {"query": "kafka clients"}])
check(code == 0 and "Pin Kafka clients to 3.7" in found, "connecting again finds them")
code, out = run("uninstall", "--delete-data", "--delete-notes", "--yes")
check(code == 0 and not data.exists(), "with --delete-notes everything goes")
# the tools' own files were rewritten with the same content, so names are compared, not bytes
check(set(snapshot()) == set(original), f"no file is left behind {sorted(set(snapshot()) - set(original))}")

print(f"\n{len(failures)} failed" if failures else "\nall scenarios passed")
sys.exit(1 if failures else 0)
