---
title: "Questions about a local second brain for AI"
description: "Answers about the local second brain for AI tools: privacy, price, supported tools, token costs, importing notes, Titrate and how to stop using it."
---

# Questions

## Is it free?

Yes. It is open source under the MIT licence, with no paid version and no account.

## Do my notes leave my computer?

The second brain itself sends nothing anywhere, also with [search by meaning](guides/search-by-meaning.md) on, whose model runs on your computer. When your AI tool opens a note, the note's text becomes part of your conversation, so it goes to that tool's AI provider like anything else you type there.

## Which AI tools can use it?

Claude Code, Claude Desktop, Codex, Cursor, VS Code with GitHub Copilot, OpenCode, Windsurf, Gemini CLI and any other tool that supports MCP. Pointers that appear by themselves work in Claude Code only; the others search when they need to.

## Do I need Titrate?

No. This is complete on its own. [Titrate](https://invincible2511.github.io/titrate/) is a larger toolkit from the same maker, with skills, teamwork between AI sessions and protection from overload.

## I use the memory in Titrate. Do I have to move my notes?

No. Both read the same files. The guided setup finds the notes Titrate keeps and offers to use that folder. It also offers to turn the memory in Titrate off, so your AI tools do not get every note twice.

## Can I edit notes by hand?

Yes. Run `second-brain open` to change them in the [notes window](guides/notes-window.md), or use any editor: they are Markdown files, and the index picks up your changes.

## Will it fill up my AI tool's context?

The memory tools take about 650 tokens per session. A pointer adds about 65, only when a note clearly fits. Notes are never loaded all at once.

## Can I bring my existing notes?

Yes, if they are Markdown files. Name their folder in the settings and they are searched where they are: nothing is copied or changed. See [Notes you already have](guides/existing-notes.md).

## Can an AI tool delete my notes?

Not through the second brain. It can add notes, not change or delete them. An AI tool that you allow to run commands or edit files can still change any file on your computer, notes included, so keep its permission prompts on.

## Can I use it on two computers?

Each computer has its own notes. You can [copy notes over](guides/existing-notes.md#from-another-computer), or share a project's notes [through its repository](guides/projects-and-teams.md#share-notes-with-your-team). There is no sync between computers.

## How do I stop using it?

`second-brain off` turns it off, and your notes stay in their folder. [Uninstall](guides/uninstall.md) disconnects your AI tools and keeps the notes too.
