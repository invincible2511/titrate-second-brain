---
title: "Settings and files"
description: "Every setting of the second brain, its project file, where your notes, index and settings are kept, and what is changed in your AI tools."
---

# Settings and files

The second brain works without any settings. To change something, edit `second-brain.toml`:

| System | Settings file |
|---|---|
| Windows | `%APPDATA%\second-brain\second-brain.toml` |
| macOS | `~/Library/Application Support/second-brain/second-brain.toml` |
| Linux | `~/.config/second-brain/second-brain.toml` (or `$XDG_CONFIG_HOME/second-brain/second-brain.toml`) |

`second-brain on`, `off`, `recall` and `meaning` change their one line for you and keep everything else, comments included.

```toml
[memory]
enabled = true
# data_dir = "D:/notes/memory"        # default: a memory folder next to this file
# backup_dir = "E:/memory-backup"     # create it once, ideally on another disk

[memory.projects.global]
sources = []                          # extra folders of .md files to search, read only

[memory.projects.myapp]
match = ["github.com/me/myapp", "path:~/code/myapp"]
sources = ["~/code/myapp/docs/decisions"]
exclude = ["**/drafts/**", "**/backup-*/**"]
```

| Key under `[memory]` | Default | Meaning |
|---|---|---|
| `enabled` | `true` | Whether the second brain is on. |
| `recall` | `true` | Whether the Claude Code hook points to notes that clearly match a prompt; see [Pointers in Claude Code](../guides/save-and-find.md#pointers-in-claude-code). |
| `meaning` | `false` | Whether searches also look for notes near in meaning. Turn it on with `second-brain meaning on`, which downloads what it needs; see [Search by meaning](../guides/search-by-meaning.md). |
| `fade_days` | `180` | A note whose file has not changed for this long and that was never opened (with `memory_get` or `second-brain read get`) ranks a little lower in search and recall, once usage has been measured that long too. It is never hidden or changed; a strong match still comes first. `0` turns fading off; see [Keeping memory useful](../guides/review-and-back-up.md). |
| `data_dir` | `memory` next to `second-brain.toml` | Where `notes/` and the search index (`index.db`) live. Use a local disk: SQLite fails on network shares and is fragile on `/mnt/c` from WSL. |
| `backup_dir` | none | Where `second-brain backup` copies every note and a snapshot of the index. It must already exist; the second brain never creates it. |
| `min_free_gb` | `5` | A note is not written below this much free space on its disk, nor a backup on the backup or index disk. |
| `warn_free_gb` | `15` | Below this, writes and `check` warn. |
| `disk_paths` | `data_dir` and `backup_dir` | Where free space is checked. |
| `snapshot_keep_days` | `30` | How long index snapshots in `backup_dir` are kept. |
| `refresh_seconds` | `30` | How often reads look for notes added or edited outside the second brain. |
| `backup_every_hours` | `24` | While `second-brain mcp` runs, it looks every 5 minutes and backs up, then checks the backup, when the last one is older than this. `0` turns it off. |

| Key under `[memory.projects.<name>]` | Meaning |
|---|---|
| `match` | Which folders belong to this project: a git remote such as `github.com/me/myapp` (`*` and `?` allowed), or `path:` and a folder. A folder that matches nothing gets its own namespace from its git remote, or else from its path. Use `global` as the name for notes that apply everywhere. |
| `sources` | Extra folders (or single `.md` files) to search, read only. Each must exist. |
| `write_dir` | Where new notes for this project are saved instead of `data_dir/notes/<name>`. It must already exist. |
| `exclude` | Globs for files to leave out of the index, such as drafts and backup copies. `**/` spans folders and `*` stays within one. A glob starting with `/`, `~` or a drive letter is matched against the full path; any other glob against the path inside the source. Excluded files are still backed up. |

Paths accept `~` and environment variables. A project name with dots or slashes needs quotes: `[memory.projects."github.com/me/myapp"]`.

## Folders you trust

```toml
trusted_projects = ["//nas/team", "\\\\wsl.localhost\\Ubuntu\\home\\me\\work"]
```

The [project file](#the-project-file) of a cloned repository is used only when you own it. Where the owner cannot be confirmed, such as on a network share or a WSL folder opened from Windows, list the folder here, at the top of the settings file. Each entry must be an absolute folder, not a whole drive. `second-brain doctor` names every project file it passes over, and why.

## The project file

A `second-brain.toml` at the root of a project names the folder of its shared notes. You commit it with the project:

```toml
[memory]
notes = "docs/notes"
```

`notes` is a folder inside the project, relative to its root. A path that could lead outside is ignored. A project set up for Titrate, with the same table in a `titrate.toml`, works too; when both files are there, `second-brain.toml` counts. See [Share notes with your team](../guides/projects-and-teams.md#share-notes-with-your-team).

## Where the second brain keeps its files

Every file the second brain writes belongs to one of these kinds, and upgrades and uninstalls treat each kind the same way every time.

| Kind | Files | On upgrade | On uninstall |
|---|---|---|---|
| **Your data** | `second-brain.toml` | kept | kept, unless you choose to delete your settings |
| **Your notes** | the `memory` folder (or your `data_dir`) | kept | kept, even when you delete your settings; deleted only with `--delete-notes` or by answering yes to its own question, and never outside the second brain's folder |
| **Cache** | a record of the notes each session was shown, in `%LOCALAPPDATA%\second-brain\Cache`, `~/Library/Caches/second-brain` or `~/.cache/second-brain` | rebuilt when needed | removed |
| **Forgotten notes** | the `trash` folder beside your notes | kept | kept with your notes |
| **Integrations** | the hook and MCP entries in your AI tools' settings, the record of them (`installed.json`) and backups of every file changed (`backups/`), next to `second-brain.toml` | updated in place | removed, keeping any edits you made since |

## Settings the second brain changes in other tools

| Tool | File | What is added |
|---|---|---|
| Claude Code | `~/.claude/settings.json` (or `$CLAUDE_CONFIG_DIR`) | one `UserPromptSubmit` hook |
| Claude Code | through `claude mcp add --scope user` | a `second-brain` MCP server |
| Claude Desktop | `claude_desktop_config.json` | a `second-brain` entry under `mcpServers` |
| Cursor | `~/.cursor/mcp.json` | a `second-brain` entry under `mcpServers` |
| VS Code (GitHub Copilot) | `~/.copilot/mcp-config.json` | a `second-brain` entry under `mcpServers` |
| OpenCode | `~/.config/opencode/opencode.json` | a `second-brain` entry under `mcp.servers` |
| Windsurf | `~/.codeium/windsurf/mcp_config.json` | a `second-brain` entry under `mcpServers` |
| Gemini CLI | `~/.gemini/settings.json` | a `second-brain` entry under `mcpServers` |
| Codex | through `codex mcp add`, in `~/.codex/config.toml` (or `$CODEX_HOME`) | a `[mcp_servers.second-brain]` table |

The second brain only changes a file for a tool that is installed, backs it up first, and leaves alone any file with comments and any existing entry named `second-brain` that it did not write. For Claude Code's MCP server and for Codex, it uses the tool's own `mcp add` and `mcp remove` commands instead of editing the file.
