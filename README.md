<img src="docs/assets/logo.svg" width="88" height="88" alt="">

# Titrate Second Brain

<!-- mcp-name: io.github.invincible2511/titrate-second-brain -->

**A local second brain for Claude Code, Codex and other AI agents.** Your notes stay on your computer as plain Markdown files, and your AI tools can search, read and add to them through MCP. No cloud, no account, no telemetry.

```bash
uv tool install titrate-second-brain    # or: pipx install titrate-second-brain
second-brain setup
```

No uv or Python yet? [Get started](https://invincible2511.github.io/titrate-second-brain/get-started/) has a one-line installer for Windows, macOS, Linux and WSL. For Claude Code alone, there is a plugin:

```text
/plugin install second-brain --marketplace invincible2511/titrate-second-brain
```

![The notes window: projects on the left, the list of notes, and an open note](https://raw.githubusercontent.com/invincible2511/titrate-second-brain/main/docs/assets/notes-window.png)

## Features

- **Memory across sessions**: save a decision, a root cause or a preference once, and find it again in a later session or another AI tool.
- **Works with your tools**: guided setup connects Claude Code, Claude Desktop, Codex, Cursor, VS Code, Windsurf, Gemini CLI and OpenCode, whichever of them you have.
- **See and edit your notes**: `second-brain open` shows them in a window: search, add, change, forget. Earlier versions are kept.
- **Search by meaning, if you want it**: a small language model on your computer finds notes that share no words with the question. An extra download, off by default.
- **Pointers in Claude Code**: when a note clearly fits a request, Claude gets a short pointer to it. When none does, it costs nothing.
- **Small**: the five memory tools cost about 650 tokens a session.
- **Quick capture**: `second-brain add "Deploy on Tuesdays"`, or `--file notes.md`.
- **Links**: write `[[another note]]`, and opening a note lists what it links to and what links to it.
- **No second copies**: when a note already says the same, you are told which one.
- **Forget, with a way back**: `second-brain forget` moves a note to a trash folder, and `--undo` puts it back. AI tools can add notes but never change or delete one.
- **Your own folders**: name a Markdown folder, such as an Obsidian vault, in the settings, and it is searched where it is.
- **Projects and teams**: notes belong to a project or to all of them, and a project can share notes in its repository.
- **Markdown files you own**: read or edit them with any editor. The search index can always be rebuilt from them.
- **Safe setup**: changes only the tools you have, backs up every settings file it edits, and `second-brain uninstall` removes what it added and keeps your notes.

## Try it on Glama

[![Titrate Second Brain on Glama](https://glama.ai/mcp/servers/invincible2511/titrate-second-brain/badges/score.svg)](https://glama.ai/mcp/servers/invincible2511/titrate-second-brain)

Glama lists this server with its tools and a quality score, and can run it for a first look before you install it. A server tried there runs on Glama's computers, not on yours, so use sample notes only.

## Learn more

- [The notes window](https://invincible2511.github.io/titrate-second-brain/guides/notes-window/)
- [Save and find notes](https://invincible2511.github.io/titrate-second-brain/guides/save-and-find/), also [by meaning](https://invincible2511.github.io/titrate-second-brain/guides/search-by-meaning/)
- [How it works](https://invincible2511.github.io/titrate-second-brain/concepts/how-it-works/), [how accurate it is](https://invincible2511.github.io/titrate-second-brain/concepts/accuracy/) and [what it protects](https://invincible2511.github.io/titrate-second-brain/concepts/security/)
- [How it compares](https://invincible2511.github.io/titrate-second-brain/comparison/), also when you do not need it

It is complete on its own. [Titrate](https://github.com/invincible2511/titrate) is a larger toolkit from the same maker, and both can use the same notes.

Questions and ideas are welcome in [issues](https://github.com/invincible2511/titrate-second-brain/issues).

## Licence

[MIT](LICENSE)
