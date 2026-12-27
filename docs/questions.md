---
title: "Questions about a local second brain for AI"
description: "Answers about the local second brain for AI tools: privacy, price, supported tools, token costs, importing notes, backups and how to stop using it."
---

# Questions

## Can I install it on its own?

Not yet. Today it is part of [Titrate](https://invincible2511.github.io/titrate/). A separate package is planned for people who want only the memory. To hear when it is out, watch the releases of the [GitHub repository](https://github.com/invincible2511/titrate-second-brain).

## Is it free?

Yes. It is open source under the MIT licence, with no paid version and no account.

## Do my notes leave my computer?

The second brain itself sends nothing anywhere. When your AI tool opens a note, the note's text becomes part of your conversation, so it goes to that tool's AI provider like anything else you type there.

## Which AI tools can use it?

Claude Code, Claude Desktop, Codex, Cursor, VS Code with GitHub Copilot, OpenCode, Windsurf, Gemini CLI and any other tool that supports MCP. Pointers that appear by themselves work in Claude Code only; the others search when they need to.

## Can I edit notes by hand?

Yes. They are Markdown files, so any editor works. The index picks up your changes.

## Will it fill up my AI tool's context?

The memory tools take about 670 tokens per session. A pointer adds about 43, only when a note clearly fits. Notes are never loaded all at once.

## Can I bring my existing notes?

Yes, if they are Markdown files. Tell it which folder they are in and they are searched where they are: nothing is copied or changed. See [notes you already have](https://invincible2511.github.io/titrate/how-to/use-memory/#bring-notes-you-already-have).

## How do I stop using it?

Run `titrate memory off`. Your notes stay in their folder, and uninstalling Titrate keeps them too.
