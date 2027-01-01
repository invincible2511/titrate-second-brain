---
title: "Set up a local memory for Claude Code and AI tools"
description: "Install a free, local second brain for Claude Code, Codex, Cursor and other AI tools in about three minutes, save your first note and find it again."
---

# Get started

This takes about three minutes: install, connect your AI tools, save a note and find it again.

## 1. Install

=== "Windows"

    Paste this into PowerShell. It installs [uv](https://docs.astral.sh/uv/) if you do not have it, then the second brain, then starts the guided setup.

    ```powershell
    powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/invincible2511/titrate-second-brain/main/install.ps1 | iex"
    ```

=== "macOS, Linux, WSL"

    Paste this into a terminal. It installs [uv](https://docs.astral.sh/uv/) if you do not have it, then the second brain, then starts the guided setup.

    ```bash
    curl -LsSf https://raw.githubusercontent.com/invincible2511/titrate-second-brain/main/install.sh | sh
    ```

=== "uv"

    ```bash
    uv tool install titrate-second-brain
    second-brain setup
    ```

=== "pipx or pip"

    Needs Python 3.11 or newer.

    ```bash
    pipx install titrate-second-brain    # or pip, inside a virtual environment or on Windows
    second-brain setup
    ```

    On macOS and newer Linux systems, `pip` on its own stops with `externally-managed-environment`. Use [pipx](https://pipx.pypa.io/), uv or the one-line installer.

Both scripts are short; read them first if you like: [install.ps1](https://github.com/invincible2511/titrate-second-brain/blob/main/install.ps1), [install.sh](https://github.com/invincible2511/titrate-second-brain/blob/main/install.sh).

## 2. Connect your AI tools

The guided setup finds Claude Code, Claude Desktop, Codex, Cursor, VS Code, Windsurf, Gemini CLI and OpenCode, and leaves tools you do not have alone. It shows what it will change and asks before it goes ahead. With Claude Code you can also choose **Recommended**, or **Let me choose** to pick each part:

```text
How should it connect? Space ticks, Enter goes on.
  ● Point Claude Code to a note when one fits your request (0 tokens until one does)
  ● Let your AI tools save and search notes (MCP server, about 650 tokens per session)
```

At the end it names the AI tools to restart, so that they see the new connection, and something to try first.

!!! tip
    Use only Claude Code? The [plugin](guides/connect-your-tools.md#as-a-claude-code-plugin) connects it in one line.

## 3. Save a note

Ask your AI tool in plain words:

> Remember that we pin Kafka clients to 3.7, because 3.8 drops idle connections behind our proxy.

Or save one yourself in a terminal:

```bash
second-brain add "Pin Kafka clients to 3.7: 3.8 drops idle connections behind our proxy"
```

## 4. Find it again

Start a new session and ask something related, such as "can we upgrade the Kafka clients now?". In Claude Code, a short pointer to the note appears by itself when it clearly fits. Any other tool can search your notes when you ask it to.

## 5. See your notes

```bash
second-brain open
```

This opens the [notes window](guides/notes-window.md), where you read, search, add and change notes. `second-brain` on its own shows how things stand and a short menu.

## 6. Check the result

```bash
second-brain doctor
```

It shows where your notes are, which AI tools are connected and what they cost in tokens.

## Next steps

- [The notes window](guides/notes-window.md)
- [Save and find notes](guides/save-and-find.md): links, corrections, and forgetting a note
- [Notes you already have](guides/existing-notes.md), such as an Obsidian vault
- [Projects and teams](guides/projects-and-teams.md)
- [Troubleshooting](guides/troubleshooting.md), if something does not work
