"""What people install without the Python package: the Claude Code plugin, the npm launcher and the install scripts."""

import json
import re
import tomllib
from pathlib import Path

from second_brain.connect import HOOK_ARGS, INSTALL_COMMAND, NAME

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "plugins" / "second-brain"
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def release(text: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.match(r"\d+(\.\d+)*", text).group(0).split("."))


def commands() -> list[dict]:
    hooks = [h for g in load(PLUGIN / "hooks" / "hooks.json")["hooks"]["UserPromptSubmit"] for h in g["hooks"]]
    return [*hooks, load(PLUGIN / ".mcp.json")["mcpServers"][NAME]]


def test_marketplace_lists_the_plugin_under_its_own_name():
    market = load(ROOT / ".claude-plugin" / "marketplace.json")
    [entry] = market["plugins"]
    # doctor and connect know the plugin by the name before the @
    assert market["name"] == "titrate-second-brain" and entry["name"] == load(PLUGIN / ".claude-plugin" / "plugin.json")["name"] == NAME
    assert entry["source"] == "./plugins/second-brain"


def test_the_plugin_runs_one_published_release():
    version = load(PLUGIN / ".claude-plugin" / "plugin.json")["version"]
    hook, server = commands()
    start = ["--from", f"titrate-second-brain=={version}", NAME]
    assert hook["command"] == server["command"] == "uvx"
    assert hook["args"] == [*start, *HOOK_ARGS] and server["args"] == [*start, "mcp"]
    # The marketplace is read from main, so the plugin stays at the last release on PyPI until the release workflow
    # moves it. Before the first release there is none, and it names that first one.
    assert re.fullmatch(r"\d+\.\d+\.\d+", version)
    first = release(VERSION) == (0, 1, 0)
    assert release(version) < release(VERSION) if "dev" in VERSION and not first else release(version) <= release(VERSION)


def test_the_npm_launcher_ships_only_its_script():
    package = load(ROOT / "npm" / "package.json")
    assert package["name"] == "titrate-second-brain" and package["bin"] == {NAME: "bin/second-brain.js"}
    assert package["files"] == ["bin"] and not package.get("dependencies")
    assert (ROOT / "npm" / "bin" / "second-brain.js").read_text(encoding="utf-8").startswith("#!/usr/bin/env node")


def test_the_install_scripts_install_this_package():
    for name in ("install.sh", "install.ps1"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert "uv tool install --quiet --upgrade" in text and INSTALL_COMMAND.split()[-1] in text
        assert f"invincible2511/titrate-second-brain/main/{name}" in text
        assert not re.search(r"titrate-ai|Titrate(?! Second Brain)", text)
