---
template: home.html
hide:
  - navigation
  - toc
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

## What you can do with it

**Ask in plain words.** Say "remember that we pin Kafka clients to 3.7", and your AI tool saves the note.

**Keep projects apart.** Notes belong to one project, or to all of them. A session sees its own project and the shared ones.

**Share with your team.** Point a project at a folder in its repository, and everyone who has memory on sees those notes there.

**Keep it tidy.** A review lists notes nobody opens and likely duplicates. Nothing is ever deleted or changed for you.

## Measured, not promised

We test recall on 120 notes and 150 requests, written without seeing the code.

| Question | Result |
|---|---|
| When a pointer appears, is it the right note? | 76% of the time |
| Does a request that needs no note get one anyway? | 4% of the time |
| Does search put the right note in its top three? | 95% of the time |
| Does a request that needs a note get a pointer by itself? | about half the time; for the rest, the AI can search |

[See the method and every figure](https://invincible2511.github.io/titrate/concepts/accuracy/#memory-recall)

## Start in three commands

```bash
uv tool install "titrate-ai[mcp]"    # or: pip install "titrate-ai[mcp]"
titrate memory on
titrate install
```

[Use it today](use-it-today.md) explains each step.
