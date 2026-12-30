---
title: "See, search and edit your AI notes in a window"
description: "Open your local AI memory in a window: read and search notes, add and change them, follow links, go back to an earlier version and forget with undo."
---

# The notes window

```bash
second-brain open
```

![The notes window: projects on the left, the list of notes, and an open note with a table and a link to another note](../assets/notes-window.png)

It opens in a window of its own when Chrome or Edge is installed, and otherwise in your browser. Everything stays on your computer. Close it with Ctrl+C in the terminal; it also stops half an hour after its page is closed.

## Find and read

Choose a project on the left, or **All notes**. **Every project** holds the notes that apply everywhere. Press Ctrl+K to search. Notes that your AI tools save while the window is open appear in the list by themselves.

An open note shows its Markdown, the notes it links to and those that link to it.

## Add and change

**New note** asks for a title, the text and where it is used. **Edit** changes the title and text of a note; Ctrl+S saves. What you save is what your AI tools find next.

- You can open other notes while you write. A note marked **Not saved yet** keeps your text until you save it, discard it or close the window.
- If another program changed the note meanwhile, nothing is overwritten: copy your text, then look at the newer version. If the note is gone, you can save your text as a new note.
- If other notes link to the old title, you are told which ones.

Every save keeps what was there before. **Undo** takes the last save back, and **earlier versions** below a note bring back any of the last 50.

## Forget

**Forget** moves a note to the trash folder beside your notes. Undo it at once, or later under **Forgotten**. Nothing empties the trash by itself.

## Notes that are read only

[Shared notes of a project](projects-and-teams.md#share-notes-with-your-team) and notes in [folders of your own](existing-notes.md) can be read here, not changed. The window says why, and **Copy the file's path** helps you open them in your editor.

## Options

| Option | What it does |
|---|---|
| `--browser` | opens a normal browser tab |
| `--no-open` | only prints the address |
| `--port N` | uses this port instead of 8769 |

Who can open the window, and what protects it, is in the [security model](../concepts/security.md#the-notes-window).
