<img src="docs/assets/logo.svg" width="88" height="88" alt="">

# Titrate Second Brain

**A local second brain for Claude Code, Codex and other AI agents.** Your notes stay on your computer as plain Markdown files, and your AI tools can search, read and add to them through MCP. No cloud, no account, no telemetry.

> **Status: in development, not ready to install.** The memory engine has moved here from [Titrate](https://github.com/invincible2511/titrate); setup works, and the guides come next. Until the first release, use the same features inside Titrate, as below.

## What works today, in Titrate

- **Memory across sessions**: save a decision, a root cause or a preference once, and find it again in a later session or another AI tool.
- **Markdown files you own**: read, edit or back them up with any editor. The search index can always be rebuilt from them.
- **Fast local search** with SQLite full-text search. No model and no network call.
- **An MCP memory server** for any MCP client.
- **Notes sorted by project**, plus global ones, and optional shared notes for a team.

To use it now:

```bash
uv tool install "titrate-ai[mcp]"    # or: pip install "titrate-ai[mcp]"
titrate memory on
titrate install
```

See the [website](https://invincible2511.github.io/titrate-second-brain/) for how to use it and how it works.

## Planned here

- A package of its own, for people who want only the second brain
- Quick capture from the command line
- A check for duplicates when a note is saved
- Links between notes

Notes saved with Titrate today will keep working.

## Follow along

Watch this repository's releases to hear when the first version is out. Ideas are welcome in [issues](https://github.com/invincible2511/titrate-second-brain/issues).

## Licence

[MIT](LICENSE)
