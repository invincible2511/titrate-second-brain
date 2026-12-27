---
title: "Uninstall Titrate Second Brain and keep your notes"
description: "Disconnect the second brain from Claude Code and your other AI tools with one command, keep or delete your notes, and remove the program."
---

# Uninstall

```bash
second-brain uninstall
```

It asks what to do with your settings, then removes its own entries from every AI tool it connected. Anything else in those tools' settings stays as it is, including changes you made later.

Your notes stay unless you say yes to deleting them, which is a question of its own. Notes in a folder outside the second brain's own are never deleted, and neither are your backups.

Without questions:

```bash
second-brain uninstall --keep-data                        # only disconnect
second-brain uninstall --delete-data --yes                # also delete the settings, keep the notes
second-brain uninstall --delete-data --delete-notes --yes # also delete the notes
```

If an entry cannot be removed, for example because the settings file now has comments in it, uninstall says which file it is and keeps its record. Fix the file and run it again. While your settings file cannot be read, nothing is deleted, because it says where your notes are.

## Remove the plugin

If you connected Claude Code with the plugin, remove that inside Claude Code:

```text
/plugin uninstall second-brain@titrate-second-brain
```

## Remove the program

```bash
uv tool uninstall titrate-second-brain    # or: pip uninstall titrate-second-brain
```
