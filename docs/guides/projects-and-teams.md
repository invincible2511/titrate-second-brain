---
title: "Project notes and shared team memory for AI tools"
description: "Keep AI notes apart by project, use some notes everywhere, and share decisions with your team as Markdown files in the project's own repository."
---

# Projects and teams

## Which notes a session sees

A note belongs to one project or to all of them. An AI tool that works in a project sees that project's notes and the ones for every project, never another project's.

A project is recognised by its git remote, such as `github.com/you/app`, so every clone of it shares its notes. A folder without a remote is known by its path. To see what a folder belongs to:

```bash
second-brain where
```

This keeps sessions focused. It is not a lock: a connected tool can name any folder, so treat every tool as able to read all your notes.

## Name a project yourself

Several folders can share one project, and a folder can get a short name. Add this to your [settings file](../reference/settings.md):

```toml
[memory.projects.shop]
match = ["github.com/you/shop-*", "path:~/code/shop"]
```

A short name also helps on Windows when a folder is so deep that the path of a note would be too long.

## Share notes with your team

A team can keep notes in the project's repository. Put a `second-brain.toml` at its root:

```toml
[memory]
notes = "docs/notes"
```

Commit it. Everyone who uses the second brain finds the notes in that folder while working in the project. There is no server and no account; the repository is the shared copy.

Ask your AI tool to "save this for the team", or run:

```bash
second-brain add --team "We answer support mail within one day"
```

The note is written into the folder for you to review and commit. To replace a shared note, ask for a new one that supersedes it.

- The first memory tool call from inside the project makes the notes known. From then on, edits and pulls are picked up.
- Each clone keeps its shared notes apart, so two branches never mix.
- They are not copied to your backups, because the repository keeps them.
- `second-brain forget` does not move them. Delete the file and commit that.

A project set up for Titrate, with the same lines in a `titrate.toml`, works as it is.

## Is that safe in a repository I cloned?

The folder is treated as untrusted. It must be inside the project, links are never followed, only plain Markdown files are read, at most 1,000 of them and 256 KB each, and their text is marked as data, not instructions. A shared note can never hide one of your own. The [security model](../concepts/security.md#team-notes-from-cloned-repositories) has the details and the risks that remain.
