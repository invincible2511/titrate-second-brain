---
title: "Review and back up your AI memory"
description: "Keep AI notes useful: see which are never opened, find likely duplicates, check that recall is worth its tokens, and make backups that are tested."
---

# Review and back up

## See which notes earn their place

```bash
second-brain review
second-brain review --json    # the same, for an AI tool or a script
```

It only reads, and lists:

- notes that were pointed to three times or more and never opened. A clearer title or description helps;
- notes nobody opened for 180 days, once usage has been measured that long;
- likely duplicates or contradictions: notes with very similar titles or mostly the same words;
- notes that replace others.

Nothing is changed for you. Ask your AI tool to run the review and propose replacements, then approve what it writes.

It also shows what the pointers in Claude Code cost and gave in the last 30 days:

```text
Recall in the last 30 days: 42 pointers (~1,900 tokens), 9 later opened
```

If almost none are opened, it suggests `second-brain recall off`.

What is counted: how often each note was pointed to, found and opened, and when. Your requests and searches are never stored, and the counts stay on your computer.

## Old notes rank lower

A note that was not changed for 180 days and never opened ranks a little lower in search. It is never hidden, and a clearly better match still comes first. Opening it once ends that. `fade_days` in the [settings](../reference/settings.md) changes the time, and `0` turns it off.

## Back up

Create a folder, ideally on another disk, and name it in the settings:

```toml
[memory]
backup_dir = "E:/memory-backup"
```

While an AI tool is connected, a backup is made once a day and then tested. You can also do both yourself:

```bash
second-brain backup    # copy every note and a snapshot of the index
second-brain drill     # prove that the latest backup can be restored
```

The folder is never created for you, so an unplugged drive cannot quietly put the backup on your main disk.

To restore, on this computer or a new one, import the backup folder:

```bash
second-brain import E:/memory-backup
```

Notes that are still there are left as they are, and notes you forgot since the backup come back. Copies of [folders of your own](existing-notes.md), such as a vault, are in the backup too, but not put back for you: when such a folder is gone, import tells you where its copy is.

## Check the notes and the index

```bash
second-brain check
second-brain rebuild    # make the search index again from the notes
```
