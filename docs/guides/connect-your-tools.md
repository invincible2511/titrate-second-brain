---
title: "Connect a second brain to Claude Code, Codex and Cursor"
description: "Give Claude Code, Codex, Cursor, VS Code, OpenCode, Windsurf, Gemini CLI or any MCP client a local memory: automatic setup, plugin or by hand."
---

# Connect your AI tools

There are two ways to connect, and in Claude Code you can use both:

| | What it does | Cost |
|---|---|---|
| **Pointers** in Claude Code | Point Claude to a note when one clearly fits your request | 0 tokens until one fits, then about 65 |
| **MCP tools** in any tool | Let the AI search, read and save notes | about 650 tokens a session |

## Automatic setup

```bash
second-brain setup
```

It asks what to connect, shows what it will change, and asks before it goes ahead. In a script, use `connect`, which takes the answers as options:

```bash
second-brain connect --dry-run    # show what would change
second-brain connect --yes        # connect without asking
second-brain connect --no-hook    # only the MCP tools
```

Only tools you have are touched, and every settings file is backed up first. A file with comments in it is never rewritten; you get the entry to paste instead.

## As a Claude Code plugin

Run this inside Claude Code:

```text
/plugin install second-brain --marketplace invincible2511/titrate-second-brain
```

The plugin brings the pointers and the MCP tools. It needs [uv](https://docs.astral.sh/uv/), and downloads the second brain once, when the next session starts. Use the plugin or the automatic setup for Claude Code, not both: setup leaves Claude Code alone when it finds the plugin, and `second-brain doctor` says so if both are connected.

## By hand

Replace `second-brain` with the full path from `which second-brain` (macOS, Linux) or `where second-brain` (Windows) if the tool cannot find the command.

=== "Claude Code"

    ```bash
    claude mcp add --transport stdio --scope user second-brain -- second-brain mcp
    ```

=== "Claude Desktop"

    File: `claude_desktop_config.json` in Claude's settings folder (`%APPDATA%\Claude` on Windows, `~/Library/Application Support/Claude` on macOS)

    ```json
    { "mcpServers": { "second-brain": { "command": "second-brain", "args": ["mcp"] } } }
    ```

=== "Codex"

    ```bash
    codex mcp add second-brain -- second-brain mcp
    ```

=== "Cursor"

    File: `~/.cursor/mcp.json`

    ```json
    { "mcpServers": { "second-brain": { "command": "second-brain", "args": ["mcp"] } } }
    ```

=== "VS Code (GitHub Copilot)"

    File: `~/.copilot/mcp-config.json`

    ```json
    { "mcpServers": { "second-brain": { "type": "stdio", "command": "second-brain", "args": ["mcp"], "tools": ["*"] } } }
    ```

=== "OpenCode"

    File: `~/.config/opencode/opencode.json`

    ```json
    { "mcp": { "servers": { "second-brain": { "type": "local", "command": ["second-brain", "mcp"] } } } }
    ```

=== "Windsurf"

    File: `~/.codeium/windsurf/mcp_config.json`

    ```json
    { "mcpServers": { "second-brain": { "command": "second-brain", "args": ["mcp"] } } }
    ```

=== "Gemini CLI"

    File: `~/.gemini/settings.json`

    ```json
    { "mcpServers": { "second-brain": { "command": "second-brain", "args": ["mcp"] } } }
    ```

=== "Any other MCP client"

    Run `second-brain mcp` as a stdio server. Most clients take a `command` of `second-brain` and `args` of `["mcp"]`. A client that only speaks HTTP can use [one shared server](windows-and-wsl.md).

The pointers in Claude Code come from a hook in `~/.claude/settings.json`:

```json
{
  "hooks": {
    "UserPromptSubmit": [
      { "hooks": [ { "type": "command", "command": "/full/path/to/second-brain", "args": ["hook", "claude-code"], "timeout": 10 } ] }
    ]
  }
}
```

## Check it

```bash
second-brain doctor
```

"Connected" lists every place where it finds the second brain. Restart the AI tool if its memory tools do not show up.
