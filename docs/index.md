---
title: "Local memory for Claude Code and AI tools"
description: "A free, local second brain for Claude Code, Codex, Cursor and other AI tools. Notes stay on your computer as Markdown files your AI can search."
---

# Titrate Second Brain

## A note is a file, and it's yours

Every note is one Markdown file in a folder on your computer. Read it, edit it or back it up with any program you like.

```markdown title="2026-12-27-pin-kafka-clients-to-3-7.md"
---
title: Pin Kafka clients to 3.7
description: "Why the Kafka clients stay on 3.7, and when to upgrade"
type: decision
date: 2026-12-27
tags: ["kafka", "clients", "upgrade"]
---

Kafka clients 3.8 drop idle connections behind our proxy,
and consumers stall without an error.
Stay on 3.7 until the proxy is replaced.
```

A small search index sits beside the notes. If you lose it, it is rebuilt from the files.

## See and edit your notes

![The notes window: projects on the left, the list of notes, and an open note with a table and a link to another note](assets/notes-window.png)

`second-brain open` shows every note in a window of its own. Search, add, change or forget one there; what you change is what your AI tools find next. The earlier version is kept, so you can go back.

## What you can do with it

**Ask in plain words.** Say "remember that we pin Kafka clients to 3.7", and your AI tool saves the note.

**Keep projects apart.** Notes belong to one project, or to all of them. A session sees its own project and the shared ones.

**Share with your team.** Point a project at a folder in its repository, and everyone who has memory on sees those notes there.

**Link notes.** Write `[[another note]]`, and your AI tool sees what a note links to and what links to it.

**Use the notes you have.** Name an Obsidian vault or any Markdown folder, and it is searched where it is.

**Keep it tidy.** A note that is already there is not saved twice, and a review lists notes nobody opens. Nothing is deleted or changed for you, and a note you forget can be put back.

## Measured, not promised

We test recall on 120 notes and 150 requests, written without seeing the code.

| Question | Result |
|---|---|
| When a pointer appears, is it the right note? | 76% of the time |
| Does a request that needs no note get one anyway? | 4% of the time |
| Does search put the right note in its top three? | 95% of the time |
| Does a request that needs a note get a pointer by itself? | about half the time; for the rest, the AI can search |

[See the method and every figure](concepts/accuracy.md)

## Start in two commands

```bash
uv tool install titrate-second-brain    # or: pipx install titrate-second-brain
second-brain setup
```

[Get started](get-started.md) explains each step, and has a one-line installer if you have neither uv nor Python.
