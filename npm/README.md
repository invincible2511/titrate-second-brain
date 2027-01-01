# titrate-second-brain

**A local second brain for Claude Code, Codex and other AI agents.** Your notes stay on your computer as plain Markdown files, and your AI tools can search, read and add to them through MCP. No cloud, no account, no telemetry.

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

## Use

You need Node.js 18 or later and [uv](https://docs.astral.sh/uv/).

```bash
npx titrate-second-brain                          # guided setup
npx titrate-second-brain add "Deploy on Tuesdays" # save a note
npx titrate-second-brain doctor                   # what is connected and what it costs
```

This package is a small launcher. It runs the [titrate-second-brain](https://pypi.org/project/titrate-second-brain/) Python package of the same version through uv, and is published from GitHub with provenance. To install the `second-brain` command itself, use `uv tool install titrate-second-brain`.

## Links

- Guide: [invincible2511.github.io/titrate-second-brain](https://invincible2511.github.io/titrate-second-brain/)
- Source and issues: [github.com/invincible2511/titrate-second-brain](https://github.com/invincible2511/titrate-second-brain)
- Licence: MIT
