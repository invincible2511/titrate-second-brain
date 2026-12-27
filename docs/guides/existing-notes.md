---
title: "Use an Obsidian vault as memory for Claude Code"
description: "Let Claude Code and other AI tools search the Markdown notes you already have, such as an Obsidian vault, without copying or changing a file."
---

# Notes you already have

## An Obsidian vault or any Markdown folder

Name the folder in your [settings file](../reference/settings.md), and its notes are searched where they are. Nothing is copied, and no file in it is changed.

```toml
[memory.projects.global]
sources = ["~/Documents/my-vault"]
exclude = ["Templates/**", "Daily/**"]
```

`global` makes the notes available in every project. To keep them to one project, use its name instead; see [Projects and teams](projects-and-teams.md).

- Every `.md` file is read, in subfolders too. Hidden folders, such as `.obsidian`, are skipped.
- `[[Links]]` between the notes work: when an AI tool opens a note, it sees what the note links to and what links to it.
- The `description`, `tags` and `type` in a note's front matter are used. Without a `title` there, the first heading is the title, or else the file name.
- New notes go to the second brain's own folder, not into your vault. To save them in a folder of the vault, name that folder, which must exist, as `write_dir`.

Check that they are found:

```bash
second-brain check
second-brain read search --q "a word from one of your notes"
```

## From Titrate

The guided setup finds notes that Titrate already keeps on this computer and offers to use the same folder. Your notes are not moved, and both programs can read them.

```bash
second-brain setup
```

## From another computer

Copy the other computer's memory folder over, then import it. That is the folder that holds `notes` and `index.db`:

```bash
second-brain import ~/old-memory
```

```text
Imported from ~/old-memory into ~/.config/second-brain/memory
  copied        42
  already here  0
Index: 42 added, 0 changed
```

- The other folder is only read. You can run it again; notes that are already here are not copied twice.
- If a different note has the same name, yours stays, the other is not copied, and both are listed.
- Settings are not copied. A project with a name you gave it needs its `[memory.projects.<name>]` table here too, and the import tells you which ones.
