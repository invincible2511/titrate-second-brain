---
title: "Local second brain, built-in AI memory or a hosted service?"
description: "When a local second brain for AI tools helps and when you do not need one: compared with Claude Code's own memory and with hosted memory services."
---

# How it compares

A local second brain is not always the right choice. This page says when it helps, when something simpler is enough, and what you give up.

## The short answer

| Your situation | What we would use |
|---|---|
| You use only Claude Code and have few notes | its own memory; it needs no setup |
| You use several AI tools and want the same notes in all of them | this second brain |
| You have more notes than fit in one index file | this second brain |
| Your notes must stay on your computer, as files | this second brain |
| You need notes on your phone or in web chats | a hosted memory service |
| You often search by meaning, not by the words in a note | a service that searches by meaning |

## Side by side

| Topic | Claude Code's own memory | A hosted memory service | Titrate Second Brain |
|---|---|---|---|
| Where notes are | Markdown files on your computer | on a server | Markdown files on your computer |
| Which tools can use them | Claude Code | those the service connects to, often phones and web chats too | any MCP tool on your computer |
| What each session loads | the start of its index file, up to 200 lines or 25 KB | differs | about 670 tokens for the tools; a note only when it fits |
| Account | none beyond Claude Code | usually | none |
| Finds notes by | the index the model reads | often by meaning | words, not meaning |

## Beside Obsidian and other note apps

It does not replace your note app. It makes a folder of Markdown files, such as an Obsidian vault, searchable for your AI tools, and never changes the files in it. See [Notes you already have](guides/existing-notes.md).

## What you give up

- One more program to install and update.
- It searches by words: a note about "Kafka clients" is not found by asking about "message queue libraries". Good descriptions and tags help.
- Pointers that appear by themselves work in Claude Code only.
- It works on the computer where it is installed, not in web chats or on a phone.
- There is no window to browse notes in; use your editor, your note app or the command line.

Is something here wrong or out of date? [Tell us](https://github.com/invincible2511/titrate-second-brain/issues). We checked the facts about Claude Code against its documentation in December 2026.
