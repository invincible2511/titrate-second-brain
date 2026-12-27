---
title: "Set up a local memory for Claude Code"
description: "Turn on local memory for Claude Code, Codex, Cursor, VS Code and other MCP tools in three commands, save your first note and find it again."
---

# Use it today

The second brain does not have its own package yet. Everything on this page works now, inside [Titrate](https://invincible2511.github.io/titrate/), which is free and also brings tested AI skills. When the separate package is out, notes you save today will keep working.

## 1. Install Titrate

```bash
uv tool install "titrate-ai[mcp]"    # or: pip install "titrate-ai[mcp]"
```

No Python or uv yet? Titrate has a [one-line installer](https://invincible2511.github.io/titrate/get-started/) for Windows, macOS and Linux.

## 2. Turn memory on

```bash
titrate memory on
```

This creates an empty folder for your notes and tells you where it is. Memory is off until you do this.

## 3. Connect your AI tools

```bash
titrate install
```

This connects the tools it finds: Claude Code, Claude Desktop, Codex, Cursor, VS Code, OpenCode, Windsurf and Gemini CLI. Start a new session in your tool afterwards.

## 4. Save a note

Ask your AI tool in plain words:

> Remember that we pin Kafka clients to 3.7, because 3.8 drops idle connections behind our proxy.

## 5. Find it again

Start a new session and ask something related. In Claude Code, a short pointer to the note appears by itself when it clearly matches. In any tool, you can ask it to search your notes.

From a terminal:

```bash
titrate memory read search --q "kafka clients"
```

## Good to know

- `titrate memory backup` copies every note to a backup folder you choose, and `titrate memory drill` proves the copy can be restored.
- `titrate memory review` lists notes that may need attention. It only reads.
- `titrate memory off` turns memory off. Your notes stay where they are.

The [full memory guide](https://invincible2511.github.io/titrate/how-to/use-memory/) covers projects, team notes, settings and using it from both Windows and WSL.
