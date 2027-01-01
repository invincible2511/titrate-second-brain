---
title: "How a local second brain for AI works"
description: "How a local second brain for AI tools works: Markdown notes, a SQLite search index, and short pointers that appear only when a note clearly fits."
---

# How it works

## From a decision to the next session

1. **You ask your AI tool to remember something.** It writes one Markdown file with a title, a short description and tags.
2. **The note is indexed.** A SQLite full-text index beside the notes makes them quick to search. The files are the master copy.
3. **Later, you type a request.** In Claude Code, a small hook compares its words with your notes' titles, descriptions and tags. No AI model is involved, and nothing is sent anywhere.
4. **A clear match gives a pointer.** Claude sees the note's title and date, never its text. At most three appear, each once per session.
5. **Claude opens the note if it applies.** Other AI tools reach the same notes by searching.

If no note clearly matches, nothing is added. If the search takes longer than half a second, the pointers are left out so you never wait for them.

## What it costs

| | Tokens |
|---|---|
| Memory tools and when to use them, each session | about 650 |
| Each pointer shown | about 33, plus 32 for a short notice |
| A request with no match | 0 |

## What it can't do

- It matches words as they are written. "deploying" does not find "deploy", and a different phrase with the same meaning may not match. Good descriptions and tags help a lot.
- It is tested in English only.
- Notes are not encrypted. Any program that runs under your account can read them, like your other files.

## Keeping it safe

Notes can come from people, AI tools or a shared repository, so their text is always marked as stored data, not as instructions. An AI tool can add notes, but not change or delete them through the second brain. The [security model](security.md) describes what is protected and what is not.
