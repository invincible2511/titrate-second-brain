---
title: "Fix problems with AI memory in Claude Code and MCP tools"
description: "Fix common problems: command not found, no pointers in Claude Code, missing memory tools, notes that are not found and a memory that is busy."
---

# Troubleshooting

Start with this. It shows where your notes are, what is connected and what is wrong with your settings:

```bash
second-brain doctor
```

## The second-brain command is not found

The folder where uv puts commands is not on your `PATH` yet. Run this, then open a new terminal:

```bash
uv tool update-shell
```

## No pointers appear in Claude Code

1. **Open a new session.** A running session does not see a new hook.
2. **Check the connection.** `second-brain doctor` should list "Claude Code hook" or "Claude Code plugin" under "Connected". If not, run `second-brain setup`.
3. **Check the words.** At least two words of your request must appear in the note's title, description or tags, as they are written. Add the words you would use to the note's description.
4. **Check the project.** A note saved in one project is not shown in another.

Each note is pointed to once per session.

## The memory tools are missing in my AI tool

1. **Restart the tool.** Most read their MCP settings only when they start. Claude Desktop has to be quit completely, not just closed.
2. **Use the full path.** Some tools start without your `PATH`. Replace `second-brain` in the entry with the path from `which second-brain` (macOS, Linux) or `where second-brain` (Windows).
3. **Look for an entry to paste.** A settings file with comments in it is not rewritten. [Connect your AI tools](connect-your-tools.md#by-hand) has the entry for each tool.
4. **Check that it is on.** `second-brain on` turns it on again after `second-brain off`.

## A note is not found

- `second-brain where` shows which project a folder belongs to.
- `second-brain check` looks at the notes, the index and the free disk space.
- `second-brain rebuild` makes the search index again. Your notes are not changed.
- `second-brain forget --list` shows notes that were forgotten.

## Everything comes twice

Two connections do the same thing. `second-brain doctor` says which:

- The plugin and the automatic setup both connect Claude Code. `second-brain uninstall --keep-data` leaves only the plugin.
- The memory in Titrate is on too. `titrate memory off` turns it off, and the notes stay.

## Memory is busy

Another program has held the notes for more than three seconds: a `second-brain mcp --http` server, or a `rebuild` or `backup` that is still running. Searching still works. To save, wait for it to finish, or connect your tool to that server.

## Ask for help

[Open an issue](https://github.com/invincible2511/titrate-second-brain/issues) with the output of `second-brain doctor`. It holds folder paths and project names, so read it before you post it.
