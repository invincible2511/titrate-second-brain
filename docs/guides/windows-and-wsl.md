---
title: "Share AI memory between Windows and WSL"
description: "Use one second brain from AI tools on Windows and in WSL: run one local server, point both sides at it, and know who else can reach it."
---

# Share your notes between Windows and WSL

Windows and WSL are two systems on one machine, and the store's lock does not cross between them, so do not open one store from both sides. Instead, run one long-lived server on one side and point the AI tools on both sides at it over HTTP.

The HTTP server has no authentication. It only listens on this machine, but anything that can run on this machine can read and write all your notes through it: other people's accounts on the same computer, and, with WSL forwarding the port, anything running inside WSL. Do not run it on a shared machine.

1. On the side that keeps the notes, start the server:

    ```bash
    second-brain mcp --http
    ```

    ```text
    second-brain: MCP server at http://127.0.0.1:8768/mcp
    ```

    It listens on port 8768. Choose another with `second-brain mcp --http 9000`. It only listens on this machine (`127.0.0.1`, `::1` or `localhost`, which it takes as `127.0.0.1`) and refuses any other address. Keep it running in a terminal, or start it at login; Ctrl+C stops it and closes the store cleanly.

2. Keep the store on that side's own disk: in WSL, the default folder inside your WSL home, not under `/mnt/c`; on Windows, a Windows drive, not a `\\wsl$` path. The other side never opens the store; it only talks to the server.

3. On both sides, point the AI tools at the server instead of starting their own `second-brain mcp`. For Claude Code, replace the entry that setup added:

    ```bash
    claude mcp remove second-brain --scope user
    claude mcp add --transport http second-brain http://127.0.0.1:8768/mcp
    ```

    For other tools, use an entry with the URL in place of `command` and `args`. Most accept this shape; some name the type `streamable-http`, and some need only `url`:

    ```json
    { "mcpServers": { "second-brain": { "type": "http", "url": "http://127.0.0.1:8768/mcp" } } }
    ```

Which side runs the server matters for how the other side reaches `127.0.0.1`:

- Server in WSL: Windows reaches it at `127.0.0.1` with WSL's default settings.
- Server on Windows: WSL reaches it at `127.0.0.1` only with WSL's mirrored networking (`networkingMode=mirrored` under `[wsl2]` in `%USERPROFILE%\.wslconfig`).

The server keeps the store's writer lock while it runs, so stop it before running `second-brain rebuild` on that side.

