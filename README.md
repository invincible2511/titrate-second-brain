<img src="docs/assets/logo.svg" width="88" height="88" alt="">

# Titrate Second Brain

**A local second brain for Claude Code, Codex and other AI agents.** Your notes stay on your computer as plain Markdown files, and your AI tools can search, read and add to them through MCP. No cloud, no account, no telemetry.

> **Status: in development, not released yet.** The features below are built and tested here. Until the first release, use the memory in [Titrate](https://github.com/invincible2511/titrate); notes saved there open here too.

## Features

- **Memory across sessions**: save a decision, a root cause or a preference once, and find it again in a later session or another AI tool.
- **Works with your tools**: guided setup connects Claude Code, Claude Desktop, Codex, Cursor, VS Code, Windsurf, Gemini CLI and OpenCode, whichever of them you have.
- **Pointers in Claude Code**: when a note clearly fits a request, Claude gets a short pointer to it. When none does, it costs nothing.
- **Small**: the five memory tools cost about 670 tokens a session.
- **Quick capture**: `second-brain add "Deploy on Tuesdays"`, or pipe Markdown into it.
- **Links**: write `[[another note]]`, and opening a note lists what it links to and what links to it.
- **No second copies**: when a note already says the same, you are told which one.
- **Forget, with a way back**: `second-brain forget` moves a note to a trash folder, and `--undo` puts it back. AI tools can add notes but never change or delete one.
- **Your own folders**: name a Markdown folder, such as an Obsidian vault, in the settings, and it is searched where it is.
- **Projects and teams**: notes belong to a project or to all of them, and a project can share notes in its repository.
- **Markdown files you own**: read or edit them with any editor. The search index can always be rebuilt from them.
- **Safe setup**: changes only the tools you have, backs up every settings file it edits, and `second-brain uninstall` removes what it added and keeps your notes.

## Follow along

Watch this repository's releases to hear when the first version is out. The [website](https://invincible2511.github.io/titrate-second-brain/) shows how it works. Ideas are welcome in [issues](https://github.com/invincible2511/titrate-second-brain/issues).

## Licence

[MIT](LICENSE)
