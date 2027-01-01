# Changelog

Notable changes to Titrate Second Brain. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.3.0] - 2027-01-01

### Added

- Search by meaning, if you want it: `second-brain meaning on` downloads a small language model that runs on your computer and finds notes that share no words with the question. In our test the right note is in the top three for 98 of 100 questions instead of 95, and for half of the questions that share no words with their note instead of none. See [Search by meaning](https://invincible2511.github.io/titrate-second-brain/guides/search-by-meaning/).
- The second brain has an entry in the official [MCP Registry](https://registry.modelcontextprotocol.io/), where AI tools look for MCP servers.

### Changed

- The guided setup is shorter and speaks plain words. It suggests a setup, names the AI tools to restart, and ends with something to try first. If a tool could not be connected, it says what is missing.
- The one-line installers print a few lines instead of pages, put the command on your PATH themselves, and say when you need a new terminal.
- The five tools for AI now say when to use which one, and what their arguments mean. They cost a session less than before: about 650 tokens instead of 670. Four of them are marked as only reading, for AI tools that ask before a tool changes something.
- Installing brings three packages fewer.
- Close the notes window before you update: a window of 0.2.0 that is still open is not found again by `second-brain open`.
- `second-brain connect` prints one line for each AI tool, and `second-brain uninstall` ends with the command that removes the program too.

### Fixed

- On Windows with a long PATH, looking for your AI tools takes a few hundredths of a second instead of half a second or more.

## [0.2.0] - 2026-12-30

### Added

- `second-brain open` shows your notes in a window: read, search, add, change and forget them, follow links between them, and go back to an earlier version. See [The notes window](https://invincible2511.github.io/titrate-second-brain/guides/notes-window/).
- `second-brain` on its own opens a home screen once your AI tools are connected: how things stand, and a short menu. See [Get started](https://invincible2511.github.io/titrate-second-brain/get-started/).
- `second-brain update` updates the program, whether uv, pipx, pip or npm installed it. See [Commands](https://invincible2511.github.io/titrate-second-brain/reference/commands/).

### Changed

- `second-brain --help` lists the commands in groups. In a terminal it uses a few colours, unless `NO_COLOR` is set.

### Fixed

- A note file that starts with a byte order mark, as some Windows editors write it, now shows its own title, type and tags after the next change to it or `second-brain rebuild`.

## [0.1.1] - 2026-12-28

### Changed

- Looking up notes for a request starts faster: the version number is read only when you ask for it.
- Titles longer than 200 characters are shortened in search results, lists and links between notes, so the notes of a project you do not know cannot flood what your AI tool reads.

### Security

- On Windows, a `.git` file that points to another computer is no longer followed, unless you list its folder under `trusted_projects`. The `\??\UNC\` way to write a network path is now recognised as one. Either could have made Windows send your sign-in to that computer.
- `second-brain forget` shows file names without control characters.

### Fixed

- Uninstall counts forgotten notes too when it says how many notes it would delete.

## [0.1.0] - 2026-12-27

The first release. The memory that was built and tested inside [Titrate](https://github.com/invincible2511/titrate) is now a program of its own.

### Added

- Guided setup that connects Claude Code, Claude Desktop, Codex, Cursor, VS Code, Windsurf, Gemini CLI and OpenCode, and an uninstall that keeps your notes. See [Get started](https://invincible2511.github.io/titrate-second-brain/get-started/).
- A Claude Code plugin. See [Connect your AI tools](https://invincible2511.github.io/titrate-second-brain/guides/connect-your-tools/).
- Pointers in Claude Code to notes that clearly fit a request, and five MCP tools to search, read and save notes. See [How it works](https://invincible2511.github.io/titrate-second-brain/concepts/how-it-works/).
- Quick capture, links between notes, a check for near copies, and forgetting a note with a way back. See [Save and find notes](https://invincible2511.github.io/titrate-second-brain/guides/save-and-find/).
- Search in Markdown folders you already have, such as an Obsidian vault, and import from another computer. See [Notes you already have](https://invincible2511.github.io/titrate-second-brain/guides/existing-notes/).
- Notes by project, and shared notes in a project's repository. See [Projects and teams](https://invincible2511.github.io/titrate-second-brain/guides/projects-and-teams/).
- A review of notes nobody opens, and backups that are tested and can be restored, on this computer or another. See [Review and back up](https://invincible2511.github.io/titrate-second-brain/guides/review-and-back-up/).
