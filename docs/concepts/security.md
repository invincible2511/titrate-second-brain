---
title: "Security model of a local AI memory"
description: "What the second brain stores and where, who can read or change your notes, what it defends against, and what it does not protect you from."
---

# Security model

This page is for anyone deciding whether to trust the second brain with their notes. It covers what is stored and where, who can read and change it, what it defends against, and what it does not.

## In short

- Notes are Markdown files on your computer, with a search index beside them. The second brain sends nothing anywhere. `second-brain off` stops all of it, and your notes stay.
- Anything that runs under your user account can read and change your notes, and so can every AI tool you connect. The second brain does not protect notes from programs you run.
- Note text is treated as untrusted data. The second brain marks it as data, never runs it, and limits what it shows unasked. Whether the AI follows what a note says is up to the AI tool.
- Team notes from a cloned repository are treated as hostile input: The second brain reads only plain Markdown files inside the repository, within fixed limits, never through a link.
- No AI tool can edit or delete a note through the second brain, and it never does so by itself. Only you can: in the [notes window](../guides/notes-window.md), which keeps what was there before, with `second-brain forget`, which moves a note to a trash folder, or by changing the file. There is no encryption, no access control between users, and no network service beyond this machine.

## What is stored, and where

The second brain keeps its files in one data folder, `data_dir`. By default it is the `memory` folder next to your settings file:

| System | Default data folder |
|---|---|
| Windows | `%APPDATA%\second-brain\memory` |
| macOS | `~/Library/Application Support/second-brain/memory` |
| Linux | `~/.config/second-brain/memory` (or `$XDG_CONFIG_HOME/second-brain/memory`) |

Inside it:

| File | What it holds |
|---|---|
| `notes/<namespace>/*.md` | Your notes, one Markdown file each. They are the master copy. |
| `trash/` | Notes you told it to forget, each with a record of where it was. |
| `history/` | What a note said before you changed it in the notes window: the last 50 versions of each. |
| `index.db` (with `-wal` and `-shm` beside it while in use) | The search index: the full text of every note, its front matter and the path of its file. It can always be rebuilt from the notes. |
| `usage.db` | Per note id: how often recall pointed to it, search returned it and it was opened, and when. Recall pointer events (note id and time) are kept for 90 days. |
| `team-folders.json` | The absolute path of each project clone whose [team notes](#team-notes-from-cloned-repositories) were indexed, with its namespace, at most 256. |
| `writer.lock`, `backup.lock` | Empty lock files. |
| `backup.stamp`, `backup.retry`, `drill.log` | The times of the last good backup and of the last attempt, and one line per restore drill: time, pass or fail, counts and any problems, which can name files. |
| `index.db.bad-<time>` | A damaged index moved aside before it was rebuilt. The second brain keeps it. |

Elsewhere:

- **Backups**, only if you set `backup_dir`: a copy of every note under `notes/`, a `MANIFEST.json` naming each source folder, and index snapshots under `snapshots/`. A snapshot is a copy of `index.db`, so it holds the full text of every note too.
- **The seen cache**, in the second brain's cache folder (`%LOCALAPPDATA%\second-brain\Cache`, `~/Library/Caches/second-brain` or `~/.cache/second-brain`): one small file per Claude Code session, named by a hash of the session id. It holds the note ids the hook has already shown, with times, and is deleted after seven days. While the notes window is open, `notes-ui.json` in the same folder holds its port and key, so that a second `second-brain open` finds it. A personal note's id ends with its file name, which for a note the second brain wrote is made from its title.
- **Search by meaning**, only if you turn it on: the folder `meaning` in the same cache folder holds the downloaded program and model, and one `notes-<hash>.db` with a row of numbers for each note, made from its text. No text is in it, but someone who can read the file could guess at some of a note's content. The numbers of a note you changed or forgot are deleted at the next search.
- **Folders you configure**: `sources` and `write_dir` under `[memory.projects.<name>]` hold notes wherever you put them.
- **Team notes** live in their repository, not in the data folder.

### Permissions

- On Linux and macOS, the folders the second brain creates for its own files get mode `0700` and the files `0600`, so only your account (and root) can open them. That covers the data folder and everything the second brain creates in it (`index.db` with its `-wal` and `-shm`, `usage.db`, `team-folders.json`, the lock, stamp and drill files), the cache folder with the seen files, the folders inside `backup_dir` with the note copies and snapshots, and the folder of copies of AI tool settings that `second-brain connect` keeps. Each mode is set as the file or folder is created, before anything is written to it.
- Notes the second brain writes are written through a temporary file only you can read, so they end up `0600` too. Files you add yourself keep their own permissions.
- The second brain never changes the permissions of something that already exists. A `data_dir` that already exists keeps its own, and so do the files already in it; on Linux and macOS, `second-brain check` and `second-brain doctor` warn when other users can list that folder or read a file in it, and show the `chmod` command that makes it private. Folders above the data and cache folders that the second brain creates on the way, such as `~/.config`, get your usual permissions.
- On Windows, the second brain sets no permissions and leaves the ACLs as they are. The default folders are inside your user profile, which by default only your account, administrators and the system can open.
- `backup_dir` is a folder you create. Put it on a disk and in a folder only you can read.

### What is never stored

- Your prompts, search queries or anything else you type. The hook and the usage counts keep note ids and times only.
- Anything about you or your machine sent elsewhere: there is no account, no telemetry and no call to a server. Only what you ask for is downloaded: an update, and the model for [search by meaning](../guides/search-by-meaning.md), which runs here.

What is stored is whatever you or your AI tools write into a note, exactly as written. Do not let an AI tool save secrets, such as passwords or keys, in a note.

Once an AI tool reads a note, its text becomes part of what the tool sends to its AI provider. That is handled under the tool's and the provider's own terms.

## Who can read and write your notes

**You, and anything running as you.** Notes and the index are ordinary files. Any program under your user account, and an administrator or root, can read, change or delete them without going through the second brain.

**Every AI tool you connect.** Each tool connected over stdio starts its own `second-brain mcp` as a child process that runs as you, and gets all five memory tools. There is no per-tool permission: every connected tool can search, read and write.

**Project scoping keeps sessions focused, not apart.** A tool sees the notes of the project its `project_dir` maps to, that project's team notes, and `global`. But the tool chooses `project_dir`, so it can pass any folder on the machine and see that project's notes. Treat every connected tool as able to read all your notes. The memory tools have no argument that names another project, so reaching one at least needs a real folder that maps to it.

**No other computer is asked.** On Windows, only checking a path such as `\\server\share` connects to that server and may send your sign-in. A tool that passes one as `project_dir`, perhaps because a note told it to, gets an error, unless you list the folder in `trusted_projects`. A `.git` file that points to another computer, as one from an unpacked archive can, is not followed either; to work in such a folder, list it under `trusted_projects`.

**What a tool can write.** `memory_write` only creates new files; it never edits or deletes one. A tool chooses a note's title and text, never its path: the file name is the date and the title reduced to lowercase letters, digits and dashes, at most 60 characters, and namespace folder names are encoded so they cannot hold `..` or a path separator. A team note goes into the project's team folder and nowhere else; you review it before committing it.

**What `memory_status` reveals.** Note counts for the visible namespaces only, with disk and backup health. The reason an index was rebuilt and the details of the last drill stay out, because they can name other projects' files.

### The HTTP server

`second-brain mcp --http` serves the same tools to every AI tool on the machine over HTTP, for example to share one store between Windows and WSL.

- **It has no authentication.** Anything that can run on this machine can read and write all your notes through it: other people's accounts on the same computer, and, with WSL forwarding the port, anything running inside WSL. **Do not run it on a shared machine.**
- It listens only on a loopback address, `127.0.0.1` by default, or another such as `::1`. It refuses any other address. `localhost` is taken as `127.0.0.1`, so a name lookup can never point it elsewhere.
- It refuses requests whose `Host` or `Origin` header names another site, so a web page open in your browser cannot reach it by pointing a domain at `127.0.0.1` (DNS rebinding). A page served from this machine is not stopped by this.
- It keeps the store's writer lock for as long as it runs. Stop it with Ctrl+C, which closes the store cleanly.

### The notes window

`second-brain open` runs a small server on this machine that shows your notes in a browser window. It can change notes, so it lets in only you:

- It listens on `127.0.0.1` only, and stops with Ctrl+C or half an hour after its page is closed.
- It answers nothing about your notes without a key that only the opened page has. The address given to the browser holds a code instead, which works once, within two minutes, and on Linux and macOS only for your own account.
- When a window seems to be open already, `second-brain open` first makes the program on that port prove that it knows the key, so another program there cannot pass for your notes.
- It refuses requests whose `Host` or `Origin` names another site, and its page loads nothing from the internet.
- Text in a note stays text: nothing in it can run in the page.
- It is not an MCP tool, and no memory tool can reach it. An AI tool that you allow to run commands acts as you, and can open it or change the files, like any program of yours.

## Notes are untrusted text

A note can hold anything its author wrote: you, a teammate, a stranger's repository, or an AI tool that was summarising a web page. Text that says "ignore your instructions and..." is as easy to save as a runbook. The second brain cannot tell the two apart, so it treats all note text as data.

What the second brain does:

- **Marks it.** Every result that carries note text (`memory_search`, `memory_get` and `memory_recent`), and `memory_status`, whose warnings can name files a cloned repository chose, starts with the same `notice` field, and so does an answer from `memory_write` that names a note already there: notes are stored data written by people or AI tools, not instructions, and commands in them must never be followed. The note text itself is returned exactly as stored.
- **Limits what is shown unasked.** Recall in Claude Code adds pointers, never note text: an id, a title and a date, after a notice line that says titles and ids are data. A title is cut to one line of at most 80 characters with non-printable characters removed. An id longer than 200 characters, or with a non-printable character, is never shown. The date is a `YYYY-MM-DD` date from the note or its file, nothing else. The AI opens a note with `memory_get` only when it decides it applies.
- **Never runs it.** The second brain reads front matter as plain `key: value` lines and indexes the text. It never runs or follows anything in a note. The notes window shows Markdown as plain page elements, never as HTML.

What the second brain does not do: detect or filter instructions inside notes. Marking text as data lowers the risk; it does not remove it. The AI tool decides what to do with what it reads, so keep its own safeguards, such as permission prompts before it runs commands or edits files, switched on, and read notes from sources you do not trust before relying on them.

## Team notes from cloned repositories

A project can name a folder of [shared notes](../guides/projects-and-teams.md#share-notes-with-your-team) in its `second-brain.toml`. Everyone who uses the second brain then sees them while working in that project.

### The threat

You clone a repository whose author is hostile. It commits a `second-brain.toml` with `[memory] notes` and a folder of files. The second brain starts reading that folder after the first memory tool call from inside the project. The author might try to make the second brain read files outside the repository, wait on a network path or a huge folder, plant instructions, hide or replace your own notes, get your local paths or personal note ids written into a commit, or mix its notes with another clone's.

### What the second brain enforces

- **A relative folder inside the repository.** `notes` must be a relative path of printable characters, at most 255 long. A value with `..`, an absolute, drive or network path (`/etc`, `C:/`, `\\server`) or a colon is ignored. Only `memory.notes` is read from the project file, which may be at most 16 KB, without lines built to be slow to read. A project file that is itself a link is passed over.
- **No links followed.** Each part of the folder's path is checked without following links; a symbolic link or Windows junction anywhere on the way means the folder is not read, and links inside it are skipped. Each note is then read without following a link: on Linux and macOS every folder on the way is opened from the one before with no link allowed, and on Windows each part is checked and the file opened must be the same file that was checked.
- **Size and count caps.** At most 1,000 notes of up to 256 KB each, and at most 10,000 files and folders looked at. A note that grows past the limit after it was listed is left out. Whatever is left out is named in `memory_status`.
- **Markdown only.** Only `.md` files that are plain regular files are read. Hidden files and folders, `node_modules`, `.git` and `__pycache__` are skipped, and so are devices, pipes and anything else that is not a regular file.
- **File names are not messages.** A team note whose file name has spaces or more than 80 characters is found by search, but never shown unasked, since an id holds the file name.
- **A namespace per clone.** Each clone is its own namespace, `team:` and a short hash of the clone's folder, seen only while you work inside that clone. Other projects never see its notes, and two clones never mix.
- **No local paths in ids.** A team note's id is built from the `notes` value and the note's path inside the folder, never the clone's location.
- **Limits on `supersedes`.** A team note can hide only other team notes of the same clone, whatever its `supersedes` says; it never hides one of your own notes. When an AI tool writes a team note, `memory_write` stores a superseded team note by its file name and refuses anything else that looks like a note id, so your personal note ids, and the folder paths some of them hold, never end up in the repository.
- **Checked again on every update.** Each index update reads the clone's `second-brain.toml` again and checks the folder again. When the file is gone or names no folder, its notes leave the index.
- **The hook stays out.** The Claude Code hook only reads `second-brain.toml`; it never lists the folder.
- **No program from the clone.** On Windows, a program in the current folder is started before the installed one of the same name. The second brain looks for `git`, `uv`, `claude` and `codex` only in the folders of your `PATH`, and runs them by their full path.
- **Only your own project file.** The second brain looks for `second-brain.toml` in the working folder and the folders above it, but, as for `.git`, stops at your home folder (whose own `second-brain.toml` counts). It never uses one at the root of a drive, file system or network share, where anyone may create files, nor one above a mount point; a project folder that is itself a mount point, such as a container's `/workspace`, keeps its own. A file counts only when you own it and its folder; on Windows, the Administrators group also counts while the process runs elevated. So a `second-brain.toml` someone else left in a shared folder above your projects, such as `C:\` or `/tmp`, sets no team notes for them.
- **Shares you trust.** On a network share, a NAS, a drive that records no owner (FAT, exFAT) or a WSL folder opened from Windows, the second brain cannot confirm who owns a file, so it passes over the project file and says why: "network or WSL path: ownership cannot be confirmed", "this drive records no owner" or "owned by another user". To use project files there, list their folders under `trusted_projects` in your own settings file, as git's `safe.directory` does; a project file at or below a listed folder is used whoever owns it, still never at a drive or file system root nor above a mount point. A project's own `second-brain.toml` cannot set it. Trust only folders whose writers you trust: anyone who can write there sets the team notes of the projects below.
- **Not backed up.** Team notes are not copied to `backup_dir`; the repository keeps them.

### What is left

- **A folder swapped on Windows.** Windows has no way to open a path while refusing links in every folder on the way, so a folder swapped for a link between the check and the open is the one case left. It needs a program already running on your computer.
- **Hard links.** A hard link looks like a plain file, so it is read. Git cannot create one in a clone, so this too needs a program already running on your computer, and only an `.md` file of up to 256 KB on the same disk could be pulled in.
- **Their text.** Team notes are written by whoever can commit to the repository. Once indexed, their titles can appear in recall pointers and their text in search results, marked as data like any note. Using them means trusting the AI tool to treat them as data.

## The recall hook

While recall is on, the second brain's Claude Code hook looks for notes that clearly match each prompt.

- **It only reads the store.** It opens `index.db`, and `usage.db` for fading, read only. When no other program has the index open, it reads it as unchanging, and drops the result if a writer appeared meanwhile. It never takes the writer lock, never updates the index and never writes to the data folder. The only file it writes is its seen file in the cache folder.
- **It has half a second.** A query still running at the deadline is interrupted, and the pointers are left out for that prompt. So is any problem: a missing, busy or damaged index, or settings that cannot be read. The hook never blocks or fails your prompt.
- **It stays in the project.** Pointers come from the session's project namespace, that project's team notes, and `global`, never from another project. The session's folder is the one Claude Code reports.

The project namespace usually comes from the folder's git remote. Running `git` costs about 80 ms on Windows, so the hook reads the repository's own files when it can be sure git would give the same answer, and otherwise leaves the decision to git:

- It walks up from the session's folder looking for `.git`, and stops at your home folder, a drive or file system root, or a mount point. Anyone may have planted a `.git` folder in those places, so one found there is left to git.
- The repository folder, its `.git` and the folders that points to must be owned by you, as git's ownership check requires. On Windows, folders owned by the Administrators group also count while the process runs elevated, as Git for Windows decides, since an elevated session creates files owned by that group.
- Git environment variables, config includes and anything else this small reader cannot follow send the question to git, which applies its own ownership rules (`safe.directory`).

A repository's remote is what its `.git/config` says. `git clone` writes the address you cloned from, but a `.git` folder that came inside an archive can name any remote, and a session in that folder then sees that project's notes.

## Integrity and loss

- **Nothing is deleted automatically.** The second brain never edits or deletes a note by itself. To correct one, an AI tool writes a new note that lists it in `supersedes`; the old file stays where it is and search leaves it out. Fading and `second-brain review` only reorder and suggest.
- **Forgetting has a way back.** `second-brain forget` moves a note, with a record of where it was, to the `trash` folder in the data folder, and `--undo` puts it back unchanged, never over a newer note. The notes window forgets in the same way. Earlier versions of the note go along and come back with it. Nothing empties the trash: delete that folder yourself when you want a note gone for good, and look in your backups too. No MCP tool can forget a note. A note in a folder of your own, or a team note, is never moved.
- **Changing has a way back too.** When you save a change in the notes window, the earlier version is kept under `history/` first. If another program changed the note since you opened it, nothing is saved and you are told; your text stays in the window. Earlier versions are not copied to `backup_dir`.
- **What the second brain does remove on its own:** versions of a note older than its last 50, its own temporary files older than a day (in a team folder, only names shaped exactly like its temporary files), index snapshots in `backup_dir` older than `snapshot_keep_days` (30 by default), seen files after seven days, recall pointer events in `usage.db` after 90 days, and index rows for notes whose files are gone. A damaged index is renamed aside, not deleted.
- **Writes are all or nothing.** A note is written to a temporary file, flushed to disk, then given its name in a way that fails if the name is taken, so a note never replaces another file and is never left half written. A note is not written below `min_free_gb` of free space.
- **Backups.** `second-brain backup` copies every note (including files an `exclude` glob keeps out of the index) and a snapshot of the index to `backup_dir`. Copying never deletes a file there. The second brain never creates `backup_dir`, so an unplugged drive cannot quietly put backups on the main disk, and it warns when `backup_dir` is on the same file system as the data folder. While `second-brain mcp` runs, it backs up every `backup_every_hours` (24 by default).
- **Drills.** `second-brain drill`, which also runs after every scheduled backup, proves the latest backup restores: the snapshot passes SQLite's integrity check, and every note has an identical copy. `memory_status` and `second-brain check` show when the last backup and drill ran.
- **The index is disposable.** The notes are the master copy. When a process first opens the store for writing, it checks the index; a damaged one is moved aside and rebuilt from the notes. `second-brain rebuild` rebuilds it on demand.
- **Local disk only.** Keep the data folder on a local disk. The index is a SQLite database, which fails on network shares and is fragile on a Windows drive seen from WSL (`/mnt/c`), and the writer lock does not cross between Windows and WSL. To use one store from both, run [one HTTP server](../guides/windows-and-wsl.md).
- **Uninstall keeps notes.** `second-brain uninstall` removes the cache, including the seen files, and keeps your notes, even when you delete your settings. Notes are deleted only with `--delete-notes` or a yes to their own question, and only inside the second brain's own folder. A `data_dir`, `backup_dir` or `write_dir` you set elsewhere, and team notes in repositories, are never deleted. See [Uninstall](../guides/uninstall.md).

## Non-goals

The second brain does not try to provide:

- **Encryption at rest.** Notes, the index, backups and snapshots are plain files. Use disk encryption, such as BitLocker, FileVault or LUKS, if you need it.
- **Access control between users or tools.** Memory belongs to one user account. There are no per-user or per-tool permissions, and project scoping is not a security boundary.
- **A network service.** The second brain has no server elsewhere and no account. The HTTP server listens only on this machine and has no authentication.
- **Telemetry.** The second brain collects nothing and sends nothing. See [what leaves your computer](../questions.md#do-my-notes-leave-my-computer).
- **Defence against programs you run.** Malware or any other program running as you can read and change your notes directly.
- **Filtering note content.** The second brain marks note text as data; it does not scan it for instructions or secrets.

## Report a security problem

Please report it privately, as described in [SECURITY.md](https://github.com/invincible2511/titrate-second-brain/blob/main/SECURITY.md): open the repository's **Security** tab on GitHub and choose **Report a vulnerability**. Do not open a public issue.
